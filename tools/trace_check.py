"""Check trace (ADR-007 §9.1 y §8.4): cada escenario ADDED o MODIFIED del change tiene ≥ 1 prueba que pasa.

- Los escenarios salen de `openspec/changes/<change>/specs/**/spec.md`, bajo `## ADDED Requirements` o
  `## MODIFIED Requirements`, como `#### Scenario: <título>`. El id es `<change>:<slug>`, con el slug en
  minúsculas y con guiones.
- Las pruebas salen del JUnit de G1: `tests/conftest.py` copia cada `@pytest.mark.scenario` a una propiedad
  `scenario` del caso.
- Un `skip` o `xfail` en un archivo de prueba que cambia el PR hace fallar el check, salvo `hitl-approved`.

Uso (en GitHub Actions): python tools/trace_check.py --repo <checkout del PR> --junit <xml> [--junit <xml>]
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import RAMA_HISTORIA, aprobacion_valida, archivos_cambiados, contexto_pr, fallar

SECCIONES = {"## ADDED Requirements", "## MODIFIED Requirements"}


def slug(titulo: str) -> str:
    """Título del escenario en minúsculas, sin tildes y con guiones."""
    sin_tildes = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def escenarios(repo: Path, change: str) -> set[str]:
    """Ids de los escenarios añadidos o modificados por el change."""
    ids = set()
    for spec in (repo / "openspec" / "changes" / change / "specs").glob("**/spec.md"):
        seccion = None
        for linea in spec.read_text(encoding="utf-8").splitlines():
            if linea.startswith("## "):
                seccion = linea.strip()
            m = re.match(r"^#### Scenario:\s*(.+?)\s*$", linea)
            if m and seccion in SECCIONES:
                ids.add(f"{change}:{slug(m.group(1))}")
    return ids


@dataclass
class Caso:
    """Un caso del JUnit."""

    archivo: str
    nombre: str
    escenarios: list[str]
    estado: str  # paso | fallo | salto


def casos(rutas: list[Path]) -> list[Caso]:
    """Casos de los JUnit de pytest."""
    lista = []
    for ruta in rutas:
        for tc in ET.parse(ruta).getroot().iter("testcase"):  # noqa: S314
            props = [p.get("value", "") for p in tc.iter("property") if p.get("name") == "scenario"]
            if tc.find("failure") is not None or tc.find("error") is not None:
                estado = "fallo"
            elif tc.find("skipped") is not None:
                estado = "salto"
            else:
                estado = "paso"
            archivo = tc.get("file") or tc.get("classname", "").replace(".", "/") + ".py"
            lista.append(Caso(archivo=archivo, nombre=tc.get("name", ""), escenarios=props, estado=estado))
    return lista


def revisar(esperados: set[str], lista: list[Caso], cambiados: list[str], aprobado: bool) -> list[str]:
    """Errores de trazabilidad."""
    errores = []
    for esc in sorted(esperados):
        if not any(esc in c.escenarios and c.estado == "paso" for c in lista):
            errores.append(f"escenario `{esc}` sin ninguna prueba que pase con @pytest.mark.scenario")
    saltos = [
        c
        for c in lista
        if c.estado == "salto" and any(c.archivo.endswith(a.split("backend/", 1)[-1]) for a in cambiados)
    ]
    if saltos and not aprobado:
        errores += [f"{c.archivo}::{c.nombre}: skip o xfail nuevo sin hitl-approved" for c in saltos]
    return errores


def main() -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--junit", type=Path, action="append", required=True)
    args = parser.parse_args()
    ctx = contexto_pr()
    m = RAMA_HISTORIA.match(ctx.rama)
    if not m:
        print("trace: solo aplica a PRs de historia")  # noqa: T201
        return 0
    cambiados = [a for a in archivos_cambiados(args.repo, ctx.base_sha, ctx.cabeza_sha) if a.endswith(".py")]
    aprobado = aprobacion_valida(ctx)[0]
    esperados = escenarios(args.repo, m.group("change"))
    print(f"Escenarios del change: {len(esperados)}")  # noqa: T201
    return fallar(revisar(esperados, casos(args.junit), cambiados, aprobado), "trace")


if __name__ == "__main__":
    sys.exit(main())
