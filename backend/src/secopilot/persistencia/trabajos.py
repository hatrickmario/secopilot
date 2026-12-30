"""Tabla `trabajos` y su almacén sobre MariaDB (ADR-008 §3.7).

Implementa `AlmacenTrabajos` (`servicios.puertos`). Cada método abre su propia transacción corta: nunca hay una abierta
mientras un trabajo se procesa. El almacén no se llama `...Repositorio` porque la cola opera sobre todos los
propietarios (`@acceso_global`, §3.4) y los filtra por ellos solo cuando el llamador lo pide.
"""

import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import Index, Integer, Select, String, Uuid, column, delete, exists, or_, select, table, update
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.bloques import ResultadoLectura
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.cumplimiento import OrigenResultado, ResultadoValoracion, valoracion_fallida
from secopilot.dominio.documentos import DocumentoEnProceso, DocumentoRetirado, ResultadoClasificacion
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.licitaciones import EstadoLicitacion, LicitacionPublicada
from secopilot.dominio.requisitos import EtapaOmitida, ExtraccionOmitida, ResultadoExtraccion
from secopilot.dominio.resultados import ResultadoDeDocumento, ResultadoEtapa
from secopilot.dominio.revision import ResultadoValidacion, estado_tras_validacion
from secopilot.dominio.trabajos import (
    ETAPAS_DE_BORRADOR,
    ETAPAS_DE_DOCUMENTO,
    Ambito,
    Cierre,
    DocumentoSinTrabajo,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
    escribe_en_borrador,
    hora_utc_sin_zona,
)
from secopilot.dominio.zip import ResultadoExpansion
from secopilot.persistencia.base import HORA, Base
from secopilot.persistencia.bloques import escribir_resultado
from secopilot.persistencia.documentos import (
    con_rol_del_usuario,
    escribir_clasificacion,
    escribir_codigos_aviso,
    escribir_expansion,
)
from secopilot.persistencia.interbloqueos import (
    INTENTOS_INTERBLOQUEO as INTENTOS_INTERBLOQUEO,  # lo comprueban las pruebas
)
from secopilot.persistencia.interbloqueos import (
    repetir_si_hay_interbloqueo,
)
from secopilot.persistencia.licitaciones import bloquear_licitacion, subir_version_cambios
from secopilot.persistencia.requisitos import RequisitoFila, escribir_extraccion, escribir_validacion
from secopilot.persistencia.resultados import escribir_valoracion

# Solo las columnas que `cerrar` consulta; `documentos.py` importa de este módulo, así que no se puede importar su modelo.
_DOCUMENTOS = table(
    "documentos",
    column("id", Uuid(native_uuid=True)),
    column("tipo_propietario", String(20)),
    column("owner_id", Uuid(native_uuid=True)),
    column("licitacion_id", Uuid(native_uuid=True)),
    column("retirado_en", HORA),
    column("revision", Integer),
)

_LICITACIONES = table(
    "licitaciones",
    column("id", Uuid(native_uuid=True)),
    column("owner_id", Uuid(native_uuid=True)),
    column("estado", String(20)),
    column("version_extraccion", Integer),
)

Reloj = Callable[[], datetime]


class TrabajoFila(Base):
    """Fila de `trabajos`."""

    __tablename__ = "trabajos"
    __table_args__ = (
        Index("ix_trabajos_estado_creado_en", "estado", "creado_en"),
        Index("ix_trabajos_ambito", "ambito", "ambito_id"),
        Index("ix_trabajos_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito: Mapped[str] = mapped_column(String(20))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    version_ambito: Mapped[int] = mapped_column(Integer)
    etapa: Mapped[str] = mapped_column(String(20))
    unidad_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    version_prompt: Mapped[str] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(String(20))
    intentos: Mapped[int] = mapped_column(Integer)
    token_reclamo: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True))
    latido: Mapped[datetime | None] = mapped_column(HORA)
    huella_trabajo: Mapped[str] = mapped_column(String(64), unique=True)
    causa_fallo: Mapped[str | None] = mapped_column(String(255))
    traceparent: Mapped[str | None] = mapped_column(String(64))
    creado_en: Mapped[datetime] = mapped_column(HORA)
    actualizado_en: Mapped[datetime] = mapped_column(HORA)
    revision_unidad: Mapped[int] = mapped_column(Integer, server_default="1")


