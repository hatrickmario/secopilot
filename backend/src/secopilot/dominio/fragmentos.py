"""Fragmentos indexables de un documento y sus reglas de búsqueda (ADR-003 §2.2, ADR-008 §3.4). Reglas puras, sin E/S.

El troceado es parent-child: el padre es la página y los hijos son grupos de líneas consecutivas de hasta
`TAMANO_MAX_HIJO` caracteres, sin solape; cada fila de tabla es un hijo. Solo se indexan los hijos.
La rama léxica usa términos en minúsculas y sin tildes; su id es un hash estable de 32 bits (el índice disperso de Qdrant).
"""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar
from uuid import UUID, uuid5

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import TipoPropietario

CAUSA_DOCUMENTO_RETIRADO = "indexacion:documento_retirado"
TAMANO_MAX_HIJO = 800
NIVEL_HIJO = "hijo"
BM25_K1 = 1.5
BM25_B = 0.75

_PALABRAS = re.compile(r"\w+")


@dataclass(frozen=True)
class Fragmento:
    """Un hijo del troceado: es lo que se indexa. `orden` es su posición entre los hijos de la página, desde 0."""

    id: UUID
    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    documento_id: UUID
    pagina: int
    orden: int
    texto: str

    @property
    def padre_id(self) -> str:
        """El padre es la página del documento."""
        return f"{self.documento_id}:{self.pagina}"

    @property
    def payload(self) -> dict[str, Any]:
        """El payload del índice (ADR-008 §3.4): el filtro por `owner_id` se hace sobre él."""
        return {
            "owner_id": str(self.owner_id),
            "owner_type": self.tipo_propietario.value,
            "documento_id": str(self.documento_id),
            "pagina": self.pagina,
            "level": NIVEL_HIJO,
            "padre_id": self.padre_id,
            "texto": self.texto,
        }


@dataclass(frozen=True)
class Hit:
    """Un resultado de búsqueda: el identificador del fragmento, su puntuación en esa rama y su payload."""

    id: str
    puntuacion: float
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResultadoBusqueda:
    """Las dos ramas de ADR-003, cada una por puntuación descendente y sin fusionar (la fusión es de S1-11b)."""

    densa: list[Hit]
    lexica: list[Hit]


@dataclass(frozen=True)
class ResultadoIndexacion:
    """El resultado de la etapa `indexacion`: lo escribe `cerrar` junto con el estado del trabajo (ADR-008 §3.7)."""

    causa_retirado: ClassVar[str] = CAUSA_DOCUMENTO_RETIRADO

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    fragmentos: int


def _partir(linea: str) -> list[str]:
    """Una línea de más de `TAMANO_MAX_HIJO` (y por tanto con palabras) se corta en palabras; una palabra más larga se corta por caracteres."""
    partes: list[str] = []
    actual = ""
    for palabra in linea.split():
        while len(palabra) > TAMANO_MAX_HIJO:
            if actual:
                partes.append(actual)
                actual = ""
            partes.append(palabra[:TAMANO_MAX_HIJO])
            palabra = palabra[TAMANO_MAX_HIJO:]
        if actual and len(actual) + 1 + len(palabra) > TAMANO_MAX_HIJO:
            partes.append(actual)
            actual = palabra
        else:
            actual = f"{actual} {palabra}" if actual else palabra
    partes.append(actual)  # nunca vacío: la línea tiene más de `TAMANO_MAX_HIJO` caracteres
    return partes


def _es_de_tabla(bloque: Bloque) -> bool:
    return bloque.tipo is TipoBloque.encabezado and bloque.localizador.endswith((", encabezado", ", título"))


