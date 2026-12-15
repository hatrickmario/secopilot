"""Implementaciones en memoria de los puertos, deterministas y sin E/S, para las pruebas de G1 (ADR-008 §3.14).

Reproducen las restricciones que da la base real (unicidad), para que lo que pasa en G1 pase también en G2.
"""

from uuid import UUID

from secopilot.dominio.cuentas import CuentaExistente, RegistroCuenta, RegistroSesion


class AlmacenCuentasMemoria:
    """`AlmacenCuentas` sobre diccionarios. Los registros son inmutables, así que no hace falta copiarlos."""

    def __init__(self) -> None:
        self._cuentas: dict[UUID, RegistroCuenta] = {}
        self._sesiones: dict[str, RegistroSesion] = {}

    def cuenta_por_usuario(self, usuario: str) -> RegistroCuenta | None:
        return next((c for c in self._cuentas.values() if c.usuario == usuario), None)

    def cuenta_por_id(self, cuenta_id: UUID) -> RegistroCuenta | None:
        return self._cuentas.get(cuenta_id)

    def guardar_cuenta(self, cuenta: RegistroCuenta) -> None:
        for otra in self._cuentas.values():
            if otra.id != cuenta.id and (
                otra.usuario == cuenta.usuario
                or (cuenta.empresa_id is not None and otra.empresa_id == cuenta.empresa_id)
            ):
                raise CuentaExistente(cuenta.usuario)
        self._cuentas[cuenta.id] = cuenta

    def sesion_por_token(self, token_hash: str) -> RegistroSesion | None:
        return self._sesiones.get(token_hash)

    def guardar_sesion(self, sesion: RegistroSesion) -> None:
        self._sesiones[sesion.token_hash] = sesion
