"""Aceptación de la salud pública del API (EBI-122, change `salud`).

Sin `@pytest.mark.fr`: la salud no corresponde a ningún FR del PRD (design.md del change).
"""

import warnings
from typing import Any

import pytest

RUTA = "/api/v1/salud"


def _importar_fastapi() -> None:
    """Importa FastAPI ignorando solo el aviso de obsolescencia que él mismo provoca.

    FastAPI 0.165.1 importa `opentelemetry._logs`, obsoleto desde opentelemetry 1.46, y `pytest.ini`
    convierte todo aviso en error. El filtro no alcanza a ningún otro aviso.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"The opentelemetry\._logs module is deprecated",
            category=DeprecationWarning,
        )
        import fastapi.testclient  # noqa: F401


def _crear_app() -> Any:
    """Importa la fábrica dentro de la prueba para que su ausencia sea un fallo y no un error de colección."""
    _importar_fastapi()
    try:
        from secopilot.api.app import crear_app
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.api.app.crear_app`: {error}")
    return crear_app()


def _cliente() -> Any:
    app = _crear_app()
    from fastapi.testclient import TestClient

    return TestClient(app)


def _resolver(documento: dict[str, Any], esquema: dict[str, Any]) -> dict[str, Any]:
    """Sigue los `$ref` locales del OpenAPI; el nombre del componente no forma parte del contrato."""
    while "$ref" in esquema:
        nodo: Any = documento
        for parte in esquema["$ref"].removeprefix("#/").split("/"):
            nodo = nodo[parte]
        esquema = nodo
    return esquema


@pytest.mark.scenario("salud:salud-sin-sesion")
def test_salud_sin_sesion() -> None:
    respuesta = _cliente().get(RUTA)

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].split(";")[0] == "application/json"
    assert respuesta.json() == {"estado": "ok"}


@pytest.mark.scenario("salud:salud-solo-admite-get")
def test_salud_solo_admite_get() -> None:
    respuesta = _cliente().post(RUTA)

    assert respuesta.status_code == 405


@pytest.mark.scenario("salud:salud-declarada-en-el-openapi")
def test_salud_en_el_openapi() -> None:
    documento = _crear_app().openapi()

    rutas = documento.get("paths", {})
    assert RUTA in rutas
    assert "get" in rutas[RUTA]
    operacion = rutas[RUTA]["get"]

    assert operacion.get("summary")
    assert operacion.get("x-perfil") == "publico"
    contenido = operacion["responses"]["200"]["content"]["application/json"]
    esquema = _resolver(documento, contenido["schema"])
    assert "estado" in esquema.get("properties", {})


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:salud-con-sesion-cerrada")
def test_salud_con_sesion_cerrada(cliente_admin: Any, nuevo_cliente: Any) -> None:
    valor = cliente_admin.cookies["secopilot_sesion"]
    assert cliente_admin.delete("/api/v1/sesion").status_code == 204

    anonimo = nuevo_cliente()
    anonimo.headers["Cookie"] = f"secopilot_sesion={valor}"
    respuesta = anonimo.get(RUTA)

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}
