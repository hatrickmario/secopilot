"""Cuentas y sesiones con cookie en el servidor (ADR-008 §3.8)."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.contrato.sesion import Cuenta
from secopilot.dominio.cuentas import (
    HASH_FICTICIO,
    Perfil,
    comprobar_cuenta,
    hashear_clave,
    sesion_vigente,
    verificar_clave,
)
from secopilot.persistencia.cuentas import AlmacenCuentas, CuentaFila, SesionFila

Reloj = Callable[[], datetime]


class CuentaExistente(Exception):
    """Ya hay una cuenta con ese usuario o esa empresa."""


@dataclass(frozen=True)
class SesionActual:
    """Sesión vigente: la cuenta y la clave de la sesión (hash del token)."""

    cuenta: Cuenta
    token_hash: str


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _a_cuenta(fila: CuentaFila) -> Cuenta:
    return Cuenta(usuario=fila.usuario, perfil=Perfil(fila.perfil), empresa_id=fila.empresa_id)


class ServicioSesiones:
    """Crea cuentas, inicia y cierra sesiones y resuelve la cookie de cada petición."""

    def __init__(self, fabrica: sessionmaker[Session], reloj: Reloj, inactividad_h: int, maxima_h: int) -> None:
        self._fabrica = fabrica
        self._reloj = reloj
        self._inactividad = timedelta(hours=inactividad_h)
        self._maxima = timedelta(hours=maxima_h)

    @property
    def maxima_s(self) -> int:
        """Duración máxima de una sesión, en segundos (vigencia de la cookie)."""
        return int(self._maxima.total_seconds())

    def _ahora(self) -> datetime:
        """Hora UTC sin zona: así se guarda y se compara, igual en MariaDB y en SQLite."""
        ahora = self._reloj()
        return ahora.astimezone(UTC).replace(tzinfo=None) if ahora.tzinfo else ahora

    def crear_cuenta(
        self, usuario: str, clave: str, perfil: Perfil, empresa_id: UUID | None = None, *, actualizar: bool = False
    ) -> Cuenta:
        """Crea la cuenta; con `actualizar`, si existe le cambia la clave, el perfil y la empresa."""
        comprobar_cuenta(perfil, empresa_id)
        try:
            with self._fabrica.begin() as sesion:
                almacen = AlmacenCuentas(sesion)
                fila = almacen.cuenta_por_usuario(usuario)
                if fila is not None and not actualizar:
                    raise CuentaExistente(usuario)
                if fila is None:
                    fila = CuentaFila(id=uuid4(), usuario=usuario)
                fila.clave_hash = hashear_clave(clave)
                fila.perfil = perfil.value
                fila.empresa_id = empresa_id
                fila.activa = True
                almacen.guardar_cuenta(fila)
                return _a_cuenta(fila)
        except IntegrityError as error:
            raise CuentaExistente(usuario) from error

    def iniciar(self, usuario: str, clave: str) -> tuple[str, Cuenta] | None:
        """Devuelve el token nuevo y la cuenta, o `None`. Con un usuario inexistente también se calcula scrypt."""
        with self._fabrica.begin() as sesion:
            almacen = AlmacenCuentas(sesion)
            fila = almacen.cuenta_por_usuario(usuario)
            valida = verificar_clave(clave, fila.clave_hash if fila else HASH_FICTICIO)
            if fila is None or not valida or not fila.activa:
                return None
            token = secrets.token_urlsafe(32)
            ahora = self._ahora()
            almacen.guardar_sesion(
                SesionFila(
                    token_hash=_hash_token(token),
                    cuenta_id=fila.id,
                    creada_en=ahora,
                    ultimo_uso_en=ahora,
                    expira_en=ahora + self._maxima,
                )
            )
            return token, _a_cuenta(fila)

    def resolver(self, token: str | None) -> SesionActual | None:
        """La sesión vigente de ese token, con el último uso actualizado; `None` si no existe o no vigente."""
        if not token:
            return None
        with self._fabrica.begin() as sesion:
            almacen = AlmacenCuentas(sesion)
            fila = almacen.sesion_por_token(_hash_token(token))
            if fila is None:
                return None
            ahora = self._ahora()
            vigente = sesion_vigente(
                ahora=ahora,
                ultimo_uso_en=fila.ultimo_uso_en,
                expira_en=fila.expira_en,
                cerrada_en=fila.cerrada_en,
                inactividad=self._inactividad,
            )
            cuenta = almacen.cuenta_por_id(fila.cuenta_id)
            if not vigente or cuenta is None or not cuenta.activa:
                return None
            fila.ultimo_uso_en = ahora
            return SesionActual(_a_cuenta(cuenta), fila.token_hash)

    def cerrar(self, token_hash: str) -> None:
        """Marca `cerrada_en`."""
        with self._fabrica.begin() as sesion:
            fila = AlmacenCuentas(sesion).sesion_por_token(token_hash)
            if fila is not None and fila.cerrada_en is None:
                fila.cerrada_en = self._ahora()
