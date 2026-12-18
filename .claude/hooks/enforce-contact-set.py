#!/usr/bin/env python3
"""Hook enforce-contact-set (PreToolUse: Edit, Write, MultiEdit, NotebookEdit). ADR-007 §10.2 y §8.4.

Para rutas dentro de `.worktrees/<lote>/`: ruta → worktree → rama `<LINEAR-ID>/<change-id>` → change presente en
`master` → bloque `## Contact set` de su `tasks.md`. Además del Contact set se permiten
`backend/tests/unitarias/**`, `backend/tests/aceptacion/**` (salvo `requisitos.yaml`), `frontend/src/aceptacion/**`,
`backend/openapi.json` si `## Contracts changed` no es `none`, y el `tasks.md` del propio change para marcar las
tareas hechas. El Contact set
se lee siempre del `tasks.md` de `master`, así que editar la copia del worktree no amplía el alcance.

Si la entrada del hook trae el tipo de agente (validación V2): el tester solo escribe en
`backend/tests/aceptacion/**` y `frontend/src/aceptacion/**`, y el dev nunca escribe ahí.
"""

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import RAIZ, bloquear, coincide, entrada, ubicar

RAMA_HISTORIA = re.compile(r"^(?P<linear>[A-Z][A-Z0-9]*-\d+)/(?P<change>[a-z0-9][a-z0-9-]*)$")
ACEPTACION = ["backend/tests/aceptacion/**", "frontend/src/aceptacion/**"]  # la de la interfaz, desde S1-13a
UNITARIAS = ["backend/tests/unitarias/**"]
REQUISITOS = "backend/tests/aceptacion/requisitos.yaml"


def _git(*args: str) -> str | None:
    r = subprocess.run(["git", *args], capture_output=True, text=True, check=False)  # noqa: S603, S607
    return r.stdout if r.returncode == 0 else None


def bloque(tasks: str, titulo: str) -> list[str]:
    """Líneas no vacías de la sección `## <titulo>` de tasks.md (sin viñetas ni comillas)."""
    lineas: list[str] = []
    dentro = False
    for linea in tasks.splitlines():
        if linea.startswith("## "):
            dentro = linea[3:].strip().lower() == titulo.lower()
            continue
        if dentro:
            limpia = linea.strip().lstrip("-* ").strip().strip("`")
            if limpia and not limpia.startswith("<!--"):
                lineas.append(limpia)
    return lineas


def permitidas(tasks: str, change: str) -> list[str]:
    """Globs que puede escribir el dev de esta historia."""
    globs = [*bloque(tasks, "Contact set"), *UNITARIAS, *ACEPTACION, f"openspec/changes/{change}/tasks.md"]
    contratos = [c.lower() for c in bloque(tasks, "Contracts changed")]
    if contratos and contratos != ["none"]:
        globs.append("backend/openapi.json")
    return globs


def main() -> None:
    """Punto de entrada."""
    datos = entrada()
    ti = datos.get("tool_input") or {}
    ruta = ti.get("file_path") or ti.get("notebook_path")
    if not ruta:
        return
    worktree, relativa = ubicar(ruta, datos.get("cwd"))
    if worktree is None:
        return
    rama = (_git("-C", str(worktree), "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    m = RAMA_HISTORIA.match(rama)
    if not m:
        bloquear(f"el worktree {worktree.name} está en la rama `{rama}`, que no es `<LINEAR-ID>/<change-id>`")
    change = m.group("change")
    ruta_tasks = f"openspec/changes/{change}/tasks.md"
    tasks = _git("-C", str(RAIZ), "show", f"master:{ruta_tasks}") or _git(
        "-C", str(RAIZ), "show", f"origin/master:{ruta_tasks}"
    )
    if tasks is None:
        bloquear(f"el change `{change}` no está en master: no fue aprobado en un PR de planning (HITL-1)")
    agente = (datos.get("agent_type") or "").lower()
    if relativa == REQUISITOS:
        bloquear("requisitos.yaml es ruta protegida")
    if agente == "tester" and not coincide(relativa, ACEPTACION):
        bloquear(
            f"el tester solo escribe en backend/tests/aceptacion/** y frontend/src/aceptacion/**, no en {relativa}"
        )
    if agente.startswith("dev") and coincide(relativa, ACEPTACION):
        bloquear("las pruebas de aceptación las escribe el tester; el dev no las modifica (§6.3)")
    if not coincide(relativa, permitidas(tasks, change)):
        bloquear(
            f"{relativa} está fuera del Contact set del change `{change}`. Si hace falta, anótalo como hallazgo "
            "en lugar de ampliar el alcance."
        )


if __name__ == "__main__":
    main()
