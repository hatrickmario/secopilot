"""G4: el OpenAPI versionado es el generado y describe cada operación (ADR-008 §5.2)."""

import json
import warnings
from typing import Any

from tests.rutas import BACKEND

METODOS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def _generado() -> dict[str, Any]:
    # FastAPI importa `opentelemetry._logs`, obsoleto, y `pytest.ini` convierte el aviso en error.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from secopilot.api.app import crear_app

    return crear_app().openapi()


def _operaciones() -> list[tuple[str, dict[str, Any]]]:
    return [
        (f"{metodo.upper()} {ruta}", operacion)
        for ruta, elemento in _generado()["paths"].items()
        for metodo, operacion in elemento.items()
        if metodo in METODOS
    ]


def test_el_openapi_versionado_es_el_generado() -> None:
    texto = json.dumps(_generado(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    assert (BACKEND / "openapi.json").read_bytes() == texto.encode(), (
        "regenera con `uv run python -m secopilot.api.exportar_openapi`"
    )


def test_cada_operacion_tiene_summary_y_esquema_del_200() -> None:
    operaciones = _operaciones()
    assert operaciones

    incompletas = [
        nombre
        for nombre, operacion in operaciones
        if not operacion.get("summary")
        or not operacion["responses"].get("200", {}).get("content", {}).get("application/json", {}).get("schema")
    ]

    assert incompletas == []
