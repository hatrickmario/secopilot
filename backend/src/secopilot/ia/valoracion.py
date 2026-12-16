"""Prompt y esquema de la valoración de un requisito con sus evidencias (FR-13, FR-14), en `prompts/valoracion/`."""

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from secopilot.ia.modelo import Mensaje, PeticionModelo

PROMPT_ID = "valoracion"
VERSION_PROMPT = "v1"
# Cambiarlos, como cambiar el prompt o el esquema, invalida las grabaciones (ADR-008 §3.11).
PARAMETROS = {"max_tokens": 4000, "esfuerzo": "medium"}


class CitaPropuesta(BaseModel):
    """Un texto copiado de una de las evidencias de la petición."""

    fragmento_id: str
    texto: str


class SubcondicionPropuesta(BaseModel):
    """Un juicio sobre una parte del requisito."""

    nombre: Literal["objeto_relacionado"]
    resultado: Literal["relacionado", "no_relacionado", "indeterminado"]
    explicacion: str
    cita: CitaPropuesta | None


class SalidaValoracion(BaseModel):
    """Lo que propone el modelo. El estado que se guarda lo decide el código (`dominio.cumplimiento.estado_final`)."""

    estado_propuesto: Literal["cumple", "no_cumple", "insuficiente", "incierto"]
    explicacion: str
    cita_requisito: str
    cita_evidencia: CitaPropuesta | None
    confianza: float = Field(ge=0, le=1)
    subcondiciones: list[SubcondicionPropuesta]


def etiqueta(posicion: int) -> str:
    """El `fragmento_id` de la evidencia en esa posición, desde 0: no depende de la carga, para que la grabación valga."""
    return f"E{posicion + 1}"


def cargar_sistema(directorio_prompts: Path) -> str:
    """El prompt de sistema de la versión vigente."""
    ruta = directorio_prompts / PROMPT_ID / VERSION_PROMPT / "sistema.md"
    return ruta.read_text(encoding="utf-8").strip()


def peticion_de_valoracion(
    sistema: str,
    *,
    texto_literal: str,
    categoria: str,
    fragmento_citado: str,
    evidencias: Sequence[tuple[int, str]],
) -> PeticionModelo:
    """La petición de un requisito, con su contexto en el pliego y las evidencias (página y texto) ya ordenadas."""
    bloques = "\n".join(
        f'<evidencia id="{etiqueta(i)}" pagina="{pagina}">{texto}</evidencia>'
        for i, (pagina, texto) in enumerate(evidencias)
    )
    contenido = (
        f"<requisito>\ntexto_literal: {texto_literal}\ncategoria: {categoria}\n</requisito>\n"
        f"<proceso>\n{fragmento_citado}\n</proceso>\n<evidencias>\n{bloques}\n</evidencias>"
    )
    return PeticionModelo(
        prompt_id=PROMPT_ID,
        version_prompt=VERSION_PROMPT,
        sistema=sistema,
        mensajes=[Mensaje(rol="user", contenido=contenido)],
        esquema=SalidaValoracion,
        parametros=dict(PARAMETROS),
    )
