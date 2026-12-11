"""Checks pr-metadata y ai-evidence (ADR-007 §8.4 y §9.1).

pr-metadata:
- La rama dice el tipo de PR: historia `<LINEAR-ID>/<change-id>`, `planning/S<n>`, `close/S<n>` o `factory/<desc>`.
- Historia: cada commit lleva `Linear: <ID de la rama>`, `OpenSpec-Change: <change-id>` y `Role: tester|dev`; el
  primer commit del tester lleva `Red-Evidence:`. Dentro de `openspec/` solo toca el `tasks.md` de su change. Si
  cambia `backend/openapi.json`, `## Contracts changed` del `tasks.md` lo declara (no `none`).

ai-evidence: si el PR toca `ai_sensitive_paths` o cambia en `uv.lock` un paquete de `ai_sensitive_packages`, el
cuerpo del PR tiene `## Evaluación local` y la etiqueta `hitl-approved` válida (HITL-4).

Uso (en GitHub Actions): python tools/pr_metadata.py --repo <checkout del PR> --check pr-metadata|ai-evidence
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (
    RAMA_HISTORIA,
    Commit,
    ContextoPr,
    aprobacion_valida,
    archivos_cambiados,
    coincide,
    commits,
    contexto_pr,
    fallar,
    perfil,
    tipo_de_pr,
)


def revisar_historia(rama: str, lista: list[Commit], archivos: list[str], repo: Path) -> list[str]:
    """Reglas de un PR de historia."""
    m = RAMA_HISTORIA.match(rama)
    if m is None:
        return [f"La rama `{rama}` no sigue `<LINEAR-ID>/<change-id>`."]
    linear, change = m.group("linear"), m.group("change")
    errores = []
    tester_visto = False
    for c in lista:
        t = c.trailers()
        if t.get("Linear") != linear:
            errores.append(f"{c.sha[:8]}: falta `Linear: {linear}`")
        if t.get("OpenSpec-Change") != change:
            errores.append(f"{c.sha[:8]}: falta `OpenSpec-Change: {change}`")
        if t.get("Role") not in {"tester", "dev"}:
            errores.append(f"{c.sha[:8]}: falta `Role: tester` o `Role: dev`")
        if t.get("Role") == "tester" and not tester_visto:
            tester_visto = True
            if "Red-Evidence" not in t:
                errores.append(f"{c.sha[:8]}: el primer commit del tester necesita `Red-Evidence:`")
    tasks = f"openspec/changes/{change}/tasks.md"
    for ruta in archivos:
        if ruta.startswith("openspec/") and ruta != tasks:
            errores.append(f"{ruta}: un PR de historia solo toca {tasks} dentro de openspec/")
    if "backend/openapi.json" in archivos:
        texto = (repo / tasks).read_text(encoding="utf-8") if (repo / tasks).exists() else ""
        bloque = re.search(r"^## Contracts changed\s*\n(.*?)(?=^## |\Z)", texto, flags=re.MULTILINE | re.DOTALL)
        if not bloque or bloque.group(1).strip().lower() in {"", "none", "- none"}:
            errores.append(f"backend/openapi.json cambia y {tasks} no lo declara en `## Contracts changed`")
    return errores


def revisar_metadata(ctx: ContextoPr, repo: Path) -> list[str]:
    """pr-metadata según el tipo de PR."""
    tipo = tipo_de_pr(ctx.rama)
    print(f"Tipo de PR: {tipo} (rama {ctx.rama})")  # noqa: T201
    if tipo == "desconocido":
        return [f"la rama `{ctx.rama}` no sigue ninguna convención de ADR-007 §8.4"]
    if tipo == "historia":
        return revisar_historia(
            ctx.rama,
            commits(repo, ctx.base_sha, ctx.cabeza_sha),
            archivos_cambiados(repo, ctx.base_sha, ctx.cabeza_sha),
            repo,
        )
    return []


def _paquetes(repo: Path, ref: str) -> dict[str, Any]:
    try:
        texto = subprocess.run(  # noqa: S603
            ["git", "-C", str(repo), "show", f"{ref}:backend/uv.lock"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except subprocess.CalledProcessError:
        return {}
    return {p["name"]: p for p in tomllib.loads(texto).get("package", [])}


def paquetes_cambiados(repo: Path, base: str, cabeza: str) -> set[str]:
    """Paquetes de uv.lock que se añaden, se quitan o cambian entre base y cabeza."""
    antes, despues = _paquetes(repo, base), _paquetes(repo, cabeza)
    return {n for n in antes.keys() | despues.keys() if antes.get(n) != despues.get(n)}


def revisar_evidencia(ctx: ContextoPr, repo: Path, conf: dict[str, Any]) -> list[str]:
    """ai-evidence: HITL-4 cuando el cambio puede mover la calidad del análisis."""
    archivos = archivos_cambiados(repo, ctx.base_sha, ctx.cabeza_sha)
    sensibles = [a for a in archivos if coincide(a, conf["ai_sensitive_paths"])]
    paquetes = sorted(
        p for p in paquetes_cambiados(repo, ctx.base_sha, ctx.cabeza_sha) if coincide(p, conf["ai_sensitive_packages"])
    )
    if not sensibles and not paquetes:
        print("ai-evidence: el PR no toca rutas ni paquetes sensibles")  # noqa: T201
        return []
    print(f"Rutas sensibles: {sensibles}; paquetes sensibles: {paquetes}")  # noqa: T201
    errores = []
    if not re.search(r"^## Evaluación local\s*$", ctx.cuerpo, flags=re.MULTILINE):
        errores.append("falta la sección `## Evaluación local` con las métricas de `dev` frente a eval/linea-base.json")
    valida, motivo = aprobacion_valida(ctx)
    if not valida:
        errores.append(motivo)
    return errores


def main() -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check", choices=["pr-metadata", "ai-evidence"], required=True)
    args = parser.parse_args()
    ctx = contexto_pr()
    if args.check == "pr-metadata":
        return fallar(revisar_metadata(ctx, args.repo), "pr-metadata")
    return fallar(revisar_evidencia(ctx, args.repo, perfil()), "ai-evidence")


if __name__ == "__main__":
    sys.exit(main())
