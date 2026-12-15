"""Cuentas, perfiles y vigencia de la sesión (ADR-008 §3.4 y §3.8). Reglas puras, sin E/S."""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from functools import cache
from typing import NewType
from uuid import UUID

OwnerId = NewType("OwnerId", UUID)

# Propietario de lo que crea la administración (licitaciones, sus documentos y requisitos).
OWNER_ADMINISTRACION = OwnerId(UUID("00000000-0000-4000-8000-000000000000"))

_N, _R, _P = 16384, 8, 1
_LONGITUD_SAL = 16


class Perfil(StrEnum):
    """Perfil de una cuenta: quien administra las licitaciones o una empresa que se postula."""

    ADMINISTRACION = "administracion"
    EMPRESA = "empresa"


class CuentaExistente(Exception):
    """Ya hay una cuenta con ese usuario o esa empresa."""


@dataclass(frozen=True)
class RegistroCuenta:
    """Una cuenta tal como la guarda el almacén. `clave_hash` es el resultado de `hashear_clave`."""

    id: UUID
    usuario: str
    clave_hash: str
    perfil: Perfil
    empresa_id: UUID | None
    activa: bool


@dataclass(frozen=True)
class RegistroSesion:
    """Una sesión tal como la guarda el almacén. Las horas son UTC sin zona; `token_hash` es el SHA-256 del token."""

    token_hash: str
    cuenta_id: UUID
    creada_en: datetime
    ultimo_uso_en: datetime
    expira_en: datetime
    cerrada_en: datetime | None


def comprobar_cuenta(perfil: Perfil, empresa_id: UUID | None) -> None:
    """Una cuenta de empresa lleva `empresa_id` y una de administración no."""
    if perfil is Perfil.EMPRESA and empresa_id is None:
        raise ValueError("una cuenta de empresa necesita `empresa_id`")
    if perfil is Perfil.ADMINISTRACION and empresa_id is not None:
        raise ValueError("una cuenta de administración no lleva `empresa_id`")


def _scrypt(clave: str, sal: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(clave.encode(), salt=sal, n=n, r=r, p=p, dklen=32)


def hashear_clave(clave: str) -> str:
    """Devuelve `scrypt$16384$8$1$<sal_b64>$<hash_b64>` con una sal aleatoria de 16 bytes."""
    sal = secrets.token_bytes(_LONGITUD_SAL)
    resumen = _scrypt(clave, sal, _N, _R, _P)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(sal).decode()}${base64.b64encode(resumen).decode()}"


@cache
def hash_ficticio() -> str:
    """Hash de una clave aleatoria que nadie conoce, calculado la primera vez que se pide y no al importar.

    Se verifica contra él cuando el usuario no existe, para que el tiempo no delate si existe.
    """
    return hashear_clave(secrets.token_urlsafe(16))


def verificar_clave(clave: str, almacenado: str) -> bool:
    """Compara en tiempo constante. Un hash mal formado no verifica."""
    try:
        formato, n, r, p, sal, esperado = almacenado.split("$")
        if formato != "scrypt":
            return False
        calculado = _scrypt(clave, base64.b64decode(sal), int(n), int(r), int(p))
        return hmac.compare_digest(calculado, base64.b64decode(esperado))
    except ValueError:
        return False


def sesion_vigente(
    *,
    ahora: datetime,
    ultimo_uso_en: datetime,
    expira_en: datetime,
    cerrada_en: datetime | None,
    inactividad: timedelta,
) -> bool:
    """Vigente si no está cerrada, no pasó el máximo (`expira_en`) y no hubo `inactividad` desde el último uso."""
    return cerrada_en is None and ahora < expira_en and ahora - ultimo_uso_en < inactividad
