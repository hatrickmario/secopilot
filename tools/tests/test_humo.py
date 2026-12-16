# ruff: noqa: S101, D103
"""Pruebas de `tools/humo.py`: de dónde saca el PDF SINT- de la prueba de humo."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import humo


def _fabrica_falsa(monkeypatch: pytest.MonkeyPatch, **funciones: object) -> None:
    """Registra en `sys.modules` un `tests.fabricas.pdf` falso con las funciones dadas."""
    for nombre in ("tests", "tests.fabricas"):
        monkeypatch.setitem(sys.modules, nombre, types.ModuleType(nombre))
    modulo = types.ModuleType("tests.fabricas.pdf")
    for nombre, funcion in funciones.items():
        setattr(modulo, nombre, funcion)
    monkeypatch.setitem(sys.modules, "tests.fabricas.pdf", modulo)


def test_pliego_sint_devuelve_el_pdf_de_pliego_sint_s1(monkeypatch: pytest.MonkeyPatch) -> None:
    _fabrica_falsa(monkeypatch, pliego_sint_s1=lambda: bytearray(b"%PDF-1.4 SINT"))

    assert humo._pliego_sint() == b"%PDF-1.4 SINT"


def test_pliego_sint_falla_si_la_fabrica_aun_no_tiene_pliego_sint_s1(monkeypatch: pytest.MonkeyPatch) -> None:
    # Antes de S1-06 la fábrica solo tiene `pliego_sint`: el humo debe fallar con ruido, no seguir sin PDF.
    _fabrica_falsa(monkeypatch, pliego_sint=lambda: b"%PDF")

    with pytest.raises(AttributeError, match="pliego_sint_s1"):
        humo._pliego_sint()
