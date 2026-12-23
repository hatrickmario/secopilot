"""Tabla `licitaciones`, su repositorio sobre MariaDB y la única puerta de lectura de las publicadas (ADR-008 §3.4)."""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import Index, Integer, Numeric, SmallInteger, String, Text, Uuid, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import (
    ZONA_BOGOTA,
    CorreccionUsuario,
    EstadoLicitacion,
    FichaSecop,
    Licitacion,
    LicitacionExistente,
    LicitacionPublicada,
    en_utc,
    normalizar_decimal,
)
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import HORA, Base

# Lo que lleva `@lectura_publicada`: una prueba de arquitectura comprueba que son métodos de `CatalogoPublicado` y
# que ninguno recibe `owner_id`.
LECTURA_PUBLICADA: set[str] = set()


def lectura_publicada[F: Callable[..., Any]](funcion: F) -> F:
    """Marca un método que lee licitaciones publicadas sin ser de quien las pide."""
    LECTURA_PUBLICADA.add(f"{funcion.__module__}.{funcion.__qualname__}")
    return funcion


class LicitacionFila(Base):
    """Fila de `licitaciones`. El `codigo` es único: una sola licitación por proceso."""

    __tablename__ = "licitaciones"
    __table_args__ = (Index("ix_licitaciones_propietario", "tipo_propietario", "owner_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    estado: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str | None] = mapped_column(Text)
    descripcion: Mapped[str | None] = mapped_column(Text)
    referencia: Mapped[str | None] = mapped_column(Text)
    entidad: Mapped[str | None] = mapped_column(Text)
    fase: Mapped[str | None] = mapped_column(Text)
    fecha_cierre: Mapped[datetime | None] = mapped_column(HORA)
    presupuesto_oficial: Mapped[Decimal | None] = mapped_column(Numeric(24, 2))
    url: Mapped[str] = mapped_column(String(1000))
    creada_en: Mapped[datetime] = mapped_column(HORA)
    publicada_en: Mapped[datetime | None] = mapped_column(HORA)
    version_extraccion: Mapped[int] = mapped_column(Integer, server_default="1")
    version_cambios: Mapped[int] = mapped_column(Integer, server_default="0")
    # Lo que corrigió administración (EBI-81): la hora en UTC y, aparte, el desfase con que llegó.
    fecha_cierre_usuario: Mapped[datetime | None] = mapped_column(HORA)
    fecha_cierre_usuario_desfase_min: Mapped[int | None] = mapped_column(SmallInteger)
    presupuesto_usuario: Mapped[Decimal | None] = mapped_column(Numeric(24, 2))


def _a_utc_sin_zona(momento: datetime | None) -> datetime | None:
    return en_utc(momento).replace(tzinfo=None) if momento is not None else None


def _de_utc_sin_zona(momento: datetime | None) -> datetime | None:
    return en_utc(momento) if momento is not None else None


def _columnas_de_correccion(cambios: CorreccionUsuario) -> dict[str, Any]:
    """Las columnas que escribe una corrección: solo las de los datos que trae."""
    columnas: dict[str, Any] = {}
    if "fecha_cierre" in cambios:
        fecha = cambios["fecha_cierre"]
        desfase = fecha.utcoffset() if fecha is not None else None
        columnas["fecha_cierre_usuario"] = _a_utc_sin_zona(fecha)
        columnas["fecha_cierre_usuario_desfase_min"] = None if desfase is None else desfase // timedelta(minutes=1)
    if "presupuesto_oficial" in cambios:
        columnas["presupuesto_usuario"] = cambios["presupuesto_oficial"]
    return columnas


def _fecha_del_usuario(fila: LicitacionFila) -> datetime | None:
    fecha = _de_utc_sin_zona(fila.fecha_cierre_usuario)
    if fecha is None:
        return None
    return fecha.astimezone(timezone(timedelta(minutes=fila.fecha_cierre_usuario_desfase_min or 0)))


def a_licitacion(fila: LicitacionFila) -> Licitacion:
    cierre = _de_utc_sin_zona(fila.fecha_cierre)
    ficha = FichaSecop(
        codigo=fila.codigo,
        nombre=fila.nombre,
        descripcion=fila.descripcion,
        referencia=fila.referencia,
        entidad=fila.entidad,
        fase=fila.fase,
        fecha_cierre=cierre.astimezone(ZONA_BOGOTA) if cierre is not None else None,
        presupuesto_oficial=normalizar_decimal(fila.presupuesto_oficial)
        if fila.presupuesto_oficial is not None
        else None,
        url=fila.url,
    )
    creada = _de_utc_sin_zona(fila.creada_en)
    assert creada is not None  # noqa: S101 - la columna no admite nulo
    return Licitacion(
        id=fila.id,
        codigo=fila.codigo,
        estado=EstadoLicitacion(fila.estado),
        ficha=ficha,
        creada_en=creada,
        publicada_en=_de_utc_sin_zona(fila.publicada_en),
        version_extraccion=fila.version_extraccion,
        version_cambios=fila.version_cambios,
        fecha_cierre_usuario=_fecha_del_usuario(fila),
        presupuesto_usuario=normalizar_decimal(fila.presupuesto_usuario)
        if fila.presupuesto_usuario is not None
        else None,
    )


def a_fila(licitacion: Licitacion, owner_id: OwnerId) -> LicitacionFila:
    ficha = licitacion.ficha
    tipo = TipoPropietario.administracion if owner_id == OWNER_ADMINISTRACION else TipoPropietario.empresa
    return LicitacionFila(
        id=licitacion.id,
        tipo_propietario=tipo.value,
        owner_id=owner_id,
        codigo=licitacion.codigo,
        estado=licitacion.estado.value,
        nombre=ficha.nombre,
        descripcion=ficha.descripcion,
        referencia=ficha.referencia,
        entidad=ficha.entidad,
        fase=ficha.fase,
        fecha_cierre=_a_utc_sin_zona(ficha.fecha_cierre),
        presupuesto_oficial=ficha.presupuesto_oficial,
        url=ficha.url,
        creada_en=_a_utc_sin_zona(licitacion.creada_en),
        publicada_en=_a_utc_sin_zona(licitacion.publicada_en),
        version_extraccion=licitacion.version_extraccion,
        version_cambios=licitacion.version_cambios,
        **_columnas_de_correccion(
            {
                "fecha_cierre": licitacion.fecha_cierre_usuario,
                "presupuesto_oficial": licitacion.presupuesto_usuario,
            }
        ),
    )


class LicitacionRepositorio:
    """`RepositorioLicitaciones` (`servicios.puertos`) sobre la tabla `licitaciones`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def crear(self, licitacion: Licitacion, *, owner_id: OwnerId) -> None:
        """Guarda la licitación; `LicitacionExistente` si el código ya tiene una."""
        try:
            with self._fabrica.begin() as sesion:
                sesion.add(a_fila(licitacion, owner_id))
        except IntegrityError:
            raise LicitacionExistente(licitacion.codigo) from None

    def obtener(
        self, licitacion_id: UUID, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario, y con ese estado si se pide; o `None`."""
        return self._una(LicitacionFila.id == licitacion_id, owner_id, estado)

    def obtener_por_codigo(
        self, codigo: str, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario con ese código, o `None`."""
        return self._una(LicitacionFila.codigo == codigo, owner_id, estado)

    def listar(self, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None) -> list[Licitacion]:
        """Las licitaciones de ese propietario por orden de creación; con `estado`, solo las de ese estado."""
        consulta = select(LicitacionFila).where(LicitacionFila.owner_id == owner_id)
        if estado is not None:
            consulta = consulta.where(LicitacionFila.estado == estado.value)
        with self._fabrica() as sesion:
            filas = sesion.execute(consulta.order_by(LicitacionFila.creada_en, LicitacionFila.id)).scalars()
            return [a_licitacion(fila) for fila in filas]

    def anotar_cambio(self, licitacion_id: UUID, *, owner_id: OwnerId) -> bool:
        """Sube `version_cambios`; `False` si no es un borrador de ese propietario."""
        with self._fabrica.begin() as sesion:
            resultado = sesion.execute(
                update(LicitacionFila)
                .where(
                    LicitacionFila.id == licitacion_id,
                    LicitacionFila.owner_id == owner_id,
                    LicitacionFila.estado == EstadoLicitacion.borrador.value,
                )
                .values(version_cambios=LicitacionFila.version_cambios + 1)
            )
            return int(resultado.rowcount) == 1  # type: ignore[attr-defined]

    def corregir_ficha(self, licitacion_id: UUID, cambios: CorreccionUsuario, *, owner_id: OwnerId) -> None:
        """Escribe solo los valores del usuario que trae `cambios`; `LicitacionPublicada` si no es un borrador.

        La licitación queda bloqueada hasta el commit, que incluye el cambio anotado en `version_cambios`.
        """
        with self._fabrica.begin() as sesion:
            if bloquear_licitacion(sesion, licitacion_id, owner_id=owner_id) is not EstadoLicitacion.borrador:
                raise LicitacionPublicada(licitacion_id)
            sesion.execute(
                update(LicitacionFila)
                .where(LicitacionFila.id == licitacion_id, LicitacionFila.owner_id == owner_id)
                .values(**_columnas_de_correccion(cambios))
            )
            subir_version_cambios(sesion, licitacion_id)

    def publicar(
        self, licitacion_id: UUID, *, owner_id: OwnerId, publicada_en: datetime, version_cambios: int
    ) -> ResultadoPublicar:
        """Pasa el borrador a `publicada` si nadie escribió en él desde que se leyó `version_cambios`."""
        propia = (LicitacionFila.id == licitacion_id, LicitacionFila.owner_id == owner_id)
        with self._fabrica.begin() as sesion:
            resultado = sesion.execute(
                update(LicitacionFila)
                .where(
                    *propia,
                    LicitacionFila.estado == EstadoLicitacion.borrador.value,
                    LicitacionFila.version_cambios == version_cambios,
                )
                .values(estado=EstadoLicitacion.publicada.value, publicada_en=_a_utc_sin_zona(publicada_en))
            )
            if int(resultado.rowcount) == 1:  # type: ignore[attr-defined]
                return ResultadoPublicar.publicada
            estado = sesion.execute(select(LicitacionFila.estado).where(*propia)).scalar_one_or_none()
            if estado == EstadoLicitacion.borrador.value:
                return ResultadoPublicar.cambios_concurrentes
            return ResultadoPublicar.no_es_borrador

    def _una(self, condicion: Any, owner_id: OwnerId, estado: EstadoLicitacion | None) -> Licitacion | None:
        consulta = select(LicitacionFila).where(condicion, LicitacionFila.owner_id == owner_id)
        if estado is not None:
            consulta = consulta.where(LicitacionFila.estado == estado.value)
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_licitacion(fila) if fila is not None else None


def bloquear_licitacion(
    sesion: Session, licitacion_id: UUID, *, owner_id: OwnerId | None = None
) -> EstadoLicitacion | None:
    """El estado de la licitación con su fila bloqueada hasta el commit (`SELECT ... FOR UPDATE`), o `None`.

    Con `owner_id`, solo si es de ese propietario; sin él, solo la cola, que opera sobre todos (`@acceso_global`).
    Quien además escriba en la cola o en documentos bloquea primero la licitación: ese orden evita interbloqueos.
    """
    consulta = select(LicitacionFila.estado).where(LicitacionFila.id == licitacion_id)
    if owner_id is not None:
        consulta = consulta.where(LicitacionFila.owner_id == owner_id)
    estado = sesion.execute(consulta.with_for_update()).scalar_one_or_none()
    return EstadoLicitacion(estado) if estado is not None else None


def subir_version_cambios(sesion: Session, licitacion_id: UUID) -> None:
    """Anota un cambio dentro de la transacción que ya bloqueó la licitación."""
    sesion.execute(
        update(LicitacionFila)
        .where(LicitacionFila.id == licitacion_id)
        .values(version_cambios=LicitacionFila.version_cambios + 1)
    )


class _LecturaLicitaciones(Protocol):
    """Lo que `CatalogoPublicado` necesita de un repositorio de licitaciones (lo cumplen el real y el de memoria)."""

    def obtener(
        self, licitacion_id: UUID, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None: ...

    def listar(self, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None) -> list[Licitacion]: ...


class CatalogoPublicado:
    """La única puerta por la que una empresa lee licitaciones, que no son suyas: solo las `publicada`.

    Llama al repositorio con `owner_id=OWNER_ADMINISTRACION` y añade siempre `estado = publicada`. Sus métodos no
    reciben `owner_id`: una licitación en borrador no existe para una empresa.
    """

    def __init__(self, repositorio: _LecturaLicitaciones) -> None:
        self._repositorio = repositorio

    @lectura_publicada
    def listar(self) -> list[Licitacion]:
        """Las licitaciones publicadas por orden de creación."""
        return self._repositorio.listar(owner_id=OWNER_ADMINISTRACION, estado=EstadoLicitacion.publicada)

    @lectura_publicada
    def obtener(self, licitacion_id: UUID) -> Licitacion | None:
        """La licitación publicada con ese identificador, o `None` (también si está en borrador)."""
        return self._repositorio.obtener(
            licitacion_id, owner_id=OWNER_ADMINISTRACION, estado=EstadoLicitacion.publicada
        )
