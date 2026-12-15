"""G4: el OpenAPI versionado es el generado y describe cada operación (ADR-008 §5.2)."""

import json
import warnings
from typing import Any

from tests.rutas import BACKEND

PERFILES = {"publico", "cualquiera", "administracion", "empresa"}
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


def _respuesta_exitosa_incompleta(operacion: dict[str, Any]) -> bool:
    """Toda operación tiene una respuesta 2xx; salvo la 204, con el esquema JSON del cuerpo."""
    exitosas = {codigo: r for codigo, r in operacion["responses"].items() if codigo.startswith("2")}
    return not exitosas or any(
        codigo != "204" and not r.get("content", {}).get("application/json", {}).get("schema")
        for codigo, r in exitosas.items()
    )


def test_cada_operacion_tiene_summary_y_esquema_de_su_respuesta_exitosa() -> None:
    operaciones = _operaciones()
    assert operaciones

    incompletas = [
        nombre
        for nombre, operacion in operaciones
        if not operacion.get("summary") or _respuesta_exitosa_incompleta(operacion)
    ]

    assert incompletas == []


def test_toda_operacion_declara_su_perfil_y_las_que_no_son_publicas_el_401_y_el_403() -> None:
    sin_perfil = []
    sin_errores = []
    for nombre, operacion in _operaciones():
        perfil = operacion.get("x-perfil")
        if perfil not in PERFILES:
            sin_perfil.append(nombre)
        elif perfil != "publico" and not {"401", "403"} <= set(operacion["responses"]):
            sin_errores.append(nombre)

    assert sin_perfil == []
    assert sin_errores == []


def test_las_respuestas_de_error_son_problem_json_con_problema() -> None:
    """Toda respuesta 4xx declarada es `application/problem+json` con `Problema` (RFC 9457; ADR-008 §3.5)."""
    referencia = {"$ref": "#/components/schemas/Problema"}
    mal = [
        f"{nombre} {codigo}"
        for nombre, operacion in _operaciones()
        for codigo, respuesta in operacion["responses"].items()
        if codigo.startswith("4") and respuesta.get("content") != {"application/problem+json": {"schema": referencia}}
    ]

    assert mal == []
    esquemas = _generado()["components"]["schemas"]
    assert "Problema" in esquemas
    assert {"HTTPValidationError", "ValidationError"}.isdisjoint(esquemas)
