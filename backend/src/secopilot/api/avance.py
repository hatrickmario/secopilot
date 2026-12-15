"""Avance por etapa de una licitación o una postulación, por sondeo y con ETag (ADR-008 §3.5 y §3.9)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response

from secopilot.api.dependencias import administracion_actual, contenedor_actual, declarar, empresa_actual
from secopilot.api.errores import ambito_no_encontrado
from secopilot.contrato.avance import Avance
from secopilot.contrato.sesion import Problema
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Ambito
from secopilot.servicios.avance import AmbitoNoEncontrado, obtener_avance
from secopilot.servicios.contenedor import Contenedor

router = APIRouter()

CABECERA_ETAG = {
    "ETag": {"description": "Huella del avance; repítela en `If-None-Match`.", "schema": {"type": "string"}}
}


def _declarar(perfil: str) -> dict[str, Any]:
    argumentos = declarar(perfil)
    argumentos["responses"] = {
        **argumentos["responses"],
        200: {"description": "Avance del ámbito", "headers": CABECERA_ETAG},
        304: {"description": "Nada cambió desde el `ETag` recibido"},
        404: {"model": Problema, "description": "El ámbito no existe"},
    }
    return argumentos


def _responder(
    contenedor: Contenedor, ambito: Ambito, ambito_id: UUID, si_no_coincide: str | None, owner_id: OwnerId | None
) -> Response:
    try:
        resultado = obtener_avance(contenedor, ambito, ambito_id, si_no_coincide=si_no_coincide, owner_id=owner_id)
    except AmbitoNoEncontrado:
        raise ambito_no_encontrado() from None
    if resultado.no_modificado or resultado.avance is None:
        return Response(status_code=304, headers={"ETag": resultado.etag})
    return Response(resultado.avance.model_dump_json(), media_type="application/json", headers={"ETag": resultado.etag})


@router.get(
    "/licitaciones/{licitacion_id}/avance",
    summary="Avance de una licitación",
    response_model=Avance,
    **_declarar("administracion"),
)
def avance_licitacion(
    licitacion_id: UUID,
    si_no_coincide: str | None = Header(default=None, alias="If-None-Match"),
    _: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Response:
    """Etapa en curso, trabajos por estado y estado de cada documento. Con `If-None-Match` igual, 304."""
    return _responder(contenedor, Ambito.licitacion, licitacion_id, si_no_coincide, None)


@router.get(
    "/postulaciones/{postulacion_id}/avance",
    summary="Avance de una postulación",
    response_model=Avance,
    **_declarar("empresa"),
)
def avance_postulacion(
    postulacion_id: UUID,
    si_no_coincide: str | None = Header(default=None, alias="If-None-Match"),
    owner_id: OwnerId = Depends(empresa_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> Response:
    """Etapa en curso y trabajos por estado de la postulación de la empresa de la sesión. Con `If-None-Match`, 304."""
    return _responder(contenedor, Ambito.postulacion, postulacion_id, si_no_coincide, owner_id)
