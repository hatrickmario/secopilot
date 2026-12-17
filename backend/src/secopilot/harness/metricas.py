"""Métricas del harness. Puras. `None` cuando el denominador es 0 (no se puede medir, que no es lo mismo que 0)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from secopilot.harness.emparejamiento import Par


def razon(numerador: int, denominador: int) -> float | None:
    return numerador / denominador if denominador else None


def precision(emparejados: int, propuestas: int) -> float | None:
    return razon(emparejados, propuestas)


def recall(emparejados: int, anotados: int) -> float | None:
    return razon(emparejados, anotados)


def exactitud(pares: Sequence[Par], campo: Literal["tipo", "categoria"]) -> float | None:
    """Proporción de pares cuyo `tipo` o `categoria` es el mismo en la propuesta y en el anotado."""
    iguales = sum(getattr(p.extraido, campo) == getattr(p.anotado, campo) for p in pares)
    return razon(iguales, len(pares))


@dataclass(frozen=True)
class Coincidencia:
    """Propuestas emparejadas entre ejecuciones y cuántas de ellas coinciden en tipo y categoría."""

    emparejadas: int
    coinciden: int

    @property
    def proporcion(self) -> float | None:
        return razon(self.coinciden, self.emparejadas)


def coincidencia(pares: Sequence[Par]) -> Coincidencia:
    coinciden = sum(p.extraido.tipo == p.anotado.tipo and p.extraido.categoria == p.anotado.categoria for p in pares)
    return Coincidencia(emparejadas=len(pares), coinciden=coinciden)
