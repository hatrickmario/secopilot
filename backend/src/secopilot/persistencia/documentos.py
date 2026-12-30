"""Tabla `documentos` y su repositorio sobre MariaDB (FR-02, ADR-008 §3.4).

La huella SHA-256 es única por ámbito: dentro de una licitación o dentro del repositorio de una empresa, adjuntar dos
veces el mismo contenido es un duplicado, con cualquier nombre. Un documento de empresa lleva `licitacion_id` nulo y
`owner_id` = la empresa; `ambito_id` (columna generada) es el uno o el otro, y es lo que hace único el índice.
"""

import time
from collections.abc import Callable, Collection
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Computed,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    delete,
    or_,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import (
    LONGITUD_RUTA,
    Causa,
    Clasificacion,
    CorreccionClasificacion,
    Documento,
    DocumentoEmpresa,
    DocumentoExistente,
    DocumentoRetirado,
    Formato,
    RechazadoZip,
    ResultadoClasificacion,
    RolDocumento,
    TipoContenido,
    VersionDocumento,
    Vigencia,
    corregir_clasificacion,
)
from secopilot.dominio.licitaciones import EstadoLicitacion, LicitacionPublicada, en_utc
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.dominio.zip import ResultadoExpansion
from secopilot.persistencia.base import HORA, Base
from secopilot.persistencia.interbloqueos import repetir_si_hay_interbloqueo
from secopilot.persistencia.licitaciones import bloquear_licitacion, subir_version_cambios

HUELLA_UNICA = "uq_documentos_ambito_huella"
DUPLICADO_MARIADB = 1062


def _es_huella_repetida(error: IntegrityError) -> bool:
    """Solo la violación de la restricción de huella; una FK u otra clave repetida no es un duplicado."""
    mensaje = str(error.orig)
    if HUELLA_UNICA in mensaje:
        return True
    codigo = error.orig.args[0] if error.orig is not None and error.orig.args else None
    # Si el mensaje nombra las columnas en lugar de la restricción, vale el código 1062 con la columna de la huella.
    return codigo == DUPLICADO_MARIADB and "huella_sha256" in mensaje


class DocumentoFila(Base):
    """Fila de `documentos`. `(tipo_propietario, ambito_id, huella_sha256)` es único."""

    __tablename__ = "documentos"
    __table_args__ = (
        UniqueConstraint("tipo_propietario", "ambito_id", "huella_sha256", name="uq_documentos_ambito_huella"),
        Index("ix_documentos_propietario", "tipo_propietario", "owner_id"),
        Index("ix_documentos_licitacion", "licitacion_id"),  # índice de la clave foránea
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    licitacion_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True), ForeignKey("licitaciones.id"))
    ambito_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), Computed("coalesce(licitacion_id, owner_id)", persisted=True), nullable=True
    )  # nunca es nulo (`owner_id` no lo es), pero MariaDB no admite NOT NULL en una columna generada
    nombre: Mapped[str] = mapped_column(String(LONGITUD_RUTA))
    huella_sha256: Mapped[str] = mapped_column(String(64))
    tamano_bytes: Mapped[int] = mapped_column(BigInteger)
    creado_en: Mapped[datetime] = mapped_column(HORA)
    tipo_contenido: Mapped[str] = mapped_column(String(10), server_default=TipoContenido.archivo.value)
    origen_zip_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))
    ruta_interna: Mapped[str | None] = mapped_column(String(LONGITUD_RUTA))
    formato: Mapped[str] = mapped_column(String(10), server_default=Formato.pdf.value)
    # Clasificación (FR-06): nulas en los documentos del repositorio y antes de clasificar.
    rol_sistema: Mapped[str | None] = mapped_column(String(20))
    rol_usuario: Mapped[str | None] = mapped_column(String(20))
    version_sistema: Mapped[str | None] = mapped_column(String(20))
    version_usuario: Mapped[str | None] = mapped_column(String(20))
    categorias_sistema: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    categorias_usuario: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    vigencia_usuario: Mapped[str | None] = mapped_column(String(20))
    codigos_aviso: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))  # lo escribe la lectura
    # Reemplazar y retirar (EBI-84). `linaje_id` nulo vale como el propio `id`.
    linaje_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))
    reemplaza_a: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))
    reemplazado_por: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))
    retirado_en: Mapped[datetime | None] = mapped_column(HORA)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")  # sube con cada reextracción (EBI-156)


