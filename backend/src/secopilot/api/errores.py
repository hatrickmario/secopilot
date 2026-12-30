"""Errores de la API en RFC 9457 (`application/problem+json`), con `type` = `https://secopilot.local/problemas/<codigo>`."""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from secopilot.contrato.problema import Problema
from secopilot.dominio.documentos import Causa
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.trabajos import EstadoDocumento

BASE_TIPO = "https://secopilot.local/problemas/"
MEDIA_TYPE = "application/problem+json"
REFERENCIA_PROBLEMA = {"$ref": "#/components/schemas/Problema"}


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


def proceso_no_encontrado() -> ProblemaError:
    return ProblemaError(
        404, "proceso-no-encontrado", "Proceso no encontrado", "SECOP II no tiene ningún proceso con ese código."
    )


def fuente_no_disponible() -> ProblemaError:
    return ProblemaError(
        502, "fuente-no-disponible", "Fuente no disponible", "SECOP II no respondió. Inténtalo de nuevo más tarde."
    )


def ficha_no_coincide() -> ProblemaError:
    return ProblemaError(
        422, "ficha-no-coincide", "La ficha no coincide", "SECOP II no devuelve esa ficha para ese código."
    )


def licitacion_no_encontrada() -> ProblemaError:
    return ProblemaError(404, "licitacion-no-encontrada", "Licitación no encontrada", "No existe esa licitación.")


def ejecucion_no_encontrada() -> ProblemaError:
    return ProblemaError(404, "ejecucion-no-encontrada", "Ejecución no encontrada", "No existe esa ejecución.")


def documento_no_encontrado() -> ProblemaError:
    return ProblemaError(404, "documento-no-encontrado", "Documento no encontrado", "No existe ese documento.")


def documento_retirado() -> ProblemaError:
    return ProblemaError(409, "documento-retirado", "Documento retirado", "El documento está retirado.")


def documento_en_proceso() -> ProblemaError:
    return ProblemaError(
        409, "documento-en-proceso", "Documento en proceso", "El documento todavía se está procesando."
    )


def documento_no_reextraible() -> ProblemaError:
    return ProblemaError(
        409,
        "documento-no-reextraible",
        "Documento no reextraíble",
        "Un ZIP no tiene requisitos: reextrae los documentos que salieron de él.",
    )


def documento_duplicado() -> ProblemaError:
    return ProblemaError(
        409, "documento-duplicado", "Documento duplicado", "La licitación ya tiene un documento con ese contenido."
    )


def archivo_rechazado(causa: Causa) -> ProblemaError:
    error = ProblemaError(422, "archivo-rechazado", "Archivo rechazado", "El archivo no se admite.")
    error.problema.causa = causa
    return error


def trabajo_no_encontrado() -> ProblemaError:
    return ProblemaError(404, "trabajo-no-encontrado", "Trabajo no encontrado", "No existe ese trabajo.")


def trabajo_no_fallido() -> ProblemaError:
    return ProblemaError(409, "trabajo-no-fallido", "Trabajo no fallido", "Solo se reintenta un trabajo `fallido`.")


def requisito_no_encontrado() -> ProblemaError:
    return ProblemaError(404, "requisito-no-encontrado", "Requisito no encontrado", "No existe ese requisito.")


def postulacion_no_encontrada() -> ProblemaError:
    return ProblemaError(404, "postulacion-no-encontrada", "Postulación no encontrada", "No existe esa postulación.")


def postulacion_enviada() -> ProblemaError:
    return ProblemaError(
        409, "postulacion-enviada", "Postulación enviada", "La postulación ya se confirmó y es de solo lectura."
    )


def evidencias_en_proceso() -> ProblemaError:
    return ProblemaError(
        409, "evidencias-en-proceso", "Evidencias en proceso", "Hay evidencias asociadas que no están procesadas."
    )


def evidencia_ilegible(documento_ids: list[UUID]) -> ProblemaError:
    error = ProblemaError(
        409,
        "evidencia-ilegible",
        "Evidencia ilegible",
        "Hay evidencias que no se pudieron procesar. Quítalas para confirmar.",
    )
    error.problema.documento_ids = documento_ids
    return error