def _hijos_de_pagina(bloques: Iterable[Bloque]) -> list[str]:
    """Los textos de los hijos de una página: filas de tabla sueltas y grupos de líneas hasta el tamaño máximo.

    El encabezado de una tabla de PDF va suelto, como antes de normalizar, cuando era una fila más.
    """
    hijos: list[str] = []
    grupo: list[str] = []
    tamano = 0

    def cerrar_grupo() -> None:
        nonlocal tamano
        if grupo:
            hijos.append("\n".join(grupo))
            grupo.clear()
        tamano = 0

    for bloque in bloques:
        texto = bloque.texto.strip()
        if not texto:
            continue
        if bloque.tipo is TipoBloque.fila_tabla or _es_de_tabla(bloque):
            cerrar_grupo()
            hijos.append(texto)
            continue
        for linea in _partir(texto) if len(texto) > TAMANO_MAX_HIJO else [texto]:
            if grupo and tamano + 1 + len(linea) > TAMANO_MAX_HIJO:
                cerrar_grupo()
            tamano += len(linea) + (1 if grupo else 0)
            grupo.append(linea)
    cerrar_grupo()
    return hijos


def trocear(bloques: Sequence[Bloque], *, tipo_propietario: TipoPropietario, owner_id: OwnerId) -> list[Fragmento]:
    """Los hijos de un documento a partir de sus bloques; una página sin texto no da ninguno.

    El id de cada hijo es `uuid5(documento_id, "<owner_id>:<pagina>:<orden>")`: indexar dos veces lo mismo escribe los
    mismos puntos, y el de un propietario nunca pisa el de otro (FR-27).
    """
    paginas: dict[tuple[UUID, int], list[Bloque]] = {}
    for bloque in sorted(bloques, key=lambda b: (str(b.documento_id), b.pagina, b.orden)):
        paginas.setdefault((bloque.documento_id, bloque.pagina), []).append(bloque)
    return [
        Fragmento(
            id=uuid5(documento_id, f"{owner_id}:{pagina}:{orden}"),
            tipo_propietario=tipo_propietario,
            owner_id=owner_id,
            documento_id=documento_id,
            pagina=pagina,
            orden=orden,
            texto=texto,
        )
        for (documento_id, pagina), delPagina in paginas.items()
        for orden, texto in enumerate(_hijos_de_pagina(delPagina))
    ]


def terminos(texto: str) -> list[str]:
    """Las palabras del texto en minúsculas y sin tildes ni diéresis (`ñ` cuenta como `n`)."""
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return _PALABRAS.findall("".join(c for c in descompuesto if not unicodedata.combining(c)))


def id_de_termino(termino: str) -> int:
    """El id de 32 bits del término en el vector disperso: un hash estable entre procesos."""
    return int.from_bytes(hashlib.blake2b(termino.encode(), digest_size=4).digest(), "big")


def vector_disperso(texto: str) -> dict[int, float]:
    """`{id de término: veces que aparece}`; Qdrant aplica el IDF (`modifier: idf`) al consultar."""
    cuentas: Counter[int] = Counter(id_de_termino(t) for t in terminos(texto))
    return {indice: float(veces) for indice, veces in sorted(cuentas.items())}


def puntuar_bm25(consulta: str, textos: Sequence[str]) -> list[float]:
    """La puntuación BM25 de cada texto frente a la consulta, en el orden de `textos` (0 si no comparte términos)."""
    documentos = [Counter(terminos(texto)) for texto in textos]
    if not documentos:
        return []
    longitudes = [sum(d.values()) for d in documentos]
    media = max(sum(longitudes) / len(documentos), 1.0)
    puntos = [0.0] * len(documentos)
    for termino in set(terminos(consulta)):
        con_termino = sum(1 for d in documentos if termino in d)
        if con_termino == 0:
            continue
        idf = math.log(1 + (len(documentos) - con_termino + 0.5) / (con_termino + 0.5))
        for i, documento in enumerate(documentos):
            frecuencia = documento.get(termino, 0)
            if frecuencia:
                normal = frecuencia + BM25_K1 * (1 - BM25_B + BM25_B * longitudes[i] / media)
                puntos[i] += idf * frecuencia * (BM25_K1 + 1) / normal
    return puntos
