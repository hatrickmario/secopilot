"""Tabla `documentos` y su repositorio sobre MariaDB (FR-02, ADR-008 §3.4).

La huella SHA-256 es única por ámbito: dentro de una licitación o dentro del repositorio de una empresa, adjuntar dos
veces el mismo contenido es un duplicado, con cualquier nombre. Un documento de empresa lleva `licitacion_id` nulo y
`owner_id` = la empresa; `ambito_id` (columna generada) es el uno o el otro, y es lo que hace único el índice.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, Computed, ForeignKey, Index, String, UniqueConstraint, Uuid, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Documento, DocumentoEmpresa, DocumentoExistente
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import Base
from secopilot.persistencia.trabajos import HORA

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
    nombre: Mapped[str] = mapped_column(String(255))
    huella_sha256: Mapped[str] = mapped_column(String(64))
    tamano_bytes: Mapped[int] = mapped_column(BigInteger)
    creado_en: Mapped[datetime] = mapped_column(HORA)


def a_documento(fila: DocumentoFila) -> Documento:
    assert fila.licitacion_id is not None  # noqa: S101 - las consultas de licitación filtran por `licitacion_id`
    return Documento(
        id=fila.id,
        licitacion_id=fila.licitacion_id,
        nombre=fila.nombre,
        huella_sha256=fila.huella_sha256,
        tamano_bytes=fila.tamano_bytes,
        creado_en=en_utc(fila.creado_en),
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
    )


class DocumentoRepositorio:
    """`RepositorioDocumentos` (`servicios.puertos`) sobre la tabla `documentos`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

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
    )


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

    def listar(self, *, owner_id: OwnerId) -> list[DocumentoEmpresa]:
        """Los documentos del repositorio por orden de creación."""
        consulta = (
            select(DocumentoFila).where(*_de_la_empresa(owner_id)).order_by(DocumentoFila.creado_en, DocumentoFila.id)
        )
        with self._fabrica() as sesion:
            return [a_documento_empresa(fila) for fila in sesion.execute(consulta).scalars()]
