"""Puertos de los servicios: lo que un caso de uso necesita de la persistencia (ADR-008 §3.14 y §3.15).

Cada puerto es un `Protocol`. G1 prueba los servicios con la implementación en memoria (`servicios.memoria`); la real
vive en `persistencia`. Los puertos solo hablan con tipos de `dominio`, nunca con filas de SQLAlchemy.
"""

from collections.abc import Collection, Sequence
from typing import Protocol
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId, RegistroCuenta, RegistroSesion
from secopilot.dominio.licitaciones import EstadoLicitacion, Licitacion
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo


class AlmacenCuentas(Protocol):
    """Cuentas y sesiones de la plataforma (no llevan `owner_id`). Cada método es atómico."""

    def cuenta_por_usuario(self, usuario: str) -> RegistroCuenta | None:
        """La cuenta con ese usuario, distinguiendo mayúsculas, o `None`."""
        ...

    def cuenta_por_id(self, cuenta_id: UUID) -> RegistroCuenta | None:
        """La cuenta con ese identificador, o `None`."""
        ...

    def guardar_cuenta(self, cuenta: RegistroCuenta) -> None:
        """Crea la cuenta o, si ya existe una con su `id`, la sustituye.

        Lanza `CuentaExistente` si otra cuenta ya tiene ese `usuario` o ese `empresa_id`.
        """
        ...

    def sesion_por_token(self, token_hash: str) -> RegistroSesion | None:
        """La sesión cuyo token tiene ese SHA-256, o `None`."""
        ...

    def guardar_sesion(self, sesion: RegistroSesion) -> None:
        """Crea la sesión o, si ya existe una con su `token_hash`, la sustituye."""
        ...


class AlmacenTrabajos(Protocol):
    """Cola de trabajos (ADR-008 §3.4 y §3.7). Cada método es atómico y nunca deja una transacción abierta entre llamadas.

    La hora sale del reloj que se inyecta al construir la implementación. Las lecturas por ámbito reciben el
    propietario (`tipo_propietario` y `owner_id`, de palabra clave y obligatorios). Solo `reclamar` y
    `reencolar_vencidos` operan sobre todos los propietarios (`@acceso_global` en `trabajos.cola`); `obtener` y
    `listar_ambito_global` son lecturas sin propietario que solo usan las pruebas (ver su docstring).
    """

    def encolar(self, nuevo: NuevoTrabajo) -> UUID:
        """Encola el trabajo `pendiente`; si ya hay uno con la misma `huella_trabajo`, devuelve el existente.

        Es idempotente también cuando dos procesos encolan lo mismo a la vez: ambos reciben el mismo identificador.
        """
        ...

    def obtener(self, trabajo_id: UUID) -> Trabajo | None:
        """El trabajo con ese identificador (un UUID v4 opaco), o `None`. Sin propietario: solo para pruebas."""
        ...

    def listar_ambito(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[Trabajo]:
        """Los trabajos de un ámbito que son de ese propietario, por orden de creación."""
        ...

    def listar_ambito_global(self, ambito: Ambito, ambito_id: UUID) -> list[Trabajo]:
        """Los trabajos de un ámbito de cualquier propietario.

        Solo para pruebas y herramientas internas: ninguna ruta de la API ni función de producto lo llama (una prueba
        de arquitectura lo comprueba).
        """
        ...

    def reclamar(self, etapas: Collection[Etapa]) -> Trabajo | None:
        """Toma el trabajo `pendiente` más antiguo de esas etapas: pasa a `en_curso`, suma un intento y recibe un token.

        Dos llamadas concurrentes nunca reciben el mismo trabajo. `None` si no hay ninguno o `etapas` está vacío.
        """
        ...

    def latir(self, tokens: Collection[UUID]) -> int:
        """Renueva el latido de los trabajos `en_curso` con esos tokens; devuelve cuántos renovó."""
        ...

    def cerrar(
        self,
        trabajo_id: UUID,
        token_reclamo: UUID,
        estado: EstadoTrabajo,
        causa: str | None = None,
        siguientes: Sequence[NuevoTrabajo] = (),
    ) -> bool:
        """Cierra el trabajo y encola `siguientes` en la misma operación, solo si el token sigue siendo suyo.

        Libera el token y el latido. `False` (sin escribir nada) si el trabajo ya no está `en_curso` con ese token,
        por ejemplo porque se reencoló mientras se ejecutaba.
        """
        ...

    def reencolar_vencidos(self, vencimiento_s: int, intentos_max: int) -> int:
        """Los `en_curso` sin latido desde hace más de `vencimiento_s` vuelven a `pendiente`, sin token.

        Si ya agotaron `intentos_max` pasan a `fallido` con la causa `infraestructura:LatidoVencido`.
        Devuelve cuántos trató.
        """
        ...


class RepositorioLicitaciones(Protocol):
    """Licitaciones (tabla de producto, ADR-008 §3.4): toda operación recibe y filtra por `owner_id`."""

    def crear(self, licitacion: Licitacion, *, owner_id: OwnerId) -> None:
        """Guarda la licitación. Lanza `LicitacionExistente` si el código ya tiene una (de cualquier propietario)."""
        ...

    def obtener(
        self, licitacion_id: UUID, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario, y con ese estado si se pide; o `None`."""
        ...

    def obtener_por_codigo(
        self, codigo: str, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None
    ) -> Licitacion | None:
        """La licitación de ese propietario con ese código, o `None`."""
        ...

    def listar(self, *, owner_id: OwnerId, estado: EstadoLicitacion | None = None) -> list[Licitacion]:
        """Las licitaciones de ese propietario por orden de creación; con `estado`, solo las de ese estado."""
        ...
