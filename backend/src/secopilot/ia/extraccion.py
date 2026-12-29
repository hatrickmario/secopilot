"""Prompt y esquema de la extracción de requisitos (FR-07, FR-08), versionados en `prompts/extraccion/`."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from secopilot.ia.modelo import Mensaje, PeticionModelo

PROMPT_ID = "extraccion"
VERSION_PROMPT = "v1"
# Los del spike S0-06. Cambiarlos, como cambiar el prompt o el esquema, invalida las grabaciones (ADR-008 §3.11).
PARAMETROS = {"max_tokens": 16000, "esfuerzo": "medium"}


class PropuestaRequisito(BaseModel):
    """Una propuesta del modelo. `tipo` y `categoria` son texto: el dominio descarta los valores que no existen."""

    texto_literal: str
    pagina: int
    tipo: str
    categoria: str


class SalidaExtraccion(BaseModel):
    """Lo que devuelve el modelo para una página."""

    requisitos: list[PropuestaRequisito]


def cargar_sistema(directorio_prompts: Path) -> str:
    """El prompt de sistema de la versión vigente."""
    ruta = directorio_prompts / PROMPT_ID / VERSION_PROMPT / "sistema.md"
    return ruta.read_text(encoding="utf-8").strip()


def peticion_de_pagina(sistema: str, pagina: int, textos: Sequence[str]) -> PeticionModelo:
    """La petición de una página: los textos de sus bloques, en orden, uno por línea.

    De una fila de tabla con encabezado llegan sus pares (`texto_extraccion`), no el literal.
    """
    contenido = "\n".join(textos)
    return PeticionModelo(
        prompt_id=PROMPT_ID,
        version_prompt=VERSION_PROMPT,
        sistema=sistema,
        mensajes=[Mensaje(rol="user", contenido=f"Página {pagina}:\n<pagina>\n{contenido}\n</pagina>")],
        esquema=SalidaExtraccion,
        parametros=dict(PARAMETROS),
    )