# `dominio.trabajos.escribe_en_borrador` como condición SQL.
_ESCRIBE_EN_BORRADOR = or_(
    TrabajoFila.etapa.in_([e.value for e in ETAPAS_DE_BORRADOR]),
    (TrabajoFila.etapa == Etapa.lectura.value) & (TrabajoFila.revision_unidad > 1),
)


def a_trabajo(fila: TrabajoFila) -> Trabajo:
    return Trabajo(
        id=fila.id,
        tipo_propietario=TipoPropietario(fila.tipo_propietario),
        owner_id=fila.owner_id,
        ambito=Ambito(fila.ambito),
        ambito_id=fila.ambito_id,
        version_ambito=fila.version_ambito,
        etapa=Etapa(fila.etapa),
        unidad_id=fila.unidad_id,
        version_prompt=fila.version_prompt,
        estado=EstadoTrabajo(fila.estado),
        intentos=fila.intentos,
        token_reclamo=fila.token_reclamo,
        latido=fila.latido,
        huella_trabajo=fila.huella_trabajo,
        causa_fallo=fila.causa_fallo,
        traceparent=fila.traceparent,
        creado_en=fila.creado_en,
        actualizado_en=fila.actualizado_en,
        revision_unidad=fila.revision_unidad,
    )


def a_fila_trabajo(trabajo: Trabajo) -> TrabajoFila:
    return TrabajoFila(
        id=trabajo.id,
        tipo_propietario=trabajo.tipo_propietario.value,
        owner_id=trabajo.owner_id,
        ambito=trabajo.ambito.value,
        ambito_id=trabajo.ambito_id,
        version_ambito=trabajo.version_ambito,
        etapa=trabajo.etapa.value,
        unidad_id=trabajo.unidad_id,
        version_prompt=trabajo.version_prompt,
        estado=trabajo.estado.value,
        intentos=trabajo.intentos,
        token_reclamo=trabajo.token_reclamo,
        latido=trabajo.latido,
        huella_trabajo=trabajo.huella_trabajo,
        causa_fallo=trabajo.causa_fallo,
        traceparent=trabajo.traceparent,
        creado_en=trabajo.creado_en,
        actualizado_en=trabajo.actualizado_en,
        revision_unidad=trabajo.revision_unidad,
    )


def insertar_trabajo(sesion: Session, nuevo: NuevoTrabajo, ahora: datetime) -> UUID:
    """Inserta el trabajo o devuelve el que ya tiene su huella, también si otro proceso encola lo mismo a la vez.

    `INSERT ... ON DUPLICATE KEY UPDATE id = id` espera a la otra transacción si la huella está en juego y no
    falla ni cambia nada cuando ya existe. La relectura lleva `FOR UPDATE`: con REPEATABLE READ una lectura
    normal ve la instantánea de la transacción y no la fila que la otra acaba de confirmar. No se usa
    `VALUES(id)`: reescribiría el identificador del trabajo existente.
    """
    trabajo = crear_trabajo(nuevo, uuid4(), ahora)
    fila = a_fila_trabajo(trabajo)
    tabla = Base.metadata.tables[TrabajoFila.__tablename__]  # DML de Core: sin el camino de inserción masiva del ORM
    valores = {columna.key: getattr(fila, columna.key) for columna in tabla.columns}
    sesion.execute(mysql.insert(tabla).values(valores).on_duplicate_key_update(id=tabla.c.id))
    return sesion.execute(
        select(TrabajoFila.id).where(TrabajoFila.huella_trabajo == trabajo.huella_trabajo).with_for_update()
    ).scalar_one()


