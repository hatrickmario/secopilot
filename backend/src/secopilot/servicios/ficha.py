"""Corregir la fecha de cierre y el presupuesto oficial de un borrador (FR-28, EBI-81)."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.licitaciones import CorreccionUsuario, Licitacion
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor


def corregir_ficha(
    contenedor: Contenedor, licitacion_id: UUID, cambios: CorreccionUsuario, *, owner_id: OwnerId
) -> Licitacion:
    """Guarda los valores del usuario (ya validados) y devuelve la licitación.

    Se anota el cambio antes de escribir y la escritura exige el borrador en su propia transacción: así no hay nada
    que deshacer, y una licitación publicada nunca cambia. `LicitacionInexistente` o `LicitacionPublicada`.
    """
    escribir_en_borrador(
        contenedor,
        licitacion_id,
        owner_id=owner_id,
        orden="anotar_antes",
        escribir=lambda: contenedor.licitaciones.corregir_ficha(licitacion_id, cambios, owner_id=owner_id),
        deshacer=lambda _: None,
    )
    corregida = contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id)
    assert corregida is not None  # noqa: S101 - se acaba de escribir en ella
    return corregida
