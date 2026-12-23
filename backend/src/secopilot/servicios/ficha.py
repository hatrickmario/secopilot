"""Corregir la fecha de cierre y el presupuesto oficial de un borrador (FR-28, EBI-81)."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.licitaciones import CorreccionUsuario, Licitacion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import exigir_borrador


def corregir_ficha(
    contenedor: Contenedor, licitacion_id: UUID, cambios: CorreccionUsuario, *, owner_id: OwnerId
) -> Licitacion:
    """Guarda los valores del usuario (ya validados) y devuelve la licitación.

    El repositorio exige el borrador, escribe y sube `version_cambios` en una sola operación: una publicación no
    puede ver la corrección sin su cambio anotado. `LicitacionInexistente` o `LicitacionPublicada`.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    contenedor.licitaciones.corregir_ficha(licitacion_id, cambios, owner_id=owner_id)
    corregida = contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id)
    assert corregida is not None  # noqa: S101 - se acaba de escribir en ella
    return corregida
