"""Unitarias de la fábrica de la aplicación (ADR-008 §3.5)."""

import warnings


def test_crear_app_publica_el_openapi_bajo_el_prefijo_de_la_api() -> None:
    # FastAPI importa `opentelemetry._logs`, obsoleto, y `pytest.ini` convierte el aviso en error.
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning
        )
        from secopilot.api.app import crear_app

    assert crear_app().openapi_url == "/api/v1/openapi.json"
