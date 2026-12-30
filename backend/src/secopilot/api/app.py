"""Fábrica de la aplicación FastAPI (ADR-008 §3.5)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from secopilot.api import (
    avance,
    documentos,
    licitaciones,
    postulaciones,
    repositorio,
    requisitos,
    salud,
    secop,
    sesion,
    trabajos,
)
from secopilot.api.errores import registrar_errores
from secopilot.servicios.contenedor import Contenedor

PREFIJO = "/api/v1"


def crear_app(contenedor: Contenedor | None = None) -> FastAPI:
    """Crea la aplicación con todas las rutas bajo `/api/v1`. Sin `contenedor`, usa `Contenedor.desde_config()`."""
    contenedor = contenedor or Contenedor.desde_config()

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        yield
        contenedor.cerrar()  # al apagar: cierra las conexiones del cliente de SECOP II

    # Sin páginas de documentación: `/api/v1/docs` según `SECOPILOT_ENTORNO` es de otra historia.
    app = FastAPI(
        title="SECOPilot",
        openapi_url=f"{PREFIJO}/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    app.state.contenedor = contenedor
    registrar_errores(app)
    app.include_router(salud.router, prefix=PREFIJO)
    app.include_router(sesion.router, prefix=PREFIJO)
    app.include_router(avance.router, prefix=PREFIJO)
    app.include_router(secop.router, prefix=PREFIJO)
    app.include_router(licitaciones.router, prefix=PREFIJO)
    app.include_router(documentos.router, prefix=PREFIJO)
    app.include_router(requisitos.router, prefix=PREFIJO)
    app.include_router(trabajos.router, prefix=PREFIJO)
    app.include_router(repositorio.router, prefix=PREFIJO)
    app.include_router(postulaciones.router, prefix=PREFIJO)
    return app
