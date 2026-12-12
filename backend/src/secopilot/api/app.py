"""Fábrica de la aplicación FastAPI (ADR-008 §3.5)."""

from fastapi import FastAPI

PREFIJO = "/api/v1"


def crear_app() -> FastAPI:
    """Crea la aplicación con todas las rutas bajo `/api/v1`."""
    # Sin páginas de documentación: `/api/v1/docs` según `SECOPILOT_ENTORNO` es de otra historia.
    return FastAPI(title="SECOPilot", openapi_url=f"{PREFIJO}/openapi.json", docs_url=None, redoc_url=None)
