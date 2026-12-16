"""Documentos de una licitación: adjuntar, listar y recuperar el original (FR-02).

La subida no usa un parámetro `File(...)`: FastAPI leería todo el cuerpo antes de resolver las dependencias, y un
anónimo podría subir 500 MB antes del 401. La ruta comprueba sesión, CSRF y perfil primero y solo entonces lee el
multipart, con el límite por petición aplicado por `Content-Length` y mientras llega.
"""

from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import Message

from secopilot.api.dependencias import administracion_actual, contenedor_actual, declarar, respuesta_problema
from secopilot.api.errores import (
    archivos_ausentes,
    documento_no_encontrado,
    licitacion_no_encontrada,
    peticion_demasiado_grande,
)
from secopilot.contrato.documentos import Documento, ListaDocumentos, Rechazado, ResultadoSubida
from secopilot.dominio.cuentas import OwnerId
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    LicitacionInexistente,
    abrir_contenido,
    adjuntar,
    listar_documentos,
)

router = APIRouter()

MB = 1024 * 1024
CAMPO = "archivos"
CUERPO_MULTIPART: dict[str, Any] = {
    "required": True,
    "content": {
        "multipart/form-data": {
            "schema": {
                "type": "object",
                "properties": {CAMPO: {"type": "array", "items": {"type": "string", "format": "binary"}}},
                "required": [CAMPO],
            }
        }
    },
}
BINARIO = {"schema": {"type": "string", "format": "binary"}}


def _declarar(extra: dict[int | str, dict[str, Any]], **openapi_extra: Any) -> dict[str, Any]:
    argumentos = declarar("administracion")
    argumentos["responses"] = {
        **argumentos["responses"],
        404: respuesta_problema("La licitación no existe"),
        **extra,
    }
    argumentos["openapi_extra"] = {**argumentos["openapi_extra"], **openapi_extra}
    return argumentos


def _con_limite(request: Request, limite: int) -> Request:
    """Una vista de la petición que lanza 413 en cuanto el cuerpo recibido pasa de `limite` bytes."""
    recibidos = 0

    async def recibir() -> Message:
        nonlocal recibidos
        mensaje = await request.receive()
        recibidos += len(mensaje.get("body", b""))
        if recibidos > limite:
            raise peticion_demasiado_grande()
        return mensaje

    return Request(request.scope, recibir)


@router.post(
    "/licitaciones/{licitacion_id}/documentos",
    summary="Adjuntar documentos a un borrador",
    status_code=201,
    response_model=ResultadoSubida,
    **_declarar(
        {
            413: respuesta_problema("La petición pasa del límite por petición (`peticion-demasiado-grande`)"),
            422: respuesta_problema("La petición no trae ningún archivo en `archivos`"),
        },
        requestBody=CUERPO_MULTIPART,
    ),
)
async def adjuntar_documentos(
    licitacion_id: UUID,
    request: Request,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ResultadoSubida:
    """Guarda cada PDF tal cual, con su huella SHA-256, y lo deja en cola para la lectura.

    Multipart con uno o más campos `archivos`. Un rechazo (`duplicado`, `formato_no_admitido`, `firma_no_coincide`,
    `tamano_excedido`) no afecta a los demás archivos ni a los ya adjuntados; si se rechazan todos, la respuesta sigue
    siendo 201 con `guardados` vacío. Los límites son los de `prompts/umbrales.yaml`.
    """
    limite = contenedor.umbrales.subida_max_peticion_mb * MB
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > limite:
        raise peticion_demasiado_grande()
    formulario = await _con_limite(request, limite).form()
    try:
        archivos = [
            ArchivoSubido(x.filename or "", x.file) for x in formulario.getlist(CAMPO) if isinstance(x, UploadFile)
        ]
        if not archivos:
            raise archivos_ausentes()
        try:
            # SHA-256, S3 y MariaDB son síncronos y pueden tardar: fuera del bucle de eventos.
            resultado = await run_in_threadpool(adjuntar, contenedor, licitacion_id, archivos, owner_id=owner_id)
        except LicitacionInexistente:
            raise licitacion_no_encontrada() from None
    finally:
        await formulario.close()
    return ResultadoSubida(
        guardados=[Documento.desde_dominio(x.documento, x.estado) for x in resultado.guardados],
        rechazados=[Rechazado(nombre=x.nombre, causa=x.causa) for x in resultado.rechazados],
    )


@router.get(
    "/licitaciones/{licitacion_id}/documentos",
    summary="Listar los documentos de una licitación",
    response_model=ListaDocumentos,
    **_declarar({}),
)
def listar(
    licitacion_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaDocumentos:
    """Los documentos por orden de adjunto, con su estado de procesamiento."""
    try:
        documentos = listar_documentos(contenedor, licitacion_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    elementos = [Documento.desde_dominio(x.documento, x.estado) for x in documentos]
    return ListaDocumentos(elementos=elementos, total=len(elementos))


@router.get(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}/contenido",
    summary="Descargar el original de un documento",
    **_declarar(
        {
            200: {
                "description": "Los bytes del original, tal cual se subieron",
                "content": {"application/octet-stream": BINARIO, "application/json": BINARIO},
            },
            404: respuesta_problema("La licitación o el documento no existen"),
        }
    ),
    response_class=StreamingResponse,
)
def contenido(
    licitacion_id: UUID,
    documento_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> StreamingResponse:
    """El original guardado, sin transformar: su SHA-256 es el de `huella_sha256`."""
    encontrado = abrir_contenido(contenedor, licitacion_id, documento_id, owner_id=owner_id)
    if encontrado is None:
        raise documento_no_encontrado()
    documento, trozos = encontrado
    return StreamingResponse(
        trozos,
        media_type="application/octet-stream",
        headers={
            "Content-Length": str(documento.tamano_bytes),
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(documento.nombre)}",
            "X-Content-Type-Options": "nosniff",
        },
    )
