"""Reintentar un trabajo fallido de una licitación (FR-30)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from secopilot.api.dependencias import administracion_actual, contenedor_actual, declarar, respuesta_problema
from secopilot.api.errores import (
    documento_retirado,
    licitacion_no_encontrada,
    licitacion_publicada,
    trabajo_no_encontrado,
    trabajo_no_fallido,
)
from secopilot.contrato.trabajos import TrabajoReintentado
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import DocumentoRetirado
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente, LicitacionPublicada
from secopilot.servicios.trabajos import TrabajoInexistente, TrabajoNoFallido, reintentar_trabajo

router = APIRouter()


@router.post(
    "/licitaciones/{licitacion_id}/trabajos/{trabajo_id}/reintentar",
    summary="Reintentar un trabajo fallido de un borrador",
    status_code=202,
    response_model=TrabajoReintentado,
    **{
        **declarar("administracion"),
        "responses": {
            **declarar("administracion")["responses"],
            404: respuesta_problema("La licitación no existe o el trabajo no es suyo (`trabajo-no-encontrado`)"),
            409: respuesta_problema("`licitacion-publicada`, `documento-retirado` o `trabajo-no-fallido`"),
        },
    },
)
def reintentar(
    licitacion_id: UUID,
    trabajo_id: UUID,
    owner_id: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> TrabajoReintentado:
    """Vuelve a poner en cola un trabajo `fallido` de cualquier etapa; una lectura vuelve a leer solo su documento."""
    try:
        trabajo = reintentar_trabajo(contenedor, licitacion_id, trabajo_id, owner_id=owner_id)
    except LicitacionInexistente:
        raise licitacion_no_encontrada() from None
    except LicitacionPublicada:
        raise licitacion_publicada() from None
    except TrabajoInexistente:
        raise trabajo_no_encontrado() from None
    except DocumentoRetirado:
        raise documento_retirado() from None
    except TrabajoNoFallido:
        raise trabajo_no_fallido() from None
    return TrabajoReintentado(trabajo_id=trabajo.id, estado=trabajo.estado)
