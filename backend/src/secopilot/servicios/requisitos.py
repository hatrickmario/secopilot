"""Consulta de los requisitos extraídos de una licitación (FR-07, FR-08). Los escribe la etapa `extraccion`."""

from dataclasses import dataclass
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.requisitos import EstadoRevision, Requisito
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import LicitacionInexistente
from secopilot.servicios.licitaciones import obtener_licitacion


@dataclass(frozen=True)
class RequisitoConDocumento:
    """Un requisito con el nombre de su documento."""

    requisito: Requisito
    documento_nombre: str


def _con_documento(
    contenedor: Contenedor, licitacion_id: UUID, requisitos: list[Requisito]
) -> list[RequisitoConDocumento]:
    nombres = {d.id: d.nombre for d in contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)}
    # Un documento retirado entre las dos lecturas se lleva sus requisitos.
    return [RequisitoConDocumento(r, nombres[r.documento_id]) for r in requisitos if r.documento_id in nombres]


def obtener_requisito(
    contenedor: Contenedor, perfil: Perfil, licitacion_id: UUID, requisito_id: UUID
) -> RequisitoConDocumento | None:
    """El requisito de esa licitación, o `None`. `LicitacionInexistente` si el perfil no puede ver la licitación."""
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        raise LicitacionInexistente(licitacion_id)
    requisito = contenedor.requisitos.obtener(requisito_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return next(iter(_con_documento(contenedor, licitacion_id, [requisito] if requisito is not None else [])), None)


def listar_requisitos(
    contenedor: Contenedor,
    perfil: Perfil,
    licitacion_id: UUID,
    *,
    documento_id: UUID | None = None,
    estado_revision: EstadoRevision | None = None,
    limite: int,
    desplazamiento: int = 0,
) -> tuple[list[RequisitoConDocumento], int] | None:
    """Los requisitos de la licitación (de un documento o en un estado de revisión, si se pide) y su total.

    `None` si la licitación no existe. Una empresa solo ve las publicadas (`CatalogoPublicado`); los requisitos son
    siempre de administración.
    """
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        return None
    requisitos, total = contenedor.requisitos.listar(
        licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        documento_id=documento_id,
        estado_revision=estado_revision,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return _con_documento(contenedor, licitacion_id, requisitos), total
