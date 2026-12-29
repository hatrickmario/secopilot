"""Prompt y esquema de la clasificación de documentos (FR-06), versionados en `prompts/clasificacion/`."""

import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from secopilot.dominio.documentos import RolDocumento, VersionDocumento
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.ia.modelo import Mensaje, PeticionModelo

PROMPT_ID = "clasificacion"
VERSION_PROMPT = "v1"
# Cambiarlos, como cambiar el prompt o el esquema, invalida las grabaciones (ADR-008 §3.11).
PARAMETROS = {"max_tokens": 4000, "esfuerzo": "medium"}
MAX_CARACTERES = 6000  # del texto del documento; el nombre no cuenta
# Las etiquetas que separan los datos en la petición, como podrían venir escritas en un nombre o en un documento.
_ETIQUETA = re.compile(r"<(\s*/?\s*(?:nombre_archivo|texto)\b[^<>]*)>", re.IGNORECASE)
_LETRA_O_CIFRA = re.compile(r"[^\W_]")


class SalidaClasificacion(BaseModel):
    """Lo que devuelve el modelo para un documento; `rol` nulo es que no basta la información."""

    rol: RolDocumento | None
    version: VersionDocumento | None
    categorias: list[CategoriaRequisito]
    motivo: str


def cargar_sistema(directorio_prompts: Path) -> str:
    """El prompt de sistema de la versión vigente."""
    ruta = directorio_prompts / PROMPT_ID / VERSION_PROMPT / "sistema.md"
    return ruta.read_text(encoding="utf-8").strip()


def _sin_etiquetas(texto: str) -> str:
    """El texto con esas etiquetas entre corchetes, para que no pueda salirse de su bloque de datos."""
    return _ETIQUETA.sub(r"[\1]", texto)


def _recortar(textos: Sequence[str]) -> list[str]:
    """Los bloques que caben en `MAX_CARACTERES`, en orden y enteros; el primero, truncado si él solo no cabe.

    Los que no tienen ni una letra ni una cifra (los casi vacíos de un HTML) no cuentan.
    """
    lineas: list[str] = []
    largo = -1  # el primer bloque no lleva salto de línea delante
    for texto in textos:
        linea = " ".join(texto.split())
        if not _LETRA_O_CIFRA.search(linea):
            continue
        largo += len(linea) + 1
        if largo > MAX_CARACTERES:
            return lineas or [linea[:MAX_CARACTERES]]
        lineas.append(linea)
    return lineas


def peticion_de_clasificacion(sistema: str, nombre: str, textos: Sequence[str]) -> PeticionModelo:
    """La petición de un documento: su nombre y el texto de sus primeros bloques; sin texto, solo el nombre."""
    archivo = _sin_etiquetas(" ".join(nombre.splitlines()))
    contenido = f"<nombre_archivo>\n{archivo}\n</nombre_archivo>"
    if lineas := _recortar(textos):
        texto = _sin_etiquetas("\n".join(lineas))  # ya unido: una etiqueta puede ir partida entre dos bloques
        contenido += f"\n<texto>\n{texto}\n</texto>"
    return PeticionModelo(
        prompt_id=PROMPT_ID,
        version_prompt=VERSION_PROMPT,
        sistema=sistema,
        mensajes=[Mensaje(rol="user", contenido=contenido)],
        esquema=SalidaClasificacion,
        parametros=dict(PARAMETROS),
    )
