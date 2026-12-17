"""Prompt y esquema de la validación de requisitos por agente (FR-30), versionados en `prompts/validacion/`."""

import re
from pathlib import Path

from pydantic import BaseModel

from secopilot.ia.modelo import Mensaje, PeticionModelo

PROMPT_ID = "validacion"
VERSION_PROMPT = "v1"
# Cambiarlos, como cambiar el prompt o el esquema, invalida las grabaciones (ADR-008 §3.11).
PARAMETROS = {"max_tokens": 4000, "esfuerzo": "medium"}
# Las etiquetas que separan los datos en la petición, como podrían venir escritas en un documento.
_ETIQUETA = re.compile(r"<(\s*/?\s*(?:propuesta|fragmento)\b[^<>]*)>", re.IGNORECASE)


class SalidaValidacion(BaseModel):
    """Si la fuente respalda la propuesta, y por qué."""

    respalda: bool
    motivo: str


def cargar_sistema(directorio_prompts: Path) -> str:
    """El prompt de sistema de la versión vigente."""
    ruta = directorio_prompts / PROMPT_ID / VERSION_PROMPT / "sistema.md"
    return ruta.read_text(encoding="utf-8").strip()


def _sin_etiquetas(texto: str) -> str:
    """El texto del documento con esas etiquetas entre corchetes, para que no pueda salirse de su bloque de datos."""
    return _ETIQUETA.sub(r"[\1]", texto)


def peticion_de_requisito(
    sistema: str, *, texto_literal: str, tipo: str, categoria: str, pagina: int, fragmento_citado: str
) -> PeticionModelo:
    """La petición de una propuesta, con el fragmento del documento donde está su cita."""
    contenido = (
        f"<propuesta>\ntexto_literal: {_sin_etiquetas(texto_literal)}\ntipo: {tipo}\ncategoria: {categoria}\npagina: {pagina}\n"
        f"</propuesta>\n<fragmento>\n{_sin_etiquetas(fragmento_citado)}\n</fragmento>"
    )
    return PeticionModelo(
        prompt_id=PROMPT_ID,
        version_prompt=VERSION_PROMPT,
        sistema=sistema,
        mensajes=[Mensaje(rol="user", contenido=contenido)],
        esquema=SalidaValidacion,
        parametros=dict(PARAMETROS),
    )
