"""Salud pública del API (ADR-008 §3.5). No consulta servicios: solo dice que el proceso responde."""

from fastapi import APIRouter

from secopilot.contrato.salud import Salud

router = APIRouter()


@router.get("/salud", summary="Salud del API", openapi_extra={"x-perfil": "publico"})
def salud() -> Salud:
    """Responde sin sesión mientras el proceso atienda peticiones."""
    return Salud(estado="ok")
