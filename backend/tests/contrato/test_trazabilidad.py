"""G4: cada FR Must de `requisitos.yaml` tiene una prueba `@pytest.mark.fr` (ADR-008 §5.2).

Mientras `trazabilidad_bloqueante` sea false, la prueba avisa sin fallar de los FR sin prueba.
"""

import ast
import warnings
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.rutas import ACEPTACION, REQUISITOS


def _es_marcador_fr(nodo: ast.Call) -> bool:
    funcion = nodo.func
    return (
        isinstance(funcion, ast.Attribute)
        and funcion.attr == "fr"
        and isinstance(funcion.value, ast.Attribute)
        and funcion.value.attr == "mark"
    )


def fr_con_prueba(carpeta: Path) -> set[str]:
    """Devuelve los FR que aparecen en algún `@pytest.mark.fr("FR-NN")` de la carpeta."""
    encontrados: set[str] = set()
    for archivo in carpeta.rglob("*.py"):
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Call) and _es_marcador_fr(nodo):
                for argumento in nodo.args:
                    if isinstance(argumento, ast.Constant) and isinstance(argumento.value, str):
                        encontrados.add(argumento.value)
    return encontrados


def test_detecta_el_marcador_fr(tmp_path: Path) -> None:
    (tmp_path / "test_x.py").write_text('import pytest\n\n@pytest.mark.fr("FR-07")\ndef test_x(): ...\n')

    assert fr_con_prueba(tmp_path) == {"FR-07"}


@pytest.mark.filterwarnings("default:Trazabilidad")
def test_cada_fr_must_tiene_prueba_de_aceptacion() -> None:
    datos: dict[str, Any] = yaml.safe_load(REQUISITOS.read_text(encoding="utf-8"))
    must = [r["id"] for r in datos["requisitos"] if r["prioridad"] == "Must"]
    con_prueba = fr_con_prueba(ACEPTACION)
    sin_prueba = [fr for fr in must if fr not in con_prueba]

    if datos["trazabilidad_bloqueante"]:
        assert not sin_prueba, f"FR Must sin prueba de aceptación: {', '.join(sin_prueba)}"
    elif sin_prueba:
        warnings.warn(
            f"Trazabilidad (no bloqueante): {len(sin_prueba)} de {len(must)} FR Must sin prueba: {', '.join(sin_prueba)}",
            UserWarning,
            stacklevel=1,
        )
