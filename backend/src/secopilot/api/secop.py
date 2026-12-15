"""Consulta de fichas de SECOP II (FR-28)."""

from typing import Any

from fastapi import APIRouter, Depends, Query

from secopilot.api.dependencias import administracion_actual, contenedor_actual, declarar, respuesta_problema
from secopilot.api.errores import fuente_no_disponible, proceso_no_encontrado
from secopilot.contrato.licitaciones import Ficha, FichasProceso
from secopilot.dominio.cuentas import OwnerId
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import FuenteSecopNoDisponible, ProcesoNoEncontrado, consultar_fichas

router = APIRouter()


def _declarar() -> dict[str, Any]:
    argumentos = declarar("administracion")
    argumentos["responses"] = {
        **argumentos["responses"],
        404: respuesta_problema("SECOP II no tiene filas para el código (`proceso-no-encontrado`)"),
        502: respuesta_problema("SECOP II no respondió a tiempo (`fuente-no-disponible`)"),
    }
    return argumentos


@router.get("/secop/procesos", summary="Fichas de SECOP II de un código", response_model=FichasProceso, **_declarar())
def fichas_del_proceso(
    codigo: str = Query(min_length=1, max_length=64, description="Código del proceso, p. ej. `CO1.NTC.10633812`."),
    _: OwnerId = Depends(administracion_actual),  # noqa: B008
    contenedor: Contenedor = Depends(contenedor_actual),  # noqa: B008
) -> FichasProceso:
    """Una ficha por cada fila de la fuente que contiene el código exacto. No crea nada."""
    try:
        fichas = consultar_fichas(contenedor, codigo)
    except ProcesoNoEncontrado:
        raise proceso_no_encontrado() from None
    except FuenteSecopNoDisponible:
        raise fuente_no_disponible() from None
    return FichasProceso(fichas=[Ficha.desde_dominio(ficha) for ficha in fichas])
