"""Escribir en una licitación en borrador sin que se cuele en una publicada (EBI-141).

Cada escritura que cambia algo lo anota en `licitaciones.version_cambios`; `publicar` exige que ese contador no haya cambiado
desde que comprobó las condiciones. No hay transacción entre repositorios.
"""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionPublicada, exigir_borrador


def anotar_cambio(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> None:
    """Sube `version_cambios` del borrador; `LicitacionPublicada` si ya no lo es."""
    if not contenedor.licitaciones.anotar_cambio(licitacion_id, owner_id=owner_id):
        raise LicitacionPublicada(licitacion_id)


def escribir_en_borrador[T](
    contenedor: Contenedor,
    licitacion_id: UUID,
    *,
    owner_id: OwnerId,
    orden: Literal["escribir_antes", "anotar_antes"],
    escribir: Callable[[], T],
    deshacer: Callable[[T], None],
    escribio: Callable[[T], bool] = lambda _: True,
) -> T:
    """Exige el borrador, escribe y anota el cambio en el orden pedido; si la licitación se publicó, no deja nada.

    `escribir_antes` es para lo que impide publicar (un documento nuevo): si la anotación no llega, `deshacer` borra lo
    escrito. `anotar_antes`, para lo que puede cumplir una condición de publicación (una decisión): una publicación
    que vea la escritura ya ve el cambio anotado.

    Con `escribir_antes`, si `escribio(resultado)` es falso no hay cambio que anotar; solo se vuelve a exigir el
    borrador.

    `LicitacionInexistente` o `LicitacionPublicada`.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)

    if orden == "anotar_antes":
        anotar_cambio(contenedor, licitacion_id, owner_id=owner_id)
        return escribir()
    resultado = escribir()
    if not escribio(resultado):
        exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
        return resultado
    try:
        anotar_cambio(contenedor, licitacion_id, owner_id=owner_id)
    except Exception:  # publicada, o la anotación falló: sin ella no puede quedar lo escrito
        deshacer(resultado)
        raise
    return resultado
