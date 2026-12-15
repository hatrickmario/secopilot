"""Contenedor de dependencias de la aplicación (diseño común de `backlog/sprints/S1-plan.md` §4).

Cada historia añade sus piezas. `en_memoria()` da implementaciones deterministas para G1 y `desde_config()` las reales.
"""

from datetime import UTC, datetime
from uuid import UUID

from secopilot.config import Config
from secopilot.contrato.sesion import Cuenta
from secopilot.dominio.cuentas import Perfil
from secopilot.ia.umbrales import Umbrales, cargar_umbrales
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.servicios.memoria import AlmacenCuentasMemoria
from secopilot.servicios.puertos import AlmacenCuentas
from secopilot.servicios.sesiones import Reloj, ServicioSesiones


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


class Contenedor:
    """Reúne los almacenes y los servicios que usa la API. Cada historia añade sus almacenes como argumentos."""

    def __init__(self, almacen_cuentas: AlmacenCuentas, umbrales: Umbrales, reloj: Reloj = _ahora_utc) -> None:
        self.almacen_cuentas = almacen_cuentas
        self.umbrales = umbrales
        self.reloj = reloj
        self.sesiones = ServicioSesiones(
            almacen_cuentas, reloj, umbrales.sesion_inactividad_h, umbrales.sesion_maxima_h
        )

    @classmethod
    def en_memoria(cls, *, reloj: Reloj | None = None, umbrales: Umbrales | None = None) -> "Contenedor":
        """Almacenes en memoria (`servicios.memoria`); sin red, sin servicios y sin base de datos."""
        return cls(AlmacenCuentasMemoria(), umbrales or cargar_umbrales(), reloj or _ahora_utc)

    @classmethod
    def desde_config(cls, config: Config | None = None) -> "Contenedor":
        """Almacenes de `persistencia` sobre MariaDB (`SECOPILOT_BASE_DATOS_URL`). No conecta hasta la primera consulta."""
        config = config or Config()
        fabrica = crear_fabrica(crear_motor(config.base_datos_url))
        return cls(AlmacenCuentasSql(fabrica), cargar_umbrales())

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: str | Perfil, empresa_id: UUID | str | None = None
    ) -> Cuenta:
        """Crea una cuenta (para las pruebas y `crear_cuenta`); acepta el perfil y el UUID como texto."""
        identificador = UUID(str(empresa_id)) if empresa_id is not None else None
        return self.sesiones.crear_cuenta(usuario, clave, Perfil(perfil), identificador)
