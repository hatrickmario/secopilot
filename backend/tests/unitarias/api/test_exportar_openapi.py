"""Unitarias de la exportación del OpenAPI (design.md del change `salud`)."""

import json
import warnings
from pathlib import Path

import pytest

from tests.rutas import BACKEND


def test_exportar_escribe_el_openapi_con_formato_estable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from secopilot.api import exportar_openapi
        from secopilot.api.app import crear_app

    assert exportar_openapi.DESTINO == BACKEND / "openapi.json"

    destino = tmp_path / "openapi.json"
    monkeypatch.setattr(exportar_openapi, "DESTINO", destino)
    exportar_openapi.main()

    esperado = json.dumps(crear_app().openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert destino.read_bytes() == esperado.encode()
