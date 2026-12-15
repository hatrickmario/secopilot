"""Pruebas de eval/gold/composicion.py (S0-11)."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType

RUTA = Path(__file__).resolve().parents[3] / "eval" / "gold" / "composicion.py"


def _cargar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("composicion_gold", RUTA)
    assert spec is not None
    assert spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


c = _cargar()


def test_la_lista_elegida_cumple() -> None:
    fallos, _ = c.comprobar(c.PROCESOS, c.PERFILES)
    assert fallos == []
    assert c.main() == 0


def test_sin_escaneado_falla() -> None:
    procesos = tuple(replace(p, escaneado=False) for p in c.PROCESOS)
    fallos, _ = c.comprobar(procesos, c.PERFILES)
    assert any("escaneado" in f for f in fallos)


def test_minima_cuantia_falla() -> None:
    procesos = (replace(c.PROCESOS[0], modalidad="minima_cuantia"), *c.PROCESOS[1:])
    fallos, _ = c.comprobar(procesos, c.PERFILES)
    assert any("modalidad" in f for f in fallos)


def test_telecomunicaciones_falla_y_sin_comprobar_avisa() -> None:
    procesos = (replace(c.PROCESOS[0], telecomunicaciones=True), *c.PROCESOS[1:])
    fallos, avisos = c.comprobar(procesos, c.PERFILES)
    assert any("telecomunicaciones" in f for f in fallos)
    sin_comprobar = (replace(c.PROCESOS[0], telecomunicaciones=None), *c.PROCESOS[1:])
    _, avisos = c.comprobar(sin_comprobar, c.PERFILES)
    assert any("telecomunicaciones" in a for a in avisos)


def test_un_perfil_en_las_dos_particiones_falla() -> None:
    perfiles = (*c.PERFILES, replace(c.PERFILES[0], particion="test"))
    fallos, _ = c.comprobar(c.PROCESOS, perfiles)
    assert any("regla 5" in f for f in fallos)


def test_menos_de_dos_con_proyecto_y_definitivo_falla() -> None:
    procesos = tuple(replace(p, proyecto_y_definitivo=False) for p in c.PROCESOS)
    fallos, _ = c.comprobar(procesos, c.PERFILES)
    assert any("proyecto y definitivo" in f for f in fallos)
