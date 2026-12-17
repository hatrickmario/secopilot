"""Lectura del gold de `eval/guia-anotacion.md` §8 y traducción de su vocabulario al de la API."""

import json
from pathlib import Path
from typing import Any

from secopilot.harness.emparejamiento import Elemento

TIPOS = {
    "habilitante": "habilitante",
    "ponderable": "criterio_ponderable",
    "especificacion": "especificacion_tecnica",
    "documento": "documento_obligatorio",
}
CATEGORIAS = {"juridica", "financiera", "tecnica", "experiencia", "equipo_de_trabajo", "documental"}


class GoldInvalido(ValueError):
    """El gold tiene un valor que el harness no entiende; el mensaje no copia texto del documento."""


def traducir_tipo(valor: str) -> str:
    if valor in TIPOS:
        return TIPOS[valor]
    if valor in TIPOS.values():
        return valor
    raise GoldInvalido(f"tipo desconocido en el gold: {valor!r}")


def traducir_categoria(valor: str) -> str:
    if valor == "equipo":
        return "equipo_de_trabajo"
    if valor in CATEGORIAS:
        return valor
    raise GoldInvalido(f"categoría desconocida en el gold: {valor!r}")


def leer_gold(ruta: Path) -> list[Elemento]:
    """Los requisitos anotados, en el vocabulario de la API. `orden` es su posición en el archivo."""
    datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    return [
        Elemento(
            id=str(fila["id"]),
            pagina=int(fila["pagina"]),
            texto=str(fila["texto"]),
            orden=orden,
            tipo=traducir_tipo(str(fila["tipo"])),
            categoria=traducir_categoria(str(fila["categoria"])),
        )
        for orden, fila in enumerate(datos["requisitos"])
    ]
