"""Salud pública del API (ADR-008 §3.5). No consulta servicios: solo dice que el proceso responde."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class Salud(BaseModel):
    """Estado del proceso del API."""

    estado: Literal["ok"]


@router.get("/salud", summary="Salud del API", openapi_extra={"x-perfil": "publico"})
def salud() -> Salud:
    """Responde sin sesión mientras el proceso atienda peticiones."""
    return Salud(estado="ok")