class RechazoZipFila(Base):
    """Fila de `rechazos_zip`: las entradas de un ZIP que no se convirtieron en documento. Cae con su ZIP."""

    __tablename__ = "rechazos_zip"
    __table_args__ = (
        Index("ix_rechazos_zip_documento", "documento_id"),
        Index("ix_rechazos_zip_ambito", "tipo_propietario", "owner_id", "ambito_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"))
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    orden: Mapped[int] = mapped_column(Integer)
    ruta_interna: Mapped[str] = mapped_column(String(LONGITUD_RUTA))
    causa: Mapped[str] = mapped_column(String(40))
    existente_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))


def _categorias(valores: list[str] | None) -> tuple[CategoriaRequisito, ...] | None:
    return None if valores is None else tuple(CategoriaRequisito(v) for v in valores)


def a_clasificacion(fila: DocumentoFila) -> Clasificacion:
    return Clasificacion(
        rol_sistema=RolDocumento(fila.rol_sistema) if fila.rol_sistema else None,
        rol_usuario=RolDocumento(fila.rol_usuario) if fila.rol_usuario else None,
        version_sistema=VersionDocumento(fila.version_sistema) if fila.version_sistema else None,
        version_usuario=VersionDocumento(fila.version_usuario) if fila.version_usuario else None,
        categorias_sistema=_categorias(fila.categorias_sistema),
        categorias_usuario=_categorias(fila.categorias_usuario),
        vigencia_usuario=Vigencia(fila.vigencia_usuario) if fila.vigencia_usuario else None,
    )


def _columnas_de_clasificacion(clasificacion: Clasificacion) -> dict[str, Any]:
    def lista(valores: tuple[CategoriaRequisito, ...] | None) -> list[str] | None:
        return None if valores is None else [v.value for v in valores]

    return {
        "rol_sistema": clasificacion.rol_sistema,
        "rol_usuario": clasificacion.rol_usuario,
        "version_sistema": clasificacion.version_sistema,
        "version_usuario": clasificacion.version_usuario,
        "categorias_sistema": lista(clasificacion.categorias_sistema),
        "categorias_usuario": lista(clasificacion.categorias_usuario),
        "vigencia_usuario": clasificacion.vigencia_usuario,
    }


def escribir_clasificacion(sesion: Session, resultado: ResultadoClasificacion) -> None:
    """Escribe los valores del sistema en la transacción de `sesion`; los del usuario no se tocan."""
    sesion.execute(
        update(DocumentoFila)
        .where(DocumentoFila.id == resultado.documento_id, DocumentoFila.owner_id == resultado.owner_id)
        .values(
            rol_sistema=resultado.rol.value,
            version_sistema=resultado.version.value if resultado.version else None,
            categorias_sistema=[c.value for c in resultado.categorias],
        )
    )


def escribir_codigos_aviso(sesion: Session, resultado: ResultadoLectura) -> None:
    """Guarda los avisos hallados al leer el documento, en la transacción de `sesion`."""
    sesion.execute(
        update(DocumentoFila)
        .where(DocumentoFila.id == resultado.documento_id, DocumentoFila.owner_id == resultado.owner_id)
        .values(codigos_aviso=list(resultado.codigos_aviso) or None)
    )


def con_rol_del_usuario(sesion: Session, documento_id: UUID, *, owner_id: UUID) -> bool:
    """El documento tiene rol del usuario; su fila queda bloqueada hasta el commit."""
    consulta = select(DocumentoFila.rol_usuario).where(
        DocumentoFila.id == documento_id, DocumentoFila.owner_id == owner_id
    )
    return sesion.execute(consulta.with_for_update()).scalar_one_or_none() is not None


def a_documento(fila: DocumentoFila) -> Documento:
    assert fila.licitacion_id is not None  # noqa: S101 - las consultas de licitación filtran por `licitacion_id`
    return Documento(
        id=fila.id,
        licitacion_id=fila.licitacion_id,
        nombre=fila.nombre,
        huella_sha256=fila.huella_sha256,
        tamano_bytes=fila.tamano_bytes,
        creado_en=en_utc(fila.creado_en),
        tipo_contenido=TipoContenido(fila.tipo_contenido),
        origen_zip_id=fila.origen_zip_id,
        ruta_interna=fila.ruta_interna,
        formato=Formato(fila.formato),
        clasificacion=a_clasificacion(fila),
        codigos_aviso=tuple(fila.codigos_aviso or ()),
        linaje_id=fila.linaje_id,
        reemplaza_a=fila.reemplaza_a,
        reemplazado_por=fila.reemplazado_por,
        retirado_en=en_utc(fila.retirado_en) if fila.retirado_en is not None else None,
        revision=fila.revision,
    )


