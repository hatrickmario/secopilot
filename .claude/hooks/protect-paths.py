#!/usr/bin/env python3
"""Hook protect-paths (PreToolUse: Edit, Write, MultiEdit, NotebookEdit). ADR-007 §10.2.

Bloquea las escrituras en `protected_paths` del perfil **dentro de `.worktrees/`**, donde escriben los agentes del
run. El checkout principal queda libre: allí trabaja la sesión principal con el ingeniero, y esos cambios solo
llegan a `master` por un PR con `hitl-approved` (check protected-diff).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import bloquear, coincide, entrada, perfil, ubicar


def main() -> None:
    """Punto de entrada."""
    datos = entrada()
    ti = datos.get("tool_input") or {}
    ruta = ti.get("file_path") or ti.get("notebook_path")
    if not ruta:
        return
    worktree, relativa = ubicar(ruta, datos.get("cwd"))
    if worktree is not None and coincide(relativa, perfil()["protected_paths"]):
        bloquear(
            f"{relativa} es una ruta protegida (HITL-3). Un agente del run no la modifica: "
            "anótalo como hallazgo para que un ingeniero lo cambie en un PR con hitl-approved."
        )


if __name__ == "__main__":
    main()
