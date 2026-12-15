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
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.etapas import RegistroEtapas
from secopilot.servicios.memoria import AlmacenCuentasMemoria, AlmacenTrabajosMemoria
from secopilot.servicios.puertos import AlmacenCuentas, AlmacenTrabajos
from secopilot.servicios.sesiones import Reloj, ServicioSesiones


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


class Contenedor:
    """Reúne los almacenes y los servicios que usa la API. Cada historia añade sus almacenes como argumentos."""

    def __init__(
        self,
        almacen_cuentas: AlmacenCuentas,
        almacen_trabajos: AlmacenTrabajos,
        umbrales: Umbrales,
        reloj: Reloj = _ahora_utc,
        etapas: set[str] | None = None,
    ) -> None:
        self.almacen_cuentas = almacen_cuentas
        self.umbrales = umbrales
        self.reloj = reloj
        self.sesiones = ServicioSesiones(
            almacen_cuentas, reloj, umbrales.sesion_inactividad_h, umbrales.sesion_maxima_h
        )
        self.trabajos = almacen_trabajos
        self.etapas = RegistroEtapas(etapas)

    @classmethod
    def en_memoria(
        cls, *, reloj: Reloj | None = None, umbrales: Umbrales | None = None, etapas: set[str] | None = None
    ) -> "Contenedor":
        """Almacenes en memoria (`servicios.memoria`); sin red, sin servicios y sin base de datos.

        `etapas` limita las etapas que el worker ejecuta y a las que encadena la cola; `reloj` es el de todos los
        almacenes y servicios.
        """
        reloj = reloj or _ahora_utc
        return cls(AlmacenCuentasMemoria(), AlmacenTrabajosMemoria(reloj), umbrales or cargar_umbrales(), reloj, etapas)

    @classmethod
    def desde_config(cls, config: Config | None = None) -> "Contenedor":
        """Almacenes de `persistencia` sobre MariaDB (`SECOPILOT_BASE_DATOS_URL`). No conecta hasta la primera consulta."""
        config = config or Config()
        fabrica = crear_fabrica(crear_motor(config.base_datos_url))
        return cls(AlmacenCuentasSql(fabrica), AlmacenTrabajosSql(fabrica, _ahora_utc), cargar_umbrales())

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: str | Perfil, empresa_id: UUID | str | None = None
    ) -> Cuenta:
        """Crea una cuenta (para las pruebas y `crear_cuenta`); acepta el perfil y el UUID como texto."""
        identificador = UUID(str(empresa_id)) if empresa_id is not None else None
        return self.sesiones.crear_cuenta(usuario, clave, Perfil(perfil), identificador)