def a_fila(documento: Documento, owner_id: OwnerId) -> DocumentoFila:
    tipo = TipoPropietario.administracion if owner_id == OWNER_ADMINISTRACION else TipoPropietario.empresa
    return DocumentoFila(
        id=documento.id,
        tipo_propietario=tipo.value,
        owner_id=owner_id,
        licitacion_id=documento.licitacion_id,
        nombre=documento.nombre,
        huella_sha256=documento.huella_sha256,
        tamano_bytes=documento.tamano_bytes,
        creado_en=en_utc(documento.creado_en).replace(tzinfo=None),
        tipo_contenido=documento.tipo_contenido.value,
        origen_zip_id=documento.origen_zip_id,
        ruta_interna=documento.ruta_interna,
        formato=documento.formato.value,
        codigos_aviso=list(documento.codigos_aviso) or None,
        linaje_id=documento.linaje,
        reemplaza_a=documento.reemplaza_a,
        reemplazado_por=documento.reemplazado_por,
        retirado_en=en_utc(documento.retirado_en).replace(tzinfo=None) if documento.retirado_en is not None else None,
        revision=documento.revision,
        **_columnas_de_clasificacion(documento.clasificacion),
    )


def _leer_rechazos(
    fabrica: sessionmaker[Session], tipo: TipoPropietario, ambito_id: UUID, owner_id: OwnerId
) -> dict[UUID, list[RechazadoZip]]:
    consulta = (
        select(RechazoZipFila)
        .where(
            RechazoZipFila.tipo_propietario == tipo.value,
            RechazoZipFila.owner_id == owner_id,
            RechazoZipFila.ambito_id == ambito_id,
        )
        .order_by(RechazoZipFila.documento_id, RechazoZipFila.orden)
    )
    rechazos: dict[UUID, list[RechazadoZip]] = {}
    with fabrica() as sesion:
        for fila in sesion.execute(consulta).scalars():
            rechazos.setdefault(fila.documento_id, []).append(
                RechazadoZip(fila.ruta_interna, Causa(fila.causa), fila.existente_id)
            )
    return rechazos


def escribir_expansion(sesion: Session, resultado: ResultadoExpansion) -> set[UUID]:
    """Escribe los hijos y los rechazos de un ZIP en la transacción de `sesion`; da los ids que no se crearon.

    Un hijo cuya huella llegó al destino entre la expansión y el cierre queda como rechazo `duplicado`: se inserta
    en un punto de salvaguarda, y la restricción de huella deshace solo esa fila. Las lecturas llevan `FOR UPDATE`
    (ver `insertar_trabajo`).

    Se insertan por orden de huella: así dos ZIP del mismo destino con archivos comunes toman los bloqueos del índice
    único en el mismo orden. Dentro de un ZIP no hay huellas repetidas; los rechazos conservan el orden del ZIP.
    """
    for recuperado in resultado.recuperados:
        sesion.execute(
            update(DocumentoFila)
            .where(DocumentoFila.id == recuperado.id, DocumentoFila.owner_id == resultado.owner_id)
            .values(
                origen_zip_id=recuperado.origen_zip_id,
                nombre=recuperado.nombre,
                ruta_interna=recuperado.ruta_interna,
                retirado_en=None,
                reemplazado_por=None,
            )
        )
    repetidos: dict[UUID, UUID | None] = {}  # id del hijo que no se creó -> id del que ya estaba
    for hijo in sorted(resultado.hijos, key=lambda h: h.documento.huella_sha256):
        documento = hijo.documento
        fila = (
            a_fila(documento, resultado.owner_id)
            if isinstance(documento, Documento)
            else a_fila_empresa(documento, resultado.owner_id)
        )
        try:
            with sesion.begin_nested():
                sesion.add(fila)
        except IntegrityError as error:
            if not _es_huella_repetida(error):
                raise
            repetidos[documento.id] = sesion.execute(
                select(DocumentoFila.id)
                .where(
                    DocumentoFila.tipo_propietario == resultado.tipo_propietario.value,
                    DocumentoFila.owner_id == resultado.owner_id,
                    DocumentoFila.ambito_id == resultado.ambito_id,
                    DocumentoFila.huella_sha256 == documento.huella_sha256,
                )
                .with_for_update()
            ).scalar_one_or_none()
    rechazados = [
        *resultado.rechazados,
        *(
            RechazadoZip(h.documento.ruta_interna or "", Causa.duplicado, repetidos[h.documento.id])
            for h in resultado.hijos
            if h.documento.id in repetidos
        ),
    ]
    sesion.add_all(
        RechazoZipFila(
            id=uuid4(),
            documento_id=resultado.documento_id,
            tipo_propietario=resultado.tipo_propietario.value,
            owner_id=resultado.owner_id,
            ambito_id=resultado.ambito_id,
            orden=orden,
            ruta_interna=rechazo.ruta_interna,
            causa=rechazo.causa.value,
            existente_id=rechazo.existente_id,
        )
        for orden, rechazo in enumerate(rechazados)
    )
    sesion.flush()
    return set(repetidos)


