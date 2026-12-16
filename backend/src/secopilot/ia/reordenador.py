"""Reordenadores de fragmentos (ADR-003 §2.2 y ADR-008 §3.11).

`ReordenadorBge` es el real (bge-reranker-v2-m3) y solo se usa en producción y en la evaluación. Las pruebas usan
`ReordenadorDeterminista`: solapamiento de palabras, sin modelo ni red.
"""

import importlib
import threading
from collections.abc import Sequence
from typing import Any, Protocol

from secopilot.dominio.fragmentos import terminos
from secopilot.dominio.recuperacion import DECIMALES, FragmentoRecuperado

MODELO_BGE_RERANKER = "BAAI/bge-reranker-v2-m3"


class Reordenador(Protocol):
    """Ordena fragmentos por su relevancia para una consulta."""

    def reordenar(self, consulta: str, fragmentos: Sequence[FragmentoRecuperado]) -> list[FragmentoRecuperado]:
        """Todos los fragmentos, del más al menos relevante; a igual puntuación, en el orden en que llegaron."""
        ...


def _ordenar(fragmentos: Sequence[FragmentoRecuperado], puntuaciones: Sequence[float]) -> list[FragmentoRecuperado]:
    pares = sorted(
        zip(puntuaciones, fragmentos, strict=True), key=lambda par: -round(float(par[0]), DECIMALES)
    )  # estable: conserva el orden de llegada en los empates
    return [fragmento for _, fragmento in pares]


class ReordenadorDeterminista:
    """Parte de las palabras distintas de la consulta que aparecen en el fragmento."""

    def reordenar(self, consulta: str, fragmentos: Sequence[FragmentoRecuperado]) -> list[FragmentoRecuperado]:
        buscadas = set(terminos(consulta))
        puntuaciones = [len(buscadas & set(terminos(f.texto))) / max(len(buscadas), 1) for f in fragmentos]
        return _ordenar(fragmentos, puntuaciones)


class ReordenadorBge:
    """bge-reranker-v2-m3 con sentence-transformers. El modelo se carga en la primera llamada, no al construir."""

    def __init__(self, nombre_modelo: str = MODELO_BGE_RERANKER) -> None:
        self._nombre = nombre_modelo
        self._modelo: Any = None
        self._cerrojo = threading.Lock()  # varios hilos del worker pueden pedirlo a la vez

    def _cargar(self) -> Any:
        with self._cerrojo:
            if self._modelo is None:
                self._modelo = self._construir()
            return self._modelo

    def _construir(self) -> Any:
        try:
            sentence_transformers = importlib.import_module("sentence_transformers")
        except ImportError as error:
            raise RuntimeError(
                "ReordenadorBge necesita el extra `modelos` (sentence-transformers, torch y transformers): "
                "instálalo con `uv sync --extra modelos`"
            ) from error
        return sentence_transformers.CrossEncoder(self._nombre)

    def reordenar(self, consulta: str, fragmentos: Sequence[FragmentoRecuperado]) -> list[FragmentoRecuperado]:
        if not fragmentos:
            return []
        return _ordenar(fragmentos, self._cargar().predict([(consulta, f.texto) for f in fragmentos]))
