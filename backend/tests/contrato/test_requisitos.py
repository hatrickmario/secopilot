"""G4: `requisitos.yaml` refleja los FR del PRD vigente (ADR-008 §5.2)."""

import re
from typing import Any

import yaml

from tests.rutas import PRD, REQUISITOS

PRIORIDADES = {"Must", "Should", "Could"}


def _cargar() -> dict[str, Any]:
    datos: dict[str, Any] = yaml.safe_load(REQUISITOS.read_text(encoding="utf-8"))
    return datos


def _ids_del_prd() -> list[str]:
    return re.findall(r"^\| (FR-\d{2}) \|", PRD.read_text(encoding="utf-8"), flags=re.MULTILINE)


def test_requisitos_tiene_los_fr_del_prd_sin_repetir() -> None:
    ids = [r["id"] for r in _cargar()["requisitos"]]

    assert len(ids) == len(set(ids))
    assert ids == _ids_del_prd()


def test_cada_requisito_tiene_prioridad_valida() -> None:
    for requisito in _cargar()["requisitos"]:
        assert requisito["prioridad"] in PRIORIDADES, requisito["id"]


def test_trazabilidad_bloqueante_es_booleano() -> None:
    assert isinstance(_cargar()["trazabilidad_bloqueante"], bool)
