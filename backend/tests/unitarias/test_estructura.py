"""Prueba de ejemplo de G1: las capas de ADR-008 §3.15 existen y se importan sin E/S."""

import importlib

import pytest

CAPAS = [
    "api",
    "trabajos",
    "harness",
    "servicios",
    "contrato",
    "persistencia",
    "ia",
    "lectores",
    "dominio",
]


@pytest.mark.parametrize("capa", CAPAS)
def test_cada_capa_es_un_paquete_documentado(capa: str) -> None:
    modulo = importlib.import_module(f"secopilot.{capa}")

    assert modulo.__doc__, f"secopilot.{capa} no tiene docstring"
