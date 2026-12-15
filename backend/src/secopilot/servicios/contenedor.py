"""Contenedor de dependencias de la aplicación (diseño común de `backlog/sprints/S1-plan.md` §4).

Cada historia añade sus piezas. `en_memoria()` da implementaciones deterministas para G1 y `desde_config()` las reales.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from secopilot.config import Config
from secopilot.contrato.sesion import Cuenta
from secopilot.dominio.cuentas import Perfil
from secopilot.ia.umbrales import Umbrales, cargar_umbrales
from secopilot.persistencia.cuentas import Base
from secopilot.persistencia.trabajos import AlmacenTrabajos
from secopilot.servicios.etapas import RegistroEtapas
from secopilot.servicios.sesiones import Reloj, ServicioSesiones


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


class Contenedor:
    """Reúne los servicios que usa la API."""

    def __init__(
        self, motor: Engine, umbrales: Umbrales, reloj: Reloj = _ahora_utc, etapas: set[str] | None = None
    ) -> None:
        self.motor = motor
        self.umbrales = umbrales
        self.reloj = reloj
        self.sesiones = ServicioSesiones(
            sessionmaker(motor, expire_on_commit=False),
            reloj,
            umbrales.sesion_inactividad_h,
            umbrales.sesion_maxima_h,
        )
        self.trabajos = AlmacenTrabajos(sessionmaker(motor, expire_on_commit=False), reloj)
        self.etapas = RegistroEtapas(etapas)

    @classmethod
    def en_memoria(
        cls, *, reloj: Reloj | None = None, umbrales: Umbrales | None = None, etapas: set[str] | None = None
    ) -> "Contenedor":
        """SQLite en memoria con el esquema creado; sin red ni servicios. `etapas` limita las etapas activas."""
        motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
        Base.metadata.create_all(motor)
        return cls(motor, umbrales or cargar_umbrales(), reloj or _ahora_utc, etapas)

    @classmethod
    def desde_config(cls, config: Config | None = None) -> "Contenedor":
        """MariaDB según `SECOPILOT_BASE_DATOS_URL`. No conecta hasta la primera consulta."""
        config = config or Config()
        return cls(create_engine(config.base_datos_url, pool_pre_ping=True), cargar_umbrales())

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: str | Perfil, empresa_id: UUID | str | None = None
    ) -> Cuenta:
        """Crea una cuenta (para las pruebas y `crear_cuenta`); acepta el perfil y el UUID como texto."""
        identificador = UUID(str(empresa_id)) if empresa_id is not None else None
        return self.sesiones.crear_cuenta(usuario, clave, Perfil(perfil), identificador)
