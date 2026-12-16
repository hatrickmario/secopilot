"""Repositorio de documentos de la empresa de la sesión: cargar, listar y descargar el original (FR-02, FR-03, FR-27).

Todas las rutas son del perfil `empresa`: administración recibe 403 (también al descargar) y el `owner_id` sale de la
sesión, nunca de la ruta. Un documento de otra empresa da 404, como uno que no existe (ADR-008 §3.4). La subida lee el
multipart igual que la de una licitación (ver `api.documentos`): primero sesión, CSRF y perfil, después el cuerpo.
"""

from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from secopilot.api.dependencias import contenedor_actual, declarar, empresa_actual, respuesta_problema
from secopilot.api.documentos import BINARIO, CAMPO, CUERPO_MULTIPART, MB, con_limite
from secopilot.api.errores import archivos_ausentes, documento_no_encontrado, peticion_demasiado_grande
from secopilot.contrato.documentos import Documento, ListaDocumentos, Rechazado, ResultadoSubida
from secopilot.dominio.cuentas import OwnerId
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.repositorio import abrir_contenido, cargar, listar_documentos

router = APIRouter(prefix="/repositorio")


def _declarar(extra: dict[int | str, dict[str, Any]], **openapi_extra: Any) -> dict[str, Any]:
    argumentos = declarar("empresa")
    argumentos["responses"] = {**argumentos["responses"], **extra}
    argumentos["openapi_extra"] = {**argumentos["openapi_extra"], **openapi_extra}
    return argumentos


@router.post(
    "/documentos",
    summary="Cargar documentos al repositorio de la empresa",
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
async def cargar_documentos(
    request: Request,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ResultadoSubida:
    """Guarda cada PDF tal cual en el repositorio de la empresa de la sesión, con su huella SHA-256, y lo deja en cola.

    Multipart con uno o más campos `archivos`, con las mismas comprobaciones y causas de rechazo que la subida de una
    licitación (`duplicado` es por repositorio: el mismo PDF en dos empresas no es un duplicado). Si se rechazan todos, la
    respuesta sigue siendo 201 con `guardados` vacío.
    """
    limite = contenedor.umbrales.subida_max_peticion_mb * MB
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > limite:
        raise peticion_demasiado_grande()
    formulario = await con_limite(request, limite).form()
    try:
        archivos = [
            ArchivoSubido(x.filename or "", x.file) for x in formulario.getlist(CAMPO) if isinstance(x, UploadFile)
        ]
        if not archivos:
            raise archivos_ausentes()
        # SHA-256, S3 y MariaDB son síncronos y pueden tardar: fuera del bucle de eventos.
        resultado = await run_in_threadpool(cargar, contenedor, archivos, owner_id=owner_id)
    finally:
        await formulario.close()
    return ResultadoSubida(
        guardados=[Documento.desde_dominio(x.documento, x.estado) for x in resultado.guardados],
        rechazados=[Rechazado(nombre=x.nombre, causa=x.causa) for x in resultado.rechazados],
    )


@router.get(
    "/documentos",
    summary="Listar los documentos del repositorio de la empresa",
    response_model=ListaDocumentos,
    **_declarar({}),
)
def listar(
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaDocumentos:
    """Los documentos de la empresa de la sesión por orden de carga, con su estado y, si ya se leyeron, sus páginas."""
    documentos = listar_documentos(contenedor, owner_id=owner_id)
    elementos = [Documento.desde_dominio(x.documento, x.estado, x.lectura, x.causa_fallo) for x in documentos]
    return ListaDocumentos(elementos=elementos, total=len(elementos))


@router.get(
    "/documentos/{documento_id}/contenido",
    summary="Descargar el original de un documento del repositorio",
    **_declarar(
        {
            200: {
                "description": "Los bytes del original, tal cual se subieron",
                "content": {"application/octet-stream": BINARIO, "application/json": BINARIO},
            },
            404: respuesta_problema("El documento no existe o es de otra empresa (`documento-no-encontrado`)"),
        }
    ),
    response_class=StreamingResponse,
)
def contenido(
    documento_id: UUID,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> StreamingResponse:
    """El original guardado, sin transformar: su SHA-256 es el de `huella_sha256`."""
    encontrado = abrir_contenido(contenedor, documento_id, owner_id=owner_id)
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