class AlmacenTrabajosSql:
    """`AlmacenTrabajos` sobre la tabla `trabajos`. El reclamo usa `SELECT ... FOR UPDATE SKIP LOCKED`."""

    def __init__(
        self, fabrica: sessionmaker[Session], reloj: Reloj, *, esperar: Callable[[float], None] = time.sleep
    ) -> None:
        self._fabrica = fabrica
        self._reloj = reloj
        self._esperar = esperar  # solo lo cambian las pruebas

    def _ahora(self) -> datetime:
        """Hora UTC sin zona: así se guarda y se compara (igual que `AlmacenTrabajosMemoria`)."""
        return hora_utc_sin_zona(self._reloj())

    def encolar(self, nuevo: NuevoTrabajo) -> UUID:
        """Encola el trabajo; si ya existe uno con la misma huella, devuelve el existente."""
        with self._fabrica.begin() as sesion:
            return insertar_trabajo(sesion, nuevo, self._ahora())

    def obtener(self, trabajo_id: UUID) -> Trabajo | None:
        """Lectura por identificador, sin propietario: solo para pruebas (ver `AlmacenTrabajos`)."""
        with self._fabrica() as sesion:
            fila = sesion.get(TrabajoFila, trabajo_id)
            return a_trabajo(fila) if fila is not None else None

    def listar_ambito(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[Trabajo]:
        """Los trabajos de un ámbito que son de ese propietario (tipo y `owner_id`), por orden de creación."""
        consulta = select(TrabajoFila).where(
            TrabajoFila.ambito == ambito.value,
            TrabajoFila.ambito_id == ambito_id,
            TrabajoFila.tipo_propietario == tipo_propietario.value,
            TrabajoFila.owner_id == owner_id,
        )
        return self._leer(consulta)

    def listar_version(
        self, ambito: Ambito, ambito_id: UUID, version_ambito: int, *, tipo_propietario: TipoPropietario
    ) -> list[Trabajo]:
        """Los trabajos de esa versión del ámbito de ese tipo de propietario (ver `AlmacenTrabajos`); la versión se filtra en SQL."""
        return self._leer(
            select(TrabajoFila).where(
                TrabajoFila.ambito == ambito.value,
                TrabajoFila.ambito_id == ambito_id,
                TrabajoFila.version_ambito == version_ambito,
                TrabajoFila.tipo_propietario == tipo_propietario.value,
            )
        )

    def listar_ambito_global(self, ambito: Ambito, ambito_id: UUID) -> list[Trabajo]:
        """Los trabajos de un ámbito de cualquier propietario: solo para pruebas (ver `AlmacenTrabajos`)."""
        return self._leer(
            select(TrabajoFila).where(TrabajoFila.ambito == ambito.value, TrabajoFila.ambito_id == ambito_id)
        )

    def _leer(self, consulta: Select[TrabajoFila]) -> list[Trabajo]:
        with self._fabrica() as sesion:
            filas = sesion.execute(consulta.order_by(TrabajoFila.creado_en, TrabajoFila.id)).scalars()
            return [a_trabajo(fila) for fila in filas]

    def reclamar(self, etapas: Collection[Etapa]) -> Trabajo | None:
        """Toma el trabajo pendiente más antiguo de esas etapas: pasa a `en_curso`, suma un intento y recibe un token.

        Con varios workers a la vez, InnoDB puede abortar la transacción por interbloqueo (1213) aunque la consulta
        salte las filas bloqueadas: el `UPDATE` de `estado` también bloquea entradas del índice
        `ix_trabajos_estado_creado_en`. La transacción se repite entera hasta `INTENTOS_INTERBLOQUEO` veces, con una
        espera corta; si se aborta en todas, el error sube al worker. Repetirla es seguro: el aborto deshace todo.
        """
        if not etapas:
            return None
        return self._repetir_si_hay_interbloqueo(lambda: self._reclamar_una_vez(etapas), OperationalError)

    def _repetir_si_hay_interbloqueo[T](self, transaccion: Callable[[], T], errores: type[DBAPIError]) -> T:
        return repetir_si_hay_interbloqueo(transaccion, errores, self._esperar)

    def _reclamar_una_vez(self, etapas: Collection[Etapa]) -> Trabajo | None:
        consulta = (
            select(TrabajoFila)
            .where(
                TrabajoFila.estado == EstadoTrabajo.pendiente.value, TrabajoFila.etapa.in_([e.value for e in etapas])
            )
            .order_by(TrabajoFila.creado_en, TrabajoFila.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        with self._fabrica.begin() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            if fila is None:
                return None
            ahora = self._ahora()
            fila.estado = EstadoTrabajo.en_curso.value
            fila.intentos += 1
            fila.token_reclamo = uuid4()
            fila.latido = ahora
            fila.actualizado_en = ahora
            sesion.flush()
            return a_trabajo(fila)

    def reabrir(self, trabajo_id: UUID, *, ambito_id: UUID, documento_id: UUID, owner_id: OwnerId) -> Trabajo | None:
        """Devuelve a `pendiente`, sin intentos ni causa, un trabajo `fallido` de la licitación; `None` si no lo está.

        En una transacción que bloquea licitación, documento y trabajo, en ese orden, y anota el cambio.
        `LicitacionPublicada` si no es un borrador; `DocumentoRetirado` si `documento_id` lo está.
        """

        def transaccion() -> Trabajo | None:
            with self._fabrica.begin() as sesion:
                if bloquear_licitacion(sesion, ambito_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                    raise LicitacionPublicada(ambito_id)
                documento = sesion.execute(
                    select(_DOCUMENTOS.c.retirado_en, _DOCUMENTOS.c.revision)
                    .where(_DOCUMENTOS.c.id == documento_id, _DOCUMENTOS.c.owner_id == owner_id)
                    .with_for_update()
                ).first()
                if documento is not None and documento.retirado_en is not None:
                    raise DocumentoRetirado(documento_id)
                fila = sesion.execute(
                    select(TrabajoFila)
                    .where(
                        TrabajoFila.id == trabajo_id,
                        TrabajoFila.ambito == Ambito.licitacion.value,
                        TrabajoFila.ambito_id == ambito_id,
                        TrabajoFila.tipo_propietario == TipoPropietario.administracion.value,
                        TrabajoFila.owner_id == owner_id,
                        TrabajoFila.estado == EstadoTrabajo.fallido.value,
                    )
                    .with_for_update()
                ).scalar_one_or_none()
                revision = documento.revision if documento is not None else 1
                if fila is not None and fila.etapa == Etapa.validacion.value:
                    propuesta = sesion.execute(
                        select(RequisitoFila.revision_extraccion)
                        .where(RequisitoFila.id == fila.unidad_id, RequisitoFila.owner_id == owner_id)
                        .with_for_update()
                    ).scalar_one_or_none()
                    revision = propuesta if propuesta is not None else revision
                # El de una revisión anterior ya no se reintenta.
                if fila is None or fila.revision_unidad < revision:
                    return None
                fila.estado = EstadoTrabajo.pendiente.value
                fila.intentos = 0
                fila.token_reclamo = None
                fila.latido = None
                fila.causa_fallo = None
                fila.actualizado_en = self._ahora()
                sesion.flush()
                subir_version_cambios(sesion, ambito_id)
                return a_trabajo(fila)

        return self._repetir_si_hay_interbloqueo(transaccion, OperationalError)

    def reextraer(self, nuevo: NuevoTrabajo) -> int:
        """Sube la revisión del documento y encola `nuevo` (su `lectura`) con ella; da la revisión.

        En una transacción que bloquea licitación, documento y trabajos, en ese orden, y anota el cambio: dos
        peticiones a la vez no suben dos revisiones, y si el encolado falla no queda nada.
        """
        licitacion_id, documento_id, owner_id = nuevo.ambito_id, nuevo.unidad_id, OwnerId(nuevo.owner_id)

        def transaccion() -> int:
            with self._fabrica.begin() as sesion:
                if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                    raise LicitacionPublicada(licitacion_id)
                propio = (_DOCUMENTOS.c.id == documento_id, _DOCUMENTOS.c.owner_id == owner_id)
                documento = sesion.execute(
                    select(_DOCUMENTOS.c.retirado_en, _DOCUMENTOS.c.revision).where(*propio).with_for_update()
                ).one()
                if documento.retirado_en is not None:
                    raise DocumentoRetirado(documento_id)
                sin_terminar = sesion.execute(
                    select(TrabajoFila.id)
                    .where(
                        TrabajoFila.ambito == Ambito.licitacion.value,
                        TrabajoFila.ambito_id == licitacion_id,
                        TrabajoFila.unidad_id == documento_id,
                        TrabajoFila.etapa.in_([e.value for e in ETAPAS_DE_DOCUMENTO]),
                        TrabajoFila.estado.in_([EstadoTrabajo.pendiente.value, EstadoTrabajo.en_curso.value]),
                    )
                    .with_for_update()
                ).first()
                if sin_terminar is not None:
                    raise DocumentoEnProceso(documento_id)
                revision = int(documento.revision) + 1
                sesion.execute(update(_DOCUMENTOS).where(*propio).values(revision=revision))
                insertar_trabajo(sesion, replace(nuevo, revision_unidad=revision), self._ahora())
                subir_version_cambios(sesion, licitacion_id)
                return revision

        return self._repetir_si_hay_interbloqueo(transaccion, OperationalError)

    def borradores(self) -> list[tuple[UUID, OwnerId]]:
        """Cada licitación en borrador con su propietario, de todos: solo para la reconciliación (`@acceso_global`)."""
        consulta = select(_LICITACIONES.c.id, _LICITACIONES.c.owner_id).where(
            _LICITACIONES.c.estado == EstadoLicitacion.borrador.value
        )
        with self._fabrica() as sesion:
            return [(fila.id, OwnerId(fila.owner_id)) for fila in sesion.execute(consulta)]

    def documentos_sin_trabajo(self) -> list[DocumentoSinTrabajo]:
        """Los documentos sin retirar sin ningún trabajo, de todos los propietarios (`@acceso_global`).

        En una licitación, que debe ser un borrador, se miran los trabajos de su versión vigente y de la revisión actual
        del documento.
        """
        documento = _DOCUMENTOS.c
        de_licitacion = (
            select(
                documento.tipo_propietario,
                documento.owner_id,
                documento.licitacion_id,
                documento.id,
                documento.revision,
            )
            .join(_LICITACIONES, _LICITACIONES.c.id == documento.licitacion_id)
            .where(
                documento.retirado_en.is_(None),
                _LICITACIONES.c.estado == EstadoLicitacion.borrador.value,
                ~exists().where(
                    TrabajoFila.unidad_id == documento.id,
                    TrabajoFila.ambito == Ambito.licitacion.value,
                    TrabajoFila.ambito_id == documento.licitacion_id,
                    TrabajoFila.version_ambito == _LICITACIONES.c.version_extraccion,
                    TrabajoFila.revision_unidad == documento.revision,
                ),
            )
        )
        de_repositorio = select(
            documento.tipo_propietario, documento.owner_id, documento.owner_id, documento.id, documento.revision
        ).where(
            documento.retirado_en.is_(None),
            documento.licitacion_id.is_(None),
            ~exists().where(
                TrabajoFila.unidad_id == documento.id,
                TrabajoFila.ambito == Ambito.repositorio.value,
                TrabajoFila.ambito_id == documento.owner_id,
            ),
        )
        with self._fabrica() as sesion:
            return [
                DocumentoSinTrabajo(TipoPropietario(tipo), owner_id, ambito_id, documento_id, revision)
                for consulta in (de_licitacion, de_repositorio)
                for tipo, owner_id, ambito_id, documento_id, revision in sesion.execute(consulta)
            ]

    def cerrar(
        self,
        trabajo_id: UUID,
        token_reclamo: UUID,
        estado: EstadoTrabajo,
        causa: str | None = None,
        siguientes: Sequence[NuevoTrabajo] = (),
        resultado: ResultadoEtapa | None = None,
    ) -> Cierre:
        """Cierra el trabajo, escribe su resultado y encola los siguientes en la misma transacción, si el token es suyo.

        `perdido` si el trabajo se reencoló mientras tanto: no se escribe nada, tampoco el resultado. `descartado` si es
        una `clasificacion`, una `extraccion`, una `validacion`, una relectura o la expansión de un ZIP de una
        licitación ya publicada: queda `hecho` sin escribir en ella. Como `reclamar`, repite la transacción entera si InnoDB la aborta por interbloqueo.
        """
        ahora = self._ahora()
        licitacion_id = None
        if isinstance(resultado, ResultadoExpansion):
            if resultado.tipo_propietario is TipoPropietario.administracion:  # su ámbito es la licitación
                licitacion_id = resultado.ambito_id
        elif estado is not EstadoTrabajo.pendiente and not (
            isinstance(resultado, ResultadoIndexacion | ResultadoValoracion)
            or (isinstance(resultado, ResultadoLectura) and resultado.revision == 1)  # la primera no se descarta
        ):
            licitacion_id = self._licitacion_de_requisitos(trabajo_id)
        # Solo una `clasificacion` fallida encola otra etapa, y solo con rol del usuario (`_cerrar_una_vez`).
        if estado is EstadoTrabajo.fallido and siguientes and self._etapa_de(trabajo_id) is not Etapa.clasificacion:
            siguientes = ()
        return self._repetir_si_hay_interbloqueo(
            lambda: self._cerrar_una_vez(
                trabajo_id, token_reclamo, estado, causa, siguientes, resultado, licitacion_id, ahora
            ),
            DBAPIError,
        )

    def _cerrar_una_vez(
        self,
        trabajo_id: UUID,
        token_reclamo: UUID,
        estado: EstadoTrabajo,
        causa: str | None,
        siguientes: Sequence[NuevoTrabajo],
        resultado: ResultadoEtapa | None,
        licitacion_id: UUID | None,
        ahora: datetime,
    ) -> Cierre:
        with self._fabrica.begin() as sesion:
            cierre = Cierre.escrito
            # Se bloquea antes que el documento y el trabajo: mismo orden en todas las transacciones.
            if licitacion_id is not None and bloquear_licitacion(sesion, licitacion_id) is EstadoLicitacion.publicada:
                estado, causa, siguientes, resultado = EstadoTrabajo.hecho, None, (), None
                licitacion_id, cierre = None, Cierre.descartado
            pendiente = resultado if estado is EstadoTrabajo.hecho else None
            if isinstance(pendiente, ResultadoDeDocumento):
                revision = self._revision_del_documento(sesion, pendiente)
                if revision is None:
                    # El documento se quitó mientras corría la etapa: escribir violaría la FK. Se cierra sin escribir.
                    estado, causa, siguientes, pendiente = EstadoTrabajo.fallido, pendiente.causa_retirado, (), None
                elif isinstance(pendiente, ResultadoExtraccion) and pendiente.revision < revision:
                    # La extracción de una revisión anterior llegó después de la reextracción: se omite.
                    siguientes, pendiente = (
                        (),
                        ExtraccionOmitida(
                            pendiente.tipo_propietario, pendiente.owner_id, pendiente.ambito_id, pendiente.documento_id
                        ),
                    )
            if isinstance(pendiente, ResultadoExpansion) and self._documento_retirado(sesion, pendiente):
                # El ZIP se retiró mientras se expandía: sus archivos no se crean.
                siguientes, pendiente = (
                    (),
                    EtapaOmitida(
                        pendiente.tipo_propietario, pendiente.owner_id, pendiente.ambito_id, pendiente.documento_id
                    ),
                )
            if (
                estado is EstadoTrabajo.fallido
                and siguientes
                and not con_rol_del_usuario(sesion, siguientes[0].unidad_id, owner_id=siguientes[0].owner_id)
            ):
                siguientes = ()
            suyo = (
                TrabajoFila.id == trabajo_id,
                TrabajoFila.token_reclamo == token_reclamo,
                TrabajoFila.estado == EstadoTrabajo.en_curso.value,
            )
            if type(pendiente) is EtapaOmitida and not self._documento_retirado(sesion, pendiente):
                # Se omitió por retirado y un ZIP nuevo lo recuperó mientras tanto: se ejecuta otra vez.
                actualizado = sesion.execute(
                    update(TrabajoFila)
                    .where(*suyo)
                    .values(
                        estado=EstadoTrabajo.pendiente.value,
                        intentos=0,
                        token_reclamo=None,
                        latido=None,
                        actualizado_en=ahora,
                    )
                )
            elif isinstance(pendiente, EtapaOmitida):
                # Sin fila, se puede volver a encolar con la misma huella si el documento recupera la vigencia.
                actualizado = sesion.execute(delete(TrabajoFila).where(*suyo))
            else:
                actualizado = sesion.execute(
                    update(TrabajoFila)
                    .where(*suyo)
                    .values(
                        estado=estado.value, causa_fallo=causa, token_reclamo=None, latido=None, actualizado_en=ahora
                    )
                )
            if actualizado.rowcount == 0:  # type: ignore[attr-defined]
                return Cierre.perdido
            if licitacion_id is not None:
                subir_version_cambios(sesion, licitacion_id)
            if isinstance(pendiente, ResultadoExtraccion):
                escribir_extraccion(sesion, pendiente)
            elif isinstance(pendiente, ResultadoValidacion):
                escribir_validacion(
                    sesion,
                    pendiente.requisito_id,
                    owner_id=pendiente.owner_id,
                    estado=pendiente.estado,
                    motivo=pendiente.motivo,
                    revision=pendiente.revision,
                )
            elif isinstance(pendiente, ResultadoValoracion):
                escribir_valoracion(sesion, pendiente)
            elif isinstance(pendiente, ResultadoClasificacion):
                escribir_clasificacion(sesion, pendiente)
            elif isinstance(pendiente, ResultadoExpansion):
                omitidos = escribir_expansion(sesion, pendiente)
                siguientes = [n for n in siguientes if n.unidad_id not in omitidos]
            elif pendiente is not None and not isinstance(pendiente, EtapaOmitida):
                escribir_resultado(sesion, pendiente)
                if isinstance(pendiente, ResultadoLectura):
                    escribir_codigos_aviso(sesion, pendiente)
            if estado is EstadoTrabajo.fallido:
                self._al_fallar(sesion, sesion.get_one(TrabajoFila, trabajo_id), causa)
            for nuevo in siguientes:
                insertar_trabajo(sesion, nuevo, self._ahora())
            return cierre

    def _licitacion_de_requisitos(self, trabajo_id: UUID) -> UUID | None:
        """La licitación en la que escribe el cierre de ese trabajo, o `None` si es otra etapa.

        Lee en su propia sesión, antes de la transacción de escritura: una lectura sin bloqueo dentro de ella fijaría
        su instantánea y MariaDB respondería 1020 al bloquear o escribir lo que otra confirmó después. Las columnas
        que consulta no cambian en la vida del trabajo.
        """
        consulta = select(TrabajoFila.ambito_id).where(
            TrabajoFila.id == trabajo_id,
            TrabajoFila.ambito == Ambito.licitacion.value,
            _ESCRIBE_EN_BORRADOR,
        )
        with self._fabrica() as sesion:
            return sesion.execute(consulta).scalar_one_or_none()

    def _etapa_de(self, trabajo_id: UUID) -> Etapa | None:
        """La etapa del trabajo, que no cambia en su vida; en su propia sesión, como `_licitacion_de_requisitos`."""
        consulta = select(TrabajoFila.etapa).where(TrabajoFila.id == trabajo_id)
        with self._fabrica() as sesion:
            etapa = sesion.execute(consulta).scalar_one_or_none()
        return Etapa(etapa) if etapa is not None else None

    @staticmethod
    def _al_fallar(sesion: Session, fila: TrabajoFila, causa: str | None) -> None:
        """Lo que deja un trabajo que acaba `fallido`, por lo que sea.

        `validacion` deja su requisito `pendiente_revision` (FR-30) y `valoracion`, su resultado `no_analizado` con la
        causa (FR-14).
        """
        if fila.etapa == Etapa.validacion.value:
            estado, motivo = estado_tras_validacion(None)
            escribir_validacion(
                sesion,
                fila.unidad_id,
                owner_id=fila.owner_id,
                estado=estado,
                motivo=motivo,
                revision=fila.revision_unidad,
            )
        elif fila.etapa == Etapa.valoracion.value:
            escribir_valoracion(
                sesion,
                ResultadoValoracion(
                    tipo_propietario=TipoPropietario(fila.tipo_propietario),
                    owner_id=OwnerId(fila.owner_id),
                    ambito_id=fila.ambito_id,
                    version_analisis=fila.version_ambito,
                    requisito_id=fila.unidad_id,
                    valoracion=valoracion_fallida(causa),
                    origen=OrigenResultado.regla,
                ),
            )

    @staticmethod
    def _documento_retirado(sesion: Session, resultado: ResultadoDeDocumento) -> bool:
        retirado_en = sesion.execute(
            select(_DOCUMENTOS.c.retirado_en)
            .where(_DOCUMENTOS.c.id == resultado.documento_id, _DOCUMENTOS.c.owner_id == resultado.owner_id)
            .with_for_update()
        ).scalar_one_or_none()
        return retirado_en is not None

    @staticmethod
    def _revision_del_documento(sesion: Session, resultado: ResultadoDeDocumento) -> int | None:
        """La revisión del documento, o `None` si ya no está en `documentos` con ese propietario.

        La fila queda bloqueada hasta el commit.
        """
        fila = sesion.execute(
            select(_DOCUMENTOS.c.revision)
            .where(
                _DOCUMENTOS.c.id == resultado.documento_id,
                _DOCUMENTOS.c.tipo_propietario == resultado.tipo_propietario.value,
                _DOCUMENTOS.c.owner_id == resultado.owner_id,
            )
            .with_for_update()
        ).first()
        return int(fila[0]) if fila is not None else None

    def latir(self, tokens: Collection[UUID]) -> int:
        """Actualiza el latido de los trabajos `en_curso` con esos tokens."""
        if not tokens:
            return 0
        with self._fabrica.begin() as sesion:
            resultado = sesion.execute(
                update(TrabajoFila)
                .where(TrabajoFila.token_reclamo.in_(list(tokens)), TrabajoFila.estado == EstadoTrabajo.en_curso.value)
                .values(latido=self._ahora())
            )
            return int(resultado.rowcount)  # type: ignore[attr-defined]

    def reencolar_vencidos(
        self,
        vencimiento_s: int,
        intentos_max: int,
        tras_agotar: Callable[[Trabajo], Sequence[NuevoTrabajo]] | None = None,
    ) -> int:
        """Devuelve a `pendiente` los `en_curso` sin latido desde hace `vencimiento_s`; sin intentos, `fallido`.

        Una `clasificacion` que acaba así encola, en la misma transacción, lo que dé `tras_agotar` si el documento
        tiene rol del usuario, como `cerrar`.
        """
        ahora = self._ahora()
        limite = ahora - timedelta(seconds=vencimiento_s)
        consulta = (
            select(TrabajoFila)
            .where(TrabajoFila.estado == EstadoTrabajo.en_curso.value, TrabajoFila.latido < limite)
            .with_for_update(skip_locked=True)
        )
        agotadas = (
            select(TrabajoFila.ambito_id)
            .where(
                TrabajoFila.estado == EstadoTrabajo.en_curso.value,
                TrabajoFila.latido < limite,
                TrabajoFila.intentos >= intentos_max,
                TrabajoFila.ambito == Ambito.licitacion.value,
                _ESCRIBE_EN_BORRADOR,
            )
            .distinct()
        )
        # En su propia sesión, por lo mismo que en `_licitacion_de_requisitos`. Con `limite` fijo, los vencidos de esas
        # licitaciones solo pueden dejar de serlo entre esta lectura y la transacción: no aparece ninguno nuevo.
        with self._fabrica() as sesion:
            licitaciones = sorted(sesion.execute(agotadas).scalars())
        with self._fabrica.begin() as sesion:
            # Las licitaciones se bloquean antes que los trabajos, como en `cerrar`, y en orden.
            estados = {x: bloquear_licitacion(sesion, x) for x in licitaciones}
            filas = sesion.execute(consulta).scalars().all()
            for fila in filas:
                fila.token_reclamo = None
                fila.latido = None
                fila.actualizado_en = ahora
                en_borrador = escribe_en_borrador(Etapa(fila.etapa), fila.revision_unidad)
                publicada = en_borrador and estados.get(fila.ambito_id) is EstadoLicitacion.publicada
                if fila.intentos >= intentos_max and publicada:
                    fila.estado = EstadoTrabajo.hecho.value
                elif fila.intentos >= intentos_max:
                    fila.estado = EstadoTrabajo.fallido.value
                    fila.causa_fallo = "infraestructura:LatidoVencido"
                    self._al_fallar(sesion, fila, fila.causa_fallo)
                    if fila.etapa == Etapa.clasificacion.value and tras_agotar is not None:
                        for nuevo in tras_agotar(a_trabajo(fila)):
                            if con_rol_del_usuario(sesion, nuevo.unidad_id, owner_id=nuevo.owner_id):
                                insertar_trabajo(sesion, nuevo, self._ahora())
                    if en_borrador and estados.get(fila.ambito_id) is not None:
                        subir_version_cambios(sesion, fila.ambito_id)
                else:
                    fila.estado = EstadoTrabajo.pendiente.value
            return len(filas)
