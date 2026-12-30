"""Requisitos extraídos de una licitación y su revisión (FR-07 a FR-09, FR-20)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from secopilot.api.dependencias import (
    administracion_actual,
    contenedor_actual,
    declarar,
    respuesta_problema,
    sesion_actual,
)
from secopilot.api.errores import (
    licitacion_no_encontrada,
    licitacion_publicada,
    requisito_no_encontrado,
    transicion_no_valida,
)
from secopilot.contrato.requisitos import (
    DescartarRequisito,
    ListaRequisitos,
    PendientesConfirmados,
    Requisito,
    ResolucionRequisito,
)
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente, LicitacionPublicada
from secopilot.servicios.requisitos import (
    RequisitoInexistente,
    TransicionNoValida,
    confirmar_pendientes,
    listar_requisitos,
    obtener_requisito,
    resolver_requisito,
)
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
    solo_vigentes: bool = Query(
        False, description="Solo los de documentos vigentes. Para una empresa siempre lo está."
    ),
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> ListaRequisitos:
    """Las propuestas con cita verificada, por documento y orden de aparición.

    Administración las lee siempre; una empresa, solo las validadas o confirmadas de documentos vigentes de
    licitaciones publicadas, sin quién decidió ni los motivos. Un documento sin extraer, o cuya
    extracción falló, no aporta ninguna.
    """
    encontrados = listar_requisitos(
        contenedor,
        sesion.cuenta.perfil,
        licitacion_id,
        documento_id=documento_id,
        estado_revision=estado_revision,
        solo_vigentes=solo_vigentes,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    if encontrados is None:
        raise licitacion_no_encontrada()
    requisitos, total = encontrados
    return ListaRequisitos(
        elementos=[Requisito.desde_dominio(x.requisito, x.documento_nombre, x.documento_vigente) for x in requisitos],
        total=total,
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
    return Requisito.desde_dominio(encontrado.requisito, encontrado.documento_nombre, encontrado.documento_vigente)


def _declarar_escritura(conflicto: str, no_existe: str) -> dict[str, Any]:
    argumentos = declarar("administracion")
    argumentos["responses"] = {
        **argumentos["responses"],
        404: respuesta_problema(no_existe),
        409: respuesta_problema(conflicto),
    }
    return argumentos


@router.patch(
    "/licitaciones/{licitacion_id}/requisitos/{requisito_id}",
    summary="Confirmar o descartar un requisito pendiente",
    response_model=Requisito,
    **_declarar_escritura(
        "El requisito no está pendiente (`transicion-no-valida`) o la licitación está publicada "
        "(`licitacion-publicada`)",
        "La licitación o el requisito no existen",
    ),
)
def resolver(
    licitacion_id: UUID,
    requisito_id: UUID,
    cuerpo: ResolucionRequisito,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Requisito:
    """Guarda la decisión con la cuenta y la hora. Un descartado se conserva, pero deja de contar como requisito."""
    try:
        resuelto = resolver_requisito(
            contenedor,
            licitacion_id,
            requisito_id,
            owner_id=owner_id,
            cuenta_id=sesion.cuenta_id,
            motivo_descarte=cuerpo.motivo if isinstance(cuerpo, DescartarRequisito) else None,
        )
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except RequisitoInexistente:
        raise requisito_no_encontrado() from None
    except TransicionNoValida:
        raise transicion_no_valida() from None
    return Requisito.desde_dominio(resuelto.requisito, resuelto.documento_nombre, resuelto.documento_vigente)


@router.post(
    "/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes",
    summary="Confirmar todos los requisitos pendientes",
    response_model=PendientesConfirmados,
    **_declarar_escritura(
        "La licitación está publicada (`licitacion-publicada`), u otra petición resolvió alguno a la vez "
        "(`transicion-no-valida`)",
        "La licitación no existe",
    ),
)
def confirmar_todos(
    licitacion_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    sesion: SesionActual = Depends(sesion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> PendientesConfirmados:
    """Confirma los pendientes de documentos vigentes; no toca los validados, los confirmados ni los descartados."""
    try:
        confirmados = confirmar_pendientes(contenedor, licitacion_id, owner_id=owner_id, cuenta_id=sesion.cuenta_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except TransicionNoValida:
        raise transicion_no_valida() from None
    return PendientesConfirmados(confirmados=confirmados)
