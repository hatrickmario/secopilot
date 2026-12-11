"""G1: una importación prohibida de ejemplo rompe los contratos de import-linter (ADR-008 §3.15).

Protege la configuración: si alguien debilita `.importlinter`, estas pruebas fallan.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.rutas import BACKEND


def _lint_imports(tmp_path: Path, modulo: str, importacion: str) -> subprocess.CompletedProcess[str]:
    src = tmp_path / "src"
    shutil.copytree(BACKEND / "src", src)
    (src / "secopilot" / modulo).write_text(f"{importacion}  # noqa: F401\n", encoding="utf-8")
    entorno = {**os.environ, "PYTHONPATH": str(src)}
    lint_imports = Path(sys.executable).parent / "lint-imports"
    return subprocess.run(  # noqa: S603
        [str(lint_imports), "--config", str(BACKEND / ".importlinter"), "--no-cache"],
        cwd=tmp_path,
        env=entorno,
        capture_output=True,
        text=True,
        check=False,
    )


def test_el_codigo_actual_cumple_las_fronteras(tmp_path: Path) -> None:
    resultado = _lint_imports(tmp_path, "vacio.py", "")

    assert resultado.returncode == 0, resultado.stdout


@pytest.mark.parametrize(
    ("modulo", "importacion"),
    [
        ("dominio/prohibido.py", "import sqlalchemy"),
        ("api/prohibido.py", "from secopilot import persistencia"),
        ("harness/prohibido.py", "from secopilot import servicios"),
        ("dominio/prohibido.py", "from secopilot import servicios"),
        ("contrato/prohibido.py", "from secopilot import persistencia"),
    ],
)
def test_una_importacion_prohibida_rompe_un_contrato(tmp_path: Path, modulo: str, importacion: str) -> None:
    resultado = _lint_imports(tmp_path, modulo, importacion)

    assert resultado.returncode != 0
    assert "broken" in resultado.stdout
