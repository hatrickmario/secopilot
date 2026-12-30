"""Documentos de una licitación: adjuntar, listar y recuperar el original (FR-02).

La subida no usa un parámetro `File(...)`: FastAPI leería todo el cuerpo antes de resolver las dependencias, y un
anónimo podría subir 500 MB antes del 401. La ruta comprueba sesión, CSRF y perfil primero y solo entonces lee el
multipart, con el límite por petición aplicado por `Content-Length` y mientras llega.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import Message

from secopilot.api.dependencias import (
    administracion_actual,
    contenedor_actual,
    declarar,
    respuesta_problema,
    sesion_actual,
)
from secopilot.api.errores import (
    archivo_rechazado,
    archivos_ausentes,
    documento_duplicado,
    documento_en_proceso,
    documento_no_encontrado,
    documento_no_reextraible,
    documento_retirado,
    licitacion_no_encontrada,
    licitacion_publicada,
    peticion_demasiado_grande,
)
from secopilot.contrato.documentos import (
    Bloque,
    CorreccionDocumento,
    Documento,
    ListaBloques,
    ListaDocumentos,
    Rechazado,
    ResultadoSubida,
)
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    Causa,
    DocumentoEnProceso,
    DocumentoNoReextraible,
    DocumentoRetirado,
    nombre_base,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    DocumentoConEstado,
    DocumentoInexistente,
    ReemplazoRechazado,
    abrir_contenido,
    adjuntar,
    corregir_documento,
    listar_bloques,
    listar_documentos,
    reemplazar_documento,
    reextraer_documento,
    retirar_documento,
)
from secopilot.servicios.licitaciones import LicitacionInexistente, LicitacionPublicada
from secopilot.servicios.sesiones import SesionActual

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
CAMPO_REEMPLAZO = "archivo"
CUERPO_REEMPLAZO: dict[str, Any] = {
    "required": True,
    "content": {
        "multipart/form-data": {
            "schema": {
                "type": "object",
                "properties": {CAMPO_REEMPLAZO: {"type": "string", "format": "binary"}},
                "required": [CAMPO_REEMPLAZO],
            }
        }
    },
}
BINARIO = {"schema": {"type": "string", "format": "binary"}}


def disposicion(nombre: str) -> str:
    """`Content-Disposition` de la descarga.

    El documento que sale de un ZIP se descarga con su nombre de archivo, sin la ruta: 1.000 caracteres no caben en una
    cabecera.
    """
    return f"attachment; filename*=UTF-8''{quote(nombre_base(nombre))}"


def _a_contrato(x: DocumentoConEstado, contenedor: Contenedor) -> Documento:
    return Documento.desde_dominio(
        x.documento,
        x.estado,
        x.lectura,
        x.causa_fallo,
        x.requisitos_descartados,
        x.paginas_sin_extraer,
        x.rechazados,
        paginas_ocr=x.paginas_ocr,
        vigencia_sistema=x.vigencia_sistema,
        trabajo_fallido_id=x.trabajo_fallido_id,
        umbral_calidad=contenedor.umbrales.calidad_lectura_umbral,
    )


def _declarar(extra: dict[int | str, dict[str, Any]], **openapi_extra: Any) -> dict[str, Any]:
    argumentos = declarar("administracion")
    argumentos["responses"] = {
        **argumentos["responses"],
        404: respuesta_problema("La licitación no existe"),
        **extra,
    }
    argumentos["openapi_extra"] = {**argumentos["openapi_extra"], **openapi_extra}
    return argumentos


def con_limite(request: Request, limite: int) -> Request:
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


@asynccontextmanager
async def archivos_subidos(
    request: Request, contenedor: Contenedor, campo: str = CAMPO
) -> AsyncIterator[list[ArchivoSubido]]:
    """Los archivos del campo `campo` (`archivos`), con el límite por petición aplicado por cabecera y mientras llegan.

    413 si la petición pasa del límite y 422 si no trae ninguno. Los archivos se cierran al salir.
    """
    limite = contenedor.umbrales.subida_max_peticion_mb * MB
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > limite:
        raise peticion_demasiado_grande()
    formulario = await con_limite(request, limite).form()
    try:
        archivos = [
            ArchivoSubido(x.filename or "", x.file) for x in formulario.getlist(campo) if isinstance(x, UploadFile)
        ]
        if not archivos:
            raise archivos_ausentes(campo)
        yield archivos
    finally:
        await formulario.close()


@router.post(
    "/licitaciones/{licitacion_id}/documentos",
    summary="Adjuntar documentos a un borrador",
    status_code=201,
    response_model=ResultadoSubida,
    **_declarar(
        {
            409: respuesta_problema("La licitación ya está publicada (`licitacion-publicada`)"),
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
    """Guarda cada archivo (PDF, DOCX, XLSX o la página HTML del proceso) tal cual, con su huella, y lo deja en cola.

    Un `.zip` se guarda como contenedor (`tipo_contenido = zip`) y el worker lo expande: cada archivo admitido es un
    documento; lo que no se admite queda en `rechazados` del ZIP.

    Multipart con uno o más campos `archivos`. Un rechazo (`duplicado`, `formato_no_admitido`, `firma_no_coincide`,
    `tamano_excedido`) no afecta a los demás archivos ni a los ya adjuntados; si se rechazan todos, la respuesta sigue
    siendo 201 con `guardados` vacío. Los límites son los de `prompts/umbrales.yaml`.
    """
    try:
        async with archivos_subidos(request, contenedor) as archivos:
            # SHA-256, S3 y MariaDB son síncronos y pueden tardar: fuera del bucle de eventos.
            resultado = await run_in_threadpool(adjuntar, contenedor, licitacion_id, archivos, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    return ResultadoSubida(
        guardados=[
            Documento.desde_dominio(x.documento, x.estado, umbral_calidad=contenedor.umbrales.calidad_lectura_umbral)
            for x in resultado.guardados
        ],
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
    elementos = [_a_contrato(x, contenedor) for x in documentos]
    return ListaDocumentos(elementos=elementos, total=len(elementos))


@router.patch(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}",
    summary="Corregir la clasificación de un documento",
    response_model=Documento,
    **_declarar(
        {
            404: respuesta_problema("La licitación no existe o el documento no es suyo (`documento-no-encontrado`)"),
            409: respuesta_problema("La licitación ya está publicada (`licitacion-publicada`)"),
            422: respuesta_problema("Cuerpo vacío, valor fuera del enumerado o vigencia `retirado`"),
        }
    ),
)
def corregir(
    licitacion_id: UUID,
    documento_id: UUID,
    cuerpo: CorreccionDocumento,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Documento:
    """Fija o borra (`null`) el rol, la versión, las categorías y la vigencia del usuario, sin perder los del sistema.

    Un campo ausente no cambia. Fijar el rol de un documento `sin_clasificar` pide la extracción de sus requisitos.
    """
    try:
        x = corregir_documento(contenedor, licitacion_id, documento_id, cuerpo.cambios(), owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except DocumentoInexistente:
        raise documento_no_encontrado() from None
    return _a_contrato(x, contenedor)


@router.delete(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}",
    summary="Retirar un documento de un borrador",
    response_model=Documento,
    **_declarar(
        {
            404: respuesta_problema("La licitación no existe o el documento no es suyo (`documento-no-encontrado`)"),
            409: respuesta_problema("La licitación ya está publicada (`licitacion-publicada`)"),
        }
    ),
)
def retirar(
    licitacion_id: UUID,
    documento_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Documento:
    """Lo deja `retirado`: sus propuestas dejan de contar sin borrarse. No se deshace.

    El original y los bloques se conservan. Un ZIP retira además los documentos que salieron de él. Retirar uno ya
    retirado responde 200 sin cambiar nada.
    """
    try:
        x = retirar_documento(contenedor, licitacion_id, documento_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except DocumentoInexistente:
        raise documento_no_encontrado() from None
    return _a_contrato(x, contenedor)


@router.put(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}",
    summary="Reemplazar un documento de un borrador",
    status_code=201,
    response_model=Documento,
    **_declarar(
        {
            404: respuesta_problema("La licitación no existe o el documento no es suyo (`documento-no-encontrado`)"),
            409: respuesta_problema(
                "`licitacion-publicada`, `documento-retirado` o `documento-duplicado` (la huella ya está en la "
                "licitación)"
            ),
            413: respuesta_problema("La petición pasa del límite por petición (`peticion-demasiado-grande`)"),
            422: respuesta_problema("No trae `archivo`, o el archivo no se admite (`archivo-rechazado`, con `causa`)"),
        },
        requestBody=CUERPO_REEMPLAZO,
    ),
)
async def reemplazar(
    licitacion_id: UUID,
    documento_id: UUID,
    request: Request,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Documento:
    """El archivo ocupa el lugar del documento, que queda `retirado`, y se procesa como cualquiera.

    Multipart con un campo `archivo`, con las comprobaciones de la subida. Las decisiones sobre los requisitos se
    conservan donde coinciden el texto literal y la unidad.
    """
    try:
        async with archivos_subidos(request, contenedor, CAMPO_REEMPLAZO) as archivos:
            x = await run_in_threadpool(
                reemplazar_documento, contenedor, licitacion_id, documento_id, archivos[0], owner_id=owner_id
            )
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except DocumentoInexistente:
        raise documento_no_encontrado() from None
    except DocumentoRetirado:
        raise documento_retirado() from None
    except ReemplazoRechazado as rechazo:
        if rechazo.causa is Causa.duplicado:
            raise documento_duplicado() from None
        raise archivo_rechazado(rechazo.causa) from None
    return _a_contrato(x, contenedor)


@router.post(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}/reextraer",
    summary="Reextraer los requisitos de un documento",
    status_code=202,
    response_model=Documento,
    **_declarar(
        {
            404: respuesta_problema("La licitación no existe o el documento no es suyo (`documento-no-encontrado`)"),
            409: respuesta_problema(
                "`licitacion-publicada`, `documento-retirado`, `documento-no-reextraible` (un ZIP) o "
                "`documento-en-proceso` (tiene la lectura, la clasificación o la extracción sin terminar)"
            ),
        }
    ),
)
def reextraer(
    licitacion_id: UUID,
    documento_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Documento:
    """Vuelve a leer el documento desde su original y repite su clasificación, extracción y validación.

    Las propuestas con la misma huella conservan su identificador y su decisión; las que ya no aparezcan se conservan
    con `en_ultima_extraccion` en falso y no cuentan.
    """
    try:
        x = reextraer_documento(contenedor, licitacion_id, documento_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except DocumentoInexistente:
        raise documento_no_encontrado() from None
    except DocumentoRetirado:
        raise documento_retirado() from None
    except DocumentoNoReextraible:
        raise documento_no_reextraible() from None
    except DocumentoEnProceso:
        raise documento_en_proceso() from None
    return _a_contrato(x, contenedor)


@router.get(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques",
    summary="Listar los bloques de texto de un documento leído",
    response_model=ListaBloques,
    **{
        **declarar("cualquiera"),
        "responses": {
            **declarar("cualquiera")["responses"],
            404: respuesta_problema(
                "El documento no existe, es de otra licitación, o la licitación es un borrador y quien pide es una empresa"
            ),
        },
    },
)
def listar_bloques_de_documento(
    licitacion_id: UUID,
    documento_id: UUID,
    pagina: int | None = Query(None, ge=1, description="Solo los bloques de esa página (desde 1)."),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaBloques:
    """Los bloques con su localizador, unidad, orden y, en un PDF, caja; por unidad y orden de lectura.

    Administración los lee siempre; una empresa, solo de licitaciones publicadas. Un documento que aún no se ha leído (o
    cuya lectura falló) devuelve `{"elementos": [], "total": 0}`; una página sin texto no tiene bloques.
    """
    encontrados = listar_bloques(
        contenedor,
        sesion.cuenta.perfil,
        licitacion_id,
        documento_id,
        pagina=pagina,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    if encontrados is None:
        raise documento_no_encontrado()
    bloques, total = encontrados
    return ListaBloques(elementos=[Bloque.desde_dominio(x) for x in bloques], total=total)


@router.get(
    "/licitaciones/{licitacion_id}/documentos/{documento_id}/contenido",
    summary="Descargar el original de un documento",
    **_declarar(
        {
            200: {
                "description": "Los bytes del original, tal cual se subieron",
                "content": {"application/octet-stream": BINARIO},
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
            "Content-Disposition": disposicion(documento.nombre),
            "X-Content-Type-Options": "nosniff",
        },
    )
