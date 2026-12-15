"""Puertos de los servicios: lo que un caso de uso necesita de la persistencia (ADR-008 §3.14 y §3.15).

Cada puerto es un `Protocol`. G1 prueba los servicios con la implementación en memoria (`servicios.memoria`); la real
vive en `persistencia`. Los puertos solo hablan con tipos de `dominio`, nunca con filas de SQLAlchemy.
"""

from typing import Protocol
from uuid import UUID

from secopilot.dominio.cuentas import RegistroCuenta, RegistroSesion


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
