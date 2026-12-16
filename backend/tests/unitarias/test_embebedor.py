"""`secopilot.ia.embebedor`: el determinista y el contrato de bge-m3 sin cargar el modelo (EBI-131, tarea 1.2)."""

import math
import sys
import threading
import time
from types import ModuleType
from typing import Any

import pytest

from secopilot.ia.embebedor import DIMENSION, Embebedor, EmbebedorBgeM3, EmbebedorDeterminista


def test_el_determinista_da_1024_dimensiones_y_es_estable() -> None:
    embebedor = EmbebedorDeterminista()
    primero, segundo = embebedor.embeber(["software", "software"])
    assert embebedor.dimension == DIMENSION == 1024
    assert len(primero) == 1024
    assert primero == segundo


def test_el_determinista_distingue_textos_y_normaliza() -> None:
    a, b = EmbebedorDeterminista().embeber(["uno", "dos"])
    assert a != b
    assert math.isclose(math.sqrt(sum(c * c for c in a)), 1.0)


def test_el_determinista_sin_textos_no_devuelve_nada() -> None:
    assert EmbebedorDeterminista().embeber([]) == []


def test_las_dos_implementaciones_cumplen_el_protocolo() -> None:
    implementaciones: list[Embebedor] = [EmbebedorDeterminista(), EmbebedorBgeM3()]
    assert all(e.dimension == 1024 for e in implementaciones)


def test_bge_m3_sin_el_extra_falla_con_un_mensaje_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)  # `import` lanza ImportError
    with pytest.raises(RuntimeError, match="uv sync --extra modelos"):
        EmbebedorBgeM3().embeber(["x"])


def test_bge_m3_carga_el_modelo_una_vez_y_devuelve_floats(monkeypatch: pytest.MonkeyPatch) -> None:
    cargas: list[str] = []

    class ModeloFalso:
        def __init__(self, nombre: str) -> None:
            cargas.append(nombre)

        def encode(self, textos: list[str], **opciones: Any) -> list[tuple[float, ...]]:
            assert opciones == {"normalize_embeddings": True}
            return [(1.0, 0.0)] * len(textos)

    falso = ModuleType("sentence_transformers")
    falso.SentenceTransformer = ModeloFalso  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", falso)
    embebedor = EmbebedorBgeM3("modelo/falso")
    assert embebedor.embeber([]) == []
    assert cargas == []  # sin textos no se carga nada
    assert embebedor.embeber(["a", "b"]) == [[1.0, 0.0], [1.0, 0.0]]
    embebedor.embeber(["c"])
    assert cargas == ["modelo/falso"]


def test_bge_m3_con_varios_hilos_construye_el_modelo_una_sola_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    cargas: list[str] = []
    todos_listos = threading.Barrier(8)

    class ModeloLento:
        def __init__(self, nombre: str) -> None:
            time.sleep(0.05)  # ensancha la ventana de la carrera
            cargas.append(nombre)

        def encode(self, textos: list[str], **opciones: Any) -> list[tuple[float, ...]]:
            return [(1.0, 0.0)] * len(textos)

    falso = ModuleType("sentence_transformers")
    falso.SentenceTransformer = ModeloLento  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", falso)
    embebedor = EmbebedorBgeM3("modelo/falso")

    def usar() -> None:
        todos_listos.wait()
        embebedor.embeber(["a"])

    hilos = [threading.Thread(target=usar) for _ in range(8)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert cargas == ["modelo/falso"]