def documento_no_vinculable(estado: EstadoDocumento) -> ProblemaError:
    error = ProblemaError(
        409, "documento-no-vinculable", "Documento no vinculable", "El documento no está procesado e indexado."
    )
    error.problema.estado = estado
    return error


def transicion_no_valida() -> ProblemaError:
    return ProblemaError(
        409, "transicion-no-valida", "Transición no válida", "El requisito ya no está pendiente de revisión."
    )


def licitacion_publicada() -> ProblemaError:
    return ProblemaError(
        409, "licitacion-publicada", "Licitación publicada", "La licitación ya está publicada y es de solo lectura."
    )


def publicacion_no_permitida(condiciones: list[CondicionPublicacion]) -> ProblemaError:
    error = ProblemaError(
        409, "publicacion-no-permitida", "Publicación no permitida", "La licitación no cumple las condiciones."
    )
    error.problema.condiciones_incumplidas = condiciones
    return error


def peticion_demasiado_grande() -> ProblemaError:
    return ProblemaError(
        413,
        "peticion-demasiado-grande",
        "Petición demasiado grande",
        "La subida pasa del límite por petición. No se guardó ningún archivo.",
    )


def archivos_ausentes(campo: str = "archivos") -> ProblemaError:
    return ProblemaError(
        422, "validacion", "Petición inválida", f"Campos inválidos: la petición debe traer al menos un `{campo}`."
    )


def _respuesta(problema: Problema, headers: Mapping[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        problema.model_dump(mode="json", exclude_none=True),
        status_code=problema.status,
        headers=headers,
        media_type=MEDIA_TYPE,
    )


def _a_problema(documento: dict[str, Any]) -> None:
    """Pasa a `application/problem+json` con `Problema` las respuestas de error que FastAPI declara como JSON.

    - Las respuestas que declaran `model=Problema` salen con la clave `application/json`: se renombra.
    - La 422 que FastAPI añade sola (`HTTPValidationError`) se sustituye por la de `validacion`, que es la que de
      verdad devuelve `registrar_errores`; `HTTPValidationError` y `ValidationError` salen de los esquemas.
    Es idempotente.
    """
    esquemas = documento.setdefault("components", {}).setdefault("schemas", {})
    esquemas.setdefault("Problema", Problema.model_json_schema(ref_template="#/components/schemas/{model}"))
    for operaciones in documento.get("paths", {}).values():
        for operacion in operaciones.values():
            respuestas = operacion.get("responses", {})
            if "422" in respuestas:
                respuestas["422"] = {
                    "description": "Petición inválida",
                    "content": {MEDIA_TYPE: {"schema": REFERENCIA_PROBLEMA}},
                }
            for respuesta in respuestas.values():
                contenido = respuesta.get("content", {})
                if contenido.get("application/json", {}).get("schema") == REFERENCIA_PROBLEMA:
                    contenido[MEDIA_TYPE] = contenido.pop("application/json")
    for nombre in ("HTTPValidationError", "ValidationError"):
        esquemas.pop(nombre, None)


def registrar_errores(app: FastAPI) -> None:
    """Todos los errores de la aplicación salen como problemas, y el OpenAPI los declara como tales."""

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
        return _respuesta(problema, error.headers)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        campos = ", ".join(".".join(str(parte) for parte in e["loc"]) for e in error.errors())
        problema = Problema(
            type=f"{BASE_TIPO}validacion", title="Petición inválida", status=422, detail=f"Campos inválidos: {campos}."
        )
        return _respuesta(problema)

    @app.exception_handler(Exception)
    async def _inesperado(_: Request, __: Exception) -> JSONResponse:
        # Sin detalles: la causa no sale al cliente. Starlette vuelve a lanzar la excepción tras responder, y es
        # el servidor el que la registra con su traza.
        problema = Problema(
            type=f"{BASE_TIPO}error-interno",
            title="Error interno",
            status=500,
            detail="Ocurrió un error inesperado. Inténtalo de nuevo.",
        )
        return _respuesta(problema)

    openapi_original = app.openapi

    def openapi() -> dict[str, Any]:
        documento = openapi_original()  # FastAPI lo guarda en `app.openapi_schema`; `_a_problema` lo retoca en el sitio
        _a_problema(documento)
        return documento

    app.openapi = openapi  # type: ignore[method-assign]
