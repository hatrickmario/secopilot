"""Contrato de la sesión (ADR-008 §3.8)."""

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
