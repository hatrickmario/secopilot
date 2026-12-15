"""Contrato de la sesión y de los errores (ADR-008 §3.8, RFC 9457)."""

from uuid import UUID

from pydantic import BaseModel

from secopilot.dominio.cuentas import Perfil


class CredencialesSesion(BaseModel):
    """Cuerpo de `POST /api/v1/sesion`."""

    usuario: str
    clave: str


class Cuenta(BaseModel):
    """Cuenta con la que se inició sesión; `empresa_id` solo existe en las cuentas de empresa."""

    usuario: str
    perfil: Perfil
    empresa_id: UUID | None


class Problema(BaseModel):
    """Error de la API según RFC 9457 (`application/problem+json`)."""

    type: str
    title: str
    status: int
    detail: str
