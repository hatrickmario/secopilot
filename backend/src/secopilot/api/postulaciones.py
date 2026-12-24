"""Postulaciones de la empresa de la sesión: abrir, consultar y asociar evidencias (FR-01, FR-27, FR-31).

Todas las rutas son del perfil `empresa` y el `owner_id` sale de la sesión: una postulación o un documento de otra
empresa dan 404, como uno que no existe (ADR-008 §3.4).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from secopilot.api.dependencias import contenedor_actual, declarar, empresa_actual, respuesta_problema
from secopilot.api.documentos import CUERPO_MULTIPART, archivos_subidos
from secopilot.api.errores import (
    documento_no_encontrado,
    documento_no_vinculable,
    evidencia_ilegible,
    evidencias_en_proceso,
    licitacion_no_encontrada,
    postulacion_enviada,
    postulacion_no_encontrada,
    requisito_no_encontrado,
)
from secopilot.contrato.documentos import Documento, Rechazado
from secopilot.contrato.postulaciones import (
    Confirmacion,
    DocumentoEvidencia,
    Evidencias,
    ListaPostulaciones,
    ListaResultados,
    NuevaPostulacion,
    Postulacion,
    RequisitoPostulacion,
    Resultado,
    ResultadoEvidencias,
)
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.postulaciones import PostulacionEnviada
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente
from secopilot.servicios.postulaciones import (
    DocumentoInexistente,
    DocumentoNoVinculable,
    EvidenciaIlegible,
    EvidenciasEnProceso,
    PostulacionConRequisitos,
    PostulacionInexistente,
    abrir_postulacion,
    asociar_evidencias,
    cargar_evidencias,
    confirmar_postulacion,
    listar_postulaciones,
    listar_resultados,
    obtener_postulacion,
)
from secopilot.servicios.requisitos import RequisitoInexistente

router = APIRouter(prefix="/postulaciones")

NO_EXISTE = "La postulación no existe o es de otra empresa (`postulacion-no-encontrada`)"
YA_ENVIADA = "La postulación ya se confirmó y es de solo lectura (`postulacion-enviada`)"
RUTA_EVIDENCIAS = "/{postulacion_id}/requisitos/{requisito_id}/evidencias"


def _declarar(extra: dict[int | str, dict[str, Any]], **openapi_extra: Any) -> dict[str, Any]:
    argumentos = declarar("empresa")
    argumentos["responses"] = {**argumentos["responses"], **extra}
    argumentos["openapi_extra"] = {**argumentos["openapi_extra"], **openapi_extra}
    return argumentos


def _a_contrato(x: PostulacionConRequisitos) -> Postulacion:
    return Postulacion(
        id=x.postulacion.id,
        licitacion_id=x.postulacion.licitacion_id,
        estado=x.postulacion.estado,
        requisitos=[
            RequisitoPostulacion(
                requisito_id=r.requisito.id,
                texto_literal=r.requisito.texto_literal,
                tipo=r.requisito.tipo,
                categoria=r.requisito.categoria,
                evidencias=r.evidencias,
            )
            for r in x.requisitos
        ],
        sin_evidencia=x.sin_evidencia,
    )


@router.post(
    "",
    summary="Abrir o recuperar la postulación a una licitación",
    status_code=201,
    response_model=Postulacion,
    **_declarar(
        {
            200: {"model": Postulacion, "description": "La empresa ya tenía postulación: se devuelve la existente"},
            404: respuesta_problema("La licitación no existe o no está publicada (`licitacion-no-encontrada`)"),
        }
    ),
)
def abrir(
    cuerpo: NuevaPostulacion,
    respuesta: Response,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Postulacion:
    """Una sola postulación por empresa y licitación publicada."""
    try:
        postulacion, creada = abrir_postulacion(contenedor, cuerpo.licitacion_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    if not creada:
        respuesta.status_code = 200
    return _a_contrato(postulacion)


@router.get("", summary="Listar las postulaciones de la empresa", response_model=ListaPostulaciones, **_declarar({}))
def listar(
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaPostulaciones:
    """Solo las de la empresa de la sesión, por orden de creación."""
    elementos = [_a_contrato(x) for x in listar_postulaciones(contenedor, owner_id=owner_id)]
    return ListaPostulaciones(elementos=elementos, total=len(elementos))


@router.get(
    "/{postulacion_id}",
    summary="Consultar una postulación",
    response_model=Postulacion,
    **_declarar({404: respuesta_problema(NO_EXISTE)}),
)
def consultar(
    postulacion_id: UUID,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Postulacion:
    """Su estado, los requisitos activos con sus evidencias y cuántos quedan sin ninguna."""
    try:
        return _a_contrato(obtener_postulacion(contenedor, postulacion_id, owner_id=owner_id))
    except PostulacionInexistente:
        raise postulacion_no_encontrada() from None


@router.put(
    RUTA_EVIDENCIAS,
    summary="Reemplazar las evidencias de un requisito",
    response_model=Evidencias,
    **_declarar(
        {
            404: respuesta_problema(
                "No existen la postulación, el requisito o alguno de los documentos (`documento-no-encontrado`, "
                "también si es de otra empresa)"
            ),
            409: respuesta_problema(
                "Un documento nuevo no está procesado e indexado (`documento-no-vinculable`, con su `estado`) o la "
                "postulación ya se confirmó (`postulacion-enviada`)"
            ),
        }
    ),
)
def asociar(
    postulacion_id: UUID,
    requisito_id: UUID,
    cuerpo: Evidencias,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Evidencias:
    """Recibe la lista completa: los documentos que omite se desvinculan y siguen en el repositorio. Todo o nada."""
    try:
        guardadas = asociar_evidencias(
            contenedor, postulacion_id, requisito_id, cuerpo.documento_ids, owner_id=owner_id
        )
    except PostulacionInexistente:
        raise postulacion_no_encontrada() from None
    except PostulacionEnviada:
        raise postulacion_enviada() from None
    except RequisitoInexistente:
        raise requisito_no_encontrado() from None
    except DocumentoInexistente:
        raise documento_no_encontrado() from None
    except DocumentoNoVinculable as error:
        raise documento_no_vinculable(error.estado) from None
    return Evidencias(documento_ids=guardadas)


@router.post(
    RUTA_EVIDENCIAS,
    summary="Cargar una evidencia nueva para un requisito",
    status_code=201,
    response_model=ResultadoEvidencias,
    **_declarar(
        {
            404: respuesta_problema("La postulación o el requisito no existen"),
            409: respuesta_problema(YA_ENVIADA),
            413: respuesta_problema("La petición pasa del límite por petición (`peticion-demasiado-grande`)"),
            422: respuesta_problema("La petición no trae ningún archivo en `archivos`"),
        },
        requestBody=CUERPO_MULTIPART,
    ),
)
async def cargar(
    postulacion_id: UUID,
    requisito_id: UUID,
    request: Request,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ResultadoEvidencias:
    """Guarda PDF, DOCX o XLSX en el repositorio y los asocia al requisito al momento, sin esperar a procesarlos.

    Un archivo que ya estaba en el repositorio no se guarda otra vez: se asocia el existente, con `existente: true`.
    """
    try:
        async with archivos_subidos(request, contenedor) as archivos:
            resultado = await run_in_threadpool(
                cargar_evidencias, contenedor, postulacion_id, requisito_id, archivos, owner_id=owner_id
            )
    except PostulacionInexistente:
        raise postulacion_no_encontrada() from None
    except PostulacionEnviada:
        raise postulacion_enviada() from None
    except RequisitoInexistente:
        raise requisito_no_encontrado() from None
    return ResultadoEvidencias(
        guardados=[
            DocumentoEvidencia(
                **Documento.desde_dominio(
                    x.documento.documento,
                    x.documento.estado,
                    x.documento.lectura,
                    x.documento.causa_fallo,
                    paginas_ocr=x.documento.paginas_ocr,
                    umbral_calidad=contenedor.umbrales.calidad_lectura_umbral,
                ).model_dump(),
                existente=x.existente,
            )
            for x in resultado.guardadas
        ],
        rechazados=[Rechazado(nombre=x.nombre, causa=x.causa) for x in resultado.rechazadas],
    )


@router.post(
    "/{postulacion_id}/confirmar",
    summary="Confirmar la postulación e iniciar el análisis",
    status_code=202,
    response_model=Confirmacion,
    **_declarar(
        {
            404: respuesta_problema(NO_EXISTE),
            409: respuesta_problema(
                "Ya se confirmó (`postulacion-enviada`), alguna evidencia falló al leerse o indexarse "
                "(`evidencia-ilegible`, con `documento_ids`) o alguna aún se está procesando (`evidencias-en-proceso`)"
            ),
        }
    ),
)
def confirmar(
    postulacion_id: UUID,
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Confirmacion:
    """Fija los requisitos y las evidencias, deja la postulación en solo lectura y pone el análisis en cola."""
    try:
        return Confirmacion(ejecucion_id=confirmar_postulacion(contenedor, postulacion_id, owner_id=owner_id))
    except PostulacionInexistente:
        raise postulacion_no_encontrada() from None
    except PostulacionEnviada:
        raise postulacion_enviada() from None
    except EvidenciaIlegible as error:
        raise evidencia_ilegible(error.documento_ids) from None
    except EvidenciasEnProceso:
        raise evidencias_en_proceso() from None


@router.get(
    "/{postulacion_id}/resultados",
    summary="Consultar los resultados del análisis",
    response_model=ListaResultados,
    **_declarar({404: respuesta_problema(NO_EXISTE)}),
)
def resultados(
    postulacion_id: UUID,
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaResultados:
    """Un resultado por requisito, con la cita del requisito y, si la hay, la de la evidencia."""
    try:
        encontrados, total = listar_resultados(
            contenedor, postulacion_id, owner_id=owner_id, limite=limite, desplazamiento=desplazamiento
        )
    except PostulacionInexistente:
        raise postulacion_no_encontrada() from None
    return ListaResultados(elementos=[Resultado.desde_dominio(r, x) for r, x in encontrados], total=total)