class DocumentoRepositorio:
    """`RepositorioDocumentos` (`servicios.puertos`) sobre la tabla `documentos`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session], *, esperar: Callable[[float], None] = time.sleep) -> None:
        self._fabrica = fabrica
        self._esperar = esperar  # solo lo cambian las pruebas

    def crear(self, documento: Documento, *, owner_id: OwnerId) -> None:
        """Guarda el documento; `DocumentoExistente` si la licitación ya tiene esa huella."""
        try:
            with self._fabrica.begin() as sesion:
                sesion.add(a_fila(documento, owner_id))
        except IntegrityError as error:
            if not _es_huella_repetida(error):
                raise
            raise DocumentoExistente(documento.huella_sha256) from None

    def eliminar(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> None:
        """Borra el documento de esa licitación y ese propietario; si no existe, no hace nada."""
        with self._fabrica.begin() as sesion:
            sesion.execute(
                delete(DocumentoFila).where(
                    DocumentoFila.id == documento_id,
                    DocumentoFila.licitacion_id == licitacion_id,
                    DocumentoFila.owner_id == owner_id,
                )
            )

    def retirar(
        self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId, retirado_en: datetime
    ) -> list[UUID]:
        """Retira el documento (y los hijos de un ZIP) y anota el cambio; `LicitacionPublicada` si no es un borrador."""

        def transaccion() -> list[UUID]:
            with self._fabrica.begin() as sesion:
                if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                    raise LicitacionPublicada(licitacion_id)
                retirados = _retirar(sesion, documento_id, licitacion_id, owner_id, retirado_en)
                subir_version_cambios(sesion, licitacion_id)
                return retirados

        return repetir_si_hay_interbloqueo(transaccion, OperationalError, self._esperar)

    def reemplazar(self, nuevo: Documento, *, owner_id: OwnerId, retirado_en: datetime) -> list[UUID]:
        """Crea `nuevo` y retira `nuevo.reemplaza_a` (y sus hijos) en una transacción; da los retirados.

        `LicitacionPublicada`, `DocumentoRetirado` si el anterior ya lo está o `DocumentoExistente` si la licitación ya
        tiene esa huella: en los tres casos no cambia nada.
        """
        anterior_id = nuevo.reemplaza_a
        assert anterior_id is not None  # noqa: S101 - lo construye `subida`

        def transaccion() -> list[UUID]:
            with self._fabrica.begin() as sesion:
                licitacion_id = nuevo.licitacion_id
                if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                    raise LicitacionPublicada(licitacion_id)
                retirados = _retirar(sesion, anterior_id, licitacion_id, owner_id, retirado_en)
                if anterior_id not in retirados:
                    raise DocumentoRetirado(anterior_id)
                sesion.execute(
                    update(DocumentoFila)
                    .where(DocumentoFila.id == anterior_id, DocumentoFila.owner_id == owner_id)
                    .values(reemplazado_por=nuevo.id)
                )
                sesion.add(a_fila(nuevo, owner_id))
                subir_version_cambios(sesion, licitacion_id)
                return retirados

        try:
            return repetir_si_hay_interbloqueo(transaccion, OperationalError, self._esperar)
        except IntegrityError as error:
            if not _es_huella_repetida(error):
                raise
            raise DocumentoExistente(nuevo.huella_sha256) from None

    def deshacer_reemplazo(self, nuevo: Documento, retirados: Collection[UUID], *, owner_id: OwnerId) -> None:
        """Borra `nuevo` y devuelve `retirados` a como estaban: la compensación de `reemplazar`."""
        with self._fabrica.begin() as sesion:
            bloquear_licitacion(sesion, nuevo.licitacion_id, owner_id=owner_id)
            sesion.execute(
                update(DocumentoFila)
                .where(DocumentoFila.id.in_(list(retirados)), DocumentoFila.owner_id == owner_id)
                .values(retirado_en=None, reemplazado_por=None)
            )
            sesion.execute(
                delete(DocumentoFila).where(DocumentoFila.id == nuevo.id, DocumentoFila.owner_id == owner_id)
            )

    def huellas_en_uso(self, huellas: Collection[str], *, owner_id: OwnerId) -> set[str]:
        """Cuáles de esas huellas tiene algún documento sin retirar de ese propietario."""
        consulta = select(DocumentoFila.huella_sha256).where(
            DocumentoFila.owner_id == owner_id,
            DocumentoFila.huella_sha256.in_(list(huellas)),
            DocumentoFila.retirado_en.is_(None),
        )
        with self._fabrica() as sesion:
            return set(sesion.execute(consulta).scalars())

    def corregir(
        self, documento_id: UUID, cambios: CorreccionClasificacion, *, licitacion_id: UUID, owner_id: OwnerId
    ) -> None:
        """Escribe los valores del usuario de `cambios`; `LicitacionPublicada` si no es un borrador.

        La licitación se bloquea primero y el cambio anotado en `version_cambios` entra en el mismo commit.
        """
        with self._fabrica.begin() as sesion:
            if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                raise LicitacionPublicada(licitacion_id)
            fila = sesion.execute(
                select(DocumentoFila)
                .where(
                    DocumentoFila.id == documento_id,
                    DocumentoFila.licitacion_id == licitacion_id,
                    DocumentoFila.owner_id == owner_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if fila is not None:
                corregida = corregir_clasificacion(a_clasificacion(fila), cambios)
                for columna, valor in _columnas_de_clasificacion(corregida).items():
                    setattr(fila, columna, valor)
            subir_version_cambios(sesion, licitacion_id)

    def obtener_por_huella(self, licitacion_id: UUID, huella_sha256: str, *, owner_id: OwnerId) -> Documento | None:
        """El documento de esa licitación y ese propietario con esa huella, o `None` (sin listar los demás)."""
        consulta = select(DocumentoFila).where(
            DocumentoFila.licitacion_id == licitacion_id,
            DocumentoFila.huella_sha256 == huella_sha256,
            DocumentoFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_documento(fila) if fila is not None else None

    def obtener(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> Documento | None:
        """El documento de esa licitación y ese propietario, o `None`."""
        consulta = select(DocumentoFila).where(
            DocumentoFila.id == documento_id,
            DocumentoFila.licitacion_id == licitacion_id,
            DocumentoFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_documento(fila) if fila is not None else None

    def rechazados(self, licitacion_id: UUID, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        """Los rechazos de los ZIP de la licitación de ese propietario, por id del ZIP, en una sola consulta."""
        return _leer_rechazos(self._fabrica, TipoPropietario.administracion, licitacion_id, owner_id)

    def listar(self, licitacion_id: UUID, *, owner_id: OwnerId) -> list[Documento]:
        """Los documentos de la licitación de ese propietario, por orden de creación."""
        consulta = (
            select(DocumentoFila)
            .where(DocumentoFila.licitacion_id == licitacion_id, DocumentoFila.owner_id == owner_id)
            .order_by(DocumentoFila.creado_en, DocumentoFila.id)
        )
        with self._fabrica() as sesion:
            return [a_documento(fila) for fila in sesion.execute(consulta).scalars()]


def a_documento_empresa(fila: DocumentoFila) -> DocumentoEmpresa:
    return DocumentoEmpresa(
        id=fila.id,
        nombre=fila.nombre,
        huella_sha256=fila.huella_sha256,
        tamano_bytes=fila.tamano_bytes,
        creado_en=en_utc(fila.creado_en),
        tipo_contenido=TipoContenido(fila.tipo_contenido),
        origen_zip_id=fila.origen_zip_id,
        ruta_interna=fila.ruta_interna,
        formato=Formato(fila.formato),
    )


def a_fila_empresa(documento: DocumentoEmpresa, owner_id: OwnerId) -> DocumentoFila:
    return DocumentoFila(
        id=documento.id,
        tipo_propietario=TipoPropietario.empresa.value,
        owner_id=owner_id,
        licitacion_id=None,
        nombre=documento.nombre,
        huella_sha256=documento.huella_sha256,
        tamano_bytes=documento.tamano_bytes,
        creado_en=en_utc(documento.creado_en).replace(tzinfo=None),
        tipo_contenido=documento.tipo_contenido.value,
        origen_zip_id=documento.origen_zip_id,
        ruta_interna=documento.ruta_interna,
        formato=documento.formato.value,
        linaje_id=documento.id,
    )


def _retirar(
    sesion: Session, documento_id: UUID, licitacion_id: UUID, owner_id: OwnerId, ahora: datetime
) -> list[UUID]:
    """Retira el documento y, si es un ZIP, sus hijos; da los que no estaban ya retirados.

    La licitación ya está bloqueada: aquí se bloquean los documentos.
    """
    consulta = (
        select(DocumentoFila)
        .where(
            DocumentoFila.licitacion_id == licitacion_id,
            DocumentoFila.owner_id == owner_id,
            or_(DocumentoFila.id == documento_id, DocumentoFila.origen_zip_id == documento_id),
        )
        .with_for_update()
    )
    filas = [f for f in sesion.execute(consulta).scalars() if f.retirado_en is None]
    for fila in filas:
        fila.retirado_en = en_utc(ahora).replace(tzinfo=None)
    return [f.id for f in filas]


def _de_la_empresa(owner_id: OwnerId) -> tuple[Any, ...]:
    """El filtro de un documento de repositorio: de esa empresa y sin licitación."""
    return (
        DocumentoFila.tipo_propietario == TipoPropietario.empresa.value,
        DocumentoFila.owner_id == owner_id,
        DocumentoFila.licitacion_id.is_(None),
    )


class DocumentoEmpresaRepositorio:
    """`RepositorioDocumentosEmpresa` (`servicios.puertos`) sobre la tabla `documentos`. Todo filtra por la empresa."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def crear(self, documento: DocumentoEmpresa, *, owner_id: OwnerId) -> None:
        """Guarda el documento; `DocumentoExistente` si el repositorio de la empresa ya tiene esa huella."""
        try:
            with self._fabrica.begin() as sesion:
                sesion.add(a_fila_empresa(documento, owner_id))
        except IntegrityError as error:
            if not _es_huella_repetida(error):
                raise
            raise DocumentoExistente(documento.huella_sha256) from None

    def obtener(self, documento_id: UUID, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        """El documento de ese repositorio, o `None`."""
        consulta = select(DocumentoFila).where(DocumentoFila.id == documento_id, *_de_la_empresa(owner_id))
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_documento_empresa(fila) if fila is not None else None

    def obtener_por_huella(self, huella_sha256: str, *, owner_id: OwnerId) -> DocumentoEmpresa | None:
        """El documento de ese repositorio con esa huella, o `None`."""
        consulta = select(DocumentoFila).where(DocumentoFila.huella_sha256 == huella_sha256, *_de_la_empresa(owner_id))
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_documento_empresa(fila) if fila is not None else None

    def eliminar(self, documento_id: UUID, *, owner_id: OwnerId) -> None:
        """Borra el documento de ese repositorio; si no existe, no hace nada."""
        with self._fabrica.begin() as sesion:
            sesion.execute(delete(DocumentoFila).where(DocumentoFila.id == documento_id, *_de_la_empresa(owner_id)))

    def rechazados(self, *, owner_id: OwnerId) -> dict[UUID, list[RechazadoZip]]:
        """Los rechazos de los ZIP del repositorio de la empresa, por id del ZIP, en una sola consulta."""
        return _leer_rechazos(self._fabrica, TipoPropietario.empresa, owner_id, owner_id)

    def listar(self, *, owner_id: OwnerId) -> list[DocumentoEmpresa]:
        """Los documentos del repositorio por orden de creación."""
        consulta = (
            select(DocumentoFila).where(*_de_la_empresa(owner_id)).order_by(DocumentoFila.creado_en, DocumentoFila.id)
        )
        with self._fabrica() as sesion:
            return [a_documento_empresa(fila) for fila in sesion.execute(consulta).scalars()]
