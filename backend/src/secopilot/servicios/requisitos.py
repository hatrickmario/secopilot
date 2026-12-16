"""Consulta de los requisitos extraídos de una licitación (FR-07, FR-08). Los escribe la etapa `extraccion`."""

from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.requisitos import Requisito
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import obtener_licitacion


def listar_requisitos(
    contenedor: Contenedor,
    perfil: Perfil,
    licitacion_id: UUID,
    *,
    documento_id: UUID | None = None,
    limite: int,
    desplazamiento: int = 0,
) -> tuple[list[Requisito], int] | None:
    """Los requisitos de la licitación (de un documento, si se pide) y su total.

    `None` si la licitación no existe. Una empresa solo ve las publicadas (`CatalogoPublicado`); los requisitos son
    siempre de administración.
    """
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        return None
    return contenedor.requisitos.listar(
        licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        documento_id=documento_id,
        limite=limite,
        desplazamiento=desplazamiento,
    )
