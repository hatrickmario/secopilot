"""Requisitos extraídos de una licitación (FR-07, FR-08)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from secopilot.api.dependencias import contenedor_actual, declarar, respuesta_problema, sesion_actual
from secopilot.api.errores import licitacion_no_encontrada, requisito_no_encontrado
from secopilot.contrato.requisitos import ListaRequisitos, Requisito
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import LicitacionInexistente
from secopilot.servicios.requisitos import listar_requisitos, obtener_requisito
from secopilot.servicios.sesiones import SesionActual

router = APIRouter()


@router.get(
    "/licitaciones/{licitacion_id}/requisitos",
    summary="Listar los requisitos de una licitación",
    response_model=ListaRequisitos,
    **{
        **declarar("cualquiera"),
        "responses": {
            **declarar("cualquiera")["responses"],
            404: respuesta_problema("La licitación no existe, o es un borrador y quien pide es una empresa"),
        },
    },
)
def listar(
    licitacion_id: UUID,
    documento_id: UUID | None = Query(None, description="Solo los requisitos de ese documento."),  # noqa: B008
    estado_revision: EstadoRevision | None = Query(  # noqa: B008
        None, description="Solo los que están en ese estado de revisión."
    ),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaRequisitos:
    """Las propuestas con cita verificada, por documento y orden de aparición.

    Administración las lee siempre; una empresa, solo las de licitaciones publicadas. Un documento sin extraer, o cuya
    extracción falló, no aporta ninguna.
    """
    encontrados = listar_requisitos(
        contenedor,
        sesion.cuenta.perfil,
        licitacion_id,
        documento_id=documento_id,
        estado_revision=estado_revision,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    if encontrados is None:
        raise licitacion_no_encontrada()
    requisitos, total = encontrados
    return ListaRequisitos(
        elementos=[Requisito.desde_dominio(x.requisito, x.documento_nombre) for x in requisitos], total=total
    )


@router.get(
    "/licitaciones/{licitacion_id}/requisitos/{requisito_id}",
    summary="Consultar un requisito de una licitación",
    response_model=Requisito,
    **{
        **declarar("cualquiera"),
        "responses": {
            **declarar("cualquiera")["responses"],
            404: respuesta_problema(
                "La licitación o el requisito no existen, o es un borrador y quien pide es una empresa"
            ),
        },
    },
)
def consultar(
    licitacion_id: UUID,
    requisito_id: UUID,
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Requisito:
    """El requisito con su documento, su cita y su estado de revisión."""
    try:
        encontrado = obtener_requisito(contenedor, sesion.cuenta.perfil, licitacion_id, requisito_id)
    except LicitacionInexistente as error:
        raise licitacion_no_encontrada() from error
    if encontrado is None:
        raise requisito_no_encontrado()
    return Requisito.desde_dominio(encontrado.requisito, encontrado.documento_nombre)
