"""Emparejamiento de propuestas con requisitos anotados (PRD §7.2). Puro: sin E/S.

Dos elementos son candidatos si están en la misma página y el solape pasa de `UMBRAL`. El emparejamiento es uno a uno,
de mayor a menor solape; a igualdad gana la propuesta que aparece antes en la página.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

UMBRAL = 0.5


@dataclass(frozen=True)
class Elemento:
    """Una propuesta o un requisito anotado. `orden` es su posición en la página y desempata."""

    id: str
    pagina: int
    texto: str
    orden: int = 0
    tipo: str | None = None
    categoria: str | None = None


@dataclass(frozen=True)
class Par:
    extraido: Elemento
    anotado: Elemento
    solape: float


@dataclass(frozen=True)
class Emparejamiento:
    pares: list[Par]
    sin_anotado: list[Elemento]
    sin_propuesta: list[Elemento]


def _normalizar(texto: str) -> str:
    return " ".join(texto.lower().split())


def solape(extraido: str, anotado: str) -> float:
    """Longitud de la subcadena común más larga, dividida por la del anotado, tras minúsculas y espacios normalizados."""
    a, b = _normalizar(extraido), _normalizar(anotado)
    if not b:
        return 0.0
    coincidencia = SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    return coincidencia.size / len(b)


def emparejar(extraidos: Sequence[Elemento], anotados: Sequence[Elemento]) -> Emparejamiento:
    """Empareja uno a uno de mayor a menor solape, con el umbral inclusive y la misma página obligatoria."""
    candidatos: list[tuple[float, int, int, int, int]] = []
    for i, extraido in enumerate(extraidos):
        for j, anotado in enumerate(anotados):
            if extraido.pagina != anotado.pagina:
                continue
            valor = solape(extraido.texto, anotado.texto)
            if valor >= UMBRAL:
                candidatos.append((-valor, extraido.orden, anotado.orden, i, j))
    pares: list[Par] = []
    usados_e: set[int] = set()
    usados_a: set[int] = set()
    for negativo, _, _, i, j in sorted(candidatos):
        if i in usados_e or j in usados_a:
            continue
        usados_e.add(i)
        usados_a.add(j)
        pares.append(Par(extraidos[i], anotados[j], -negativo))
    return Emparejamiento(
        pares=pares,
        sin_anotado=[e for i, e in enumerate(extraidos) if i not in usados_e],
        sin_propuesta=[a for j, a in enumerate(anotados) if j not in usados_a],
    )
