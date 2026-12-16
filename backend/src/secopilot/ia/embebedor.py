"""Embebedores de texto (ADR-003 §2.2 y ADR-008 §3.11).

`EmbebedorBgeM3` es el real (bge-m3, 1.024 dimensiones) y solo se usa en producción y en la evaluación. Las pruebas usan
`EmbebedorDeterminista`: un vector derivado de un hash del texto, sin modelo ni red.
"""

import hashlib
import importlib
import math
import struct
import threading
from typing import Any, Protocol

DIMENSION = 1024
MODELO_BGE_M3 = "BAAI/bge-m3"


class Embebedor(Protocol):
    """Convierte textos en vectores de `dimension` componentes."""

    dimension: int

    def embeber(self, textos: list[str]) -> list[list[float]]:
        """Un vector por texto, en el mismo orden."""
        ...


class EmbebedorDeterminista:
    """Vector unitario derivado del SHA-256 del texto: el mismo texto da siempre el mismo vector (ADR-008 §3.11)."""

    dimension = DIMENSION

    def embeber(self, textos: list[str]) -> list[list[float]]:
        return [self._vector(texto) for texto in textos]

    def _vector(self, texto: str) -> list[float]:
        # SHAKE-256 expande el hash a 4 bytes por componente; cada grupo es un entero sin signo mapeado a [-1, 1).
        crudo = hashlib.shake_256(texto.encode()).digest(4 * self.dimension)
        enteros = struct.unpack(f"<{self.dimension}I", crudo)
        componentes = [(valor / 2**31) - 1.0 for valor in enteros]
        norma = math.sqrt(sum(c * c for c in componentes))
        return [c / norma for c in componentes]


class EmbebedorBgeM3:
    """bge-m3 con sentence-transformers. El modelo se carga en la primera llamada a `embeber`, no al construir."""

    dimension = DIMENSION

    def __init__(self, nombre_modelo: str = MODELO_BGE_M3) -> None:
        self._nombre = nombre_modelo
        self._modelo: Any = None
        self._cerrojo = threading.Lock()  # varios hilos del worker pueden pedir el primer `embeber` a la vez

    def _cargar(self) -> Any:
        if self._modelo is None:
            with self._cerrojo:
                if self._modelo is None:  # doble comprobación: otro hilo pudo cargarlo mientras se esperaba
                    self._modelo = self._construir()
        return self._modelo

    def _construir(self) -> Any:
        try:
            sentence_transformers = importlib.import_module("sentence_transformers")
        except ImportError as error:
            raise RuntimeError(
                "EmbebedorBgeM3 necesita el extra `modelos` (sentence-transformers, torch y transformers): "
                "instálalo con `uv sync --extra modelos`"
            ) from error
        return sentence_transformers.SentenceTransformer(self._nombre)

    def embeber(self, textos: list[str]) -> list[list[float]]:
        if not textos:
            return []
        vectores = self._cargar().encode(textos, normalize_embeddings=True)
        return [[float(c) for c in vector] for vector in vectores]
