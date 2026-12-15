"""Unitarias de la fábrica de la aplicación (ADR-008 §3.5)."""

import warnings
from typing import Any

from secopilot.servicios.contenedor import Contenedor


def test_crear_app_publica_el_openapi_bajo_el_prefijo_de_la_api() -> None:
    # FastAPI importa `opentelemetry._logs`, obsoleto, y `pytest.ini` convierte el aviso en error.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from secopilot.api.app import crear_app

    assert crear_app().openapi_url == "/api/v1/openapi.json"


class _FuenteQueSeCierra:
    def __init__(self) -> None:
        self.cierres = 0

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        return []

    def close(self) -> None:
        self.cierres += 1


def test_al_apagar_la_app_se_cierra_el_cliente_de_secop() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    fuente = _FuenteQueSeCierra()

    with TestClient(crear_app(Contenedor.en_memoria(cliente_secop=fuente))) as cliente:
        assert fuente.cierres == 0
        assert cliente.get("/api/v1/openapi.json").status_code == 200

    assert fuente.cierres == 1


def test_el_contenedor_cierra_un_cliente_que_no_tiene_close() -> None:
    class _SinClose:
        def buscar(self, codigo: str) -> list[dict[str, Any]]:
            return []

    Contenedor.en_memoria(cliente_secop=_SinClose()).cerrar()
