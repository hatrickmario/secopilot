"""Cuentas y sesiones con cookie en el servidor (ADR-008 §3.8)."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from secopilot.contrato.sesion import Cuenta
from secopilot.dominio.cuentas import (
    CuentaExistente,
    Perfil,
    RegistroCuenta,
    RegistroSesion,
    comprobar_cuenta,
    hash_ficticio,
    hashear_clave,
    sesion_vigente,
    verificar_clave,
)
from secopilot.servicios.puertos import AlmacenCuentas

Reloj = Callable[[], datetime]

__all__ = ["CuentaExistente", "Reloj", "ServicioSesiones", "SesionActual"]


@dataclass(frozen=True)
class SesionActual:
    """Sesión vigente: la cuenta, su identificador y la clave de la sesión (hash del token)."""

    cuenta: Cuenta
    cuenta_id: UUID
    token_hash: str


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _a_cuenta(registro: RegistroCuenta) -> Cuenta:
    return Cuenta(usuario=registro.usuario, perfil=registro.perfil, empresa_id=registro.empresa_id)


class ServicioSesiones:
    """Crea cuentas, inicia y cierra sesiones y resuelve la cookie de cada petición."""

    def __init__(self, almacen: AlmacenCuentas, reloj: Reloj, inactividad_h: int, maxima_h: int) -> None:
        self._almacen = almacen
        self._reloj = reloj
        self._inactividad = timedelta(hours=inactividad_h)
        self._maxima = timedelta(hours=maxima_h)

    @property
    def maxima_s(self) -> int:
        """Duración máxima de una sesión, en segundos (vigencia de la cookie)."""
        return int(self._maxima.total_seconds())

    def _ahora(self) -> datetime:
        """Hora UTC sin zona: así se guarda y se compara, porque MariaDB `DATETIME` no guarda la zona."""
        ahora = self._reloj()
        return ahora.astimezone(UTC).replace(tzinfo=None) if ahora.tzinfo else ahora

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: Perfil, empresa_id: UUID | None = None, *, actualizar: bool = False
    ) -> Cuenta:
        """Crea la cuenta; con `actualizar`, si existe le cambia la clave, el perfil y la empresa."""
        comprobar_cuenta(perfil, empresa_id)
        existente = self._almacen.cuenta_por_usuario(usuario)
        if existente is not None and not actualizar:
            raise CuentaExistente(usuario)
        registro = RegistroCuenta(
            id=existente.id if existente else uuid4(),
            usuario=usuario,
            clave_hash=hashear_clave(clave),
            perfil=perfil,
            empresa_id=empresa_id,
            activa=True,
        )
        self._almacen.guardar_cuenta(registro)
        return _a_cuenta(registro)

    def iniciar(self, usuario: str, clave: str) -> tuple[str, Cuenta] | None:
        """Devuelve el token nuevo y la cuenta, o `None`. Con un usuario inexistente también se calcula scrypt."""
        cuenta = self._almacen.cuenta_por_usuario(usuario)
        valida = verificar_clave(clave, cuenta.clave_hash if cuenta else hash_ficticio())
        if cuenta is None or not valida or not cuenta.activa:
            return None
        token = secrets.token_urlsafe(32)
        ahora = self._ahora()
        self._almacen.guardar_sesion(
            RegistroSesion(
                token_hash=_hash_token(token),
                cuenta_id=cuenta.id,
                creada_en=ahora,
                ultimo_uso_en=ahora,
                expira_en=ahora + self._maxima,
                cerrada_en=None,
            )
        )
        return token, _a_cuenta(cuenta)

    def resolver(self, token: str | None) -> SesionActual | None:
        """La sesión vigente de ese token, con el último uso actualizado; `None` si no existe o no vigente."""
        if not token:
            return None
        sesion = self._almacen.sesion_por_token(_hash_token(token))
        if sesion is None:
            return None
        ahora = self._ahora()
        vigente = sesion_vigente(
            ahora=ahora,
            ultimo_uso_en=sesion.ultimo_uso_en,
            expira_en=sesion.expira_en,
            cerrada_en=sesion.cerrada_en,
            inactividad=self._inactividad,
        )
        cuenta = self._almacen.cuenta_por_id(sesion.cuenta_id)
        if not vigente or cuenta is None or not cuenta.activa:
            return None
        self._almacen.guardar_sesion(replace(sesion, ultimo_uso_en=ahora))
        return SesionActual(_a_cuenta(cuenta), cuenta.id, sesion.token_hash)

    def cerrar(self, token_hash: str) -> None:
        """Marca `cerrada_en`."""
        sesion = self._almacen.sesion_por_token(token_hash)
        if sesion is not None and sesion.cerrada_en is None:
            self._almacen.guardar_sesion(replace(sesion, cerrada_en=self._ahora()))
