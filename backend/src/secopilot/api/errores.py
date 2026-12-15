"""Errores de la API en RFC 9457 (`application/problem+json`), con `type` = `https://secopilot.local/problemas/<codigo>`."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from secopilot.contrato.sesion import Problema

BASE_TIPO = "https://secopilot.local/problemas/"
MEDIA_TYPE = "application/problem+json"


class ProblemaError(Exception):
    """Un error con código propio: lo convierte en problema el manejador de `registrar_errores`."""

    def __init__(self, status: int, codigo: str, titulo: str, detalle: str) -> None:
        super().__init__(detalle)
        self.problema = Problema(type=f"{BASE_TIPO}{codigo}", title=titulo, status=status, detail=detalle)


def no_autenticado() -> ProblemaError:
    return ProblemaError(401, "no-autenticado", "No autenticado", "Inicia sesión para usar esta operación.")


def credenciales_invalidas() -> ProblemaError:
    return ProblemaError(401, "credenciales-invalidas", "Credenciales inválidas", "Usuario o clave incorrectos.")


def perfil_no_autorizado() -> ProblemaError:
    return ProblemaError(403, "perfil-no-autorizado", "Perfil no autorizado", "Tu perfil no puede usar esta operación.")


def csrf() -> ProblemaError:
    return ProblemaError(403, "csrf", "Cabecera obligatoria", "Falta la cabecera `X-Requested-With: secopilot-web`.")


def ambito_no_encontrado() -> ProblemaError:
    return ProblemaError(404, "ambito-no-encontrado", "Ámbito no encontrado", "No hay trabajos para ese ámbito.")


def _respuesta(problema: Problema) -> JSONResponse:
    return JSONResponse(problema.model_dump(), status_code=problema.status, media_type=MEDIA_TYPE)


def registrar_errores(app: FastAPI) -> None:
    """Todos los errores de la aplicación salen como problemas."""

    @app.exception_handler(ProblemaError)
    async def _problema(_: Request, error: ProblemaError) -> JSONResponse:
        return _respuesta(error.problema)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        codigo = {404: "no-encontrado", 405: "metodo-no-permitido"}.get(error.status_code, "error-http")
        problema = Problema(
            type=f"{BASE_TIPO}{codigo}",
            title=codigo.replace("-", " ").capitalize(),
            status=error.status_code,
            detail=str(error.detail),
        )
        return _respuesta(problema)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        campos = ", ".join(".".join(str(parte) for parte in e["loc"]) for e in error.errors())
        problema = Problema(
            type=f"{BASE_TIPO}validacion", title="Petición inválida", status=422, detail=f"Campos inválidos: {campos}."
        )
        return _respuesta(problema)
