# ruff: noqa: S101, D103
"""Pruebas de tools/proteger_gold.py (S0-14, V8): el bloque de settings.local.json que aísla el gold set."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import proteger_gold


def test_escribe_deny_y_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gold = tmp_path / "gold-señuelo"
    gold.mkdir()
    ajustes = tmp_path / "settings.local.json"
    monkeypatch.setenv("SECOPILOT_GOLD_DIR", str(gold))

    assert proteger_gold.main(["--ajustes", str(ajustes)]) == 0

    datos = json.loads(ajustes.read_text())
    ruta = gold.resolve().as_posix()
    assert f"Read(/{ruta}/**)" in datos["permissions"]["deny"]
    assert {r.split("(")[0] for r in datos["permissions"]["deny"]} == {"Read", "Grep", "Glob", "Edit", "Write"}
    assert datos["sandbox"] == {
        "enabled": True,
        "failIfUnavailable": True,
        "allowUnsandboxedCommands": False,
        "filesystem": {"denyRead": [ruta], "allowRead": ["./.env.example"], "allowWrite": ["~/.cache/uv"]},
    }


def test_conserva_lo_que_hay_y_no_duplica(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gold = tmp_path / "gold"
    gold.mkdir()
    ajustes = tmp_path / "settings.local.json"
    ajustes.write_text(
        json.dumps(
            {
                "permissions": {"deny": ["Read(./secreto)"], "allow": ["Bash(ls:*)"]},
                "sandbox": {"filesystem": {"allowWrite": ["~/.cache/sint"]}},
                "hooks": {"PreToolUse": []},
            }
        )
    )
    monkeypatch.setenv("SECOPILOT_GOLD_DIR", str(gold))

    proteger_gold.main(["--ajustes", str(ajustes)])
    proteger_gold.main(["--ajustes", str(ajustes)])

    datos = json.loads(ajustes.read_text())
    assert datos["permissions"]["deny"][0] == "Read(./secreto)"
    assert len(datos["permissions"]["deny"]) == 6
    assert datos["permissions"]["allow"] == ["Bash(ls:*)"]
    assert datos["sandbox"]["filesystem"]["allowWrite"] == ["~/.cache/sint", "~/.cache/uv"]
    assert datos["sandbox"]["filesystem"]["denyRead"] == [gold.resolve().as_posix()]
    assert datos["hooks"] == {"PreToolUse": []}


@pytest.mark.parametrize("valor", ["", "relativa/gold", "/no/existe/gold", str(proteger_gold.RAIZ / "eval")])
def test_rechaza_rutas_que_no_sirven(valor: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECOPILOT_GOLD_DIR", valor)
    ajustes = tmp_path / "settings.local.json"

    with pytest.raises(SystemExit) as salida:
        proteger_gold.main(["--ajustes", str(ajustes)])

    assert salida.value.code not in (0, None)
    assert not ajustes.exists()
