"""Unitaria de la salud del API (ADR-008 §3.5)."""

from secopilot.api.app import crear_app


def test_la_salud_declara_el_perfil_publico_en_el_openapi() -> None:
    assert crear_app().openapi()["paths"]["/api/v1/salud"]["get"]["x-perfil"] == "publico"
