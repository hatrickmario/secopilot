#!/usr/bin/env python3
"""Hook protect-linear (PreToolUse: herramientas MCP de Linear). ADR-007 §10.2, §5.3 y HITL-2.

Un agente:
- no borra nada en Linear (ninguna herramienta `delete_*`, ni archivar);
- no saca issues de *Triage*: al actualizar un issue solo puede moverlo a *In Progress*, *In Review*, *Done* o
  dejarlo en *Triage*; nunca a *Backlog* ni a *Todo*, que es lo que hace un ingeniero al aceptarlo;
- no modifica la descripción de un issue existente, donde están los criterios de aceptación (comenta en su lugar);
- crea issues solo en *Triage* (hallazgos `agent-proposed`).
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import bloquear, entrada

ESTADOS_PERMITIDOS = {"in progress", "in review", "done", "triage", "started", "completed"}


def motivo(herramienta: str, ti: dict[str, Any]) -> str | None:
    """Por qué se bloquea la llamada, o None."""
    nombre = herramienta.rsplit("__", 1)[-1].lower()
    if "delete" in nombre or "archive" in nombre or ti.get("archived") is True:
        return "un agente no borra ni archiva nada en Linear"
    if nombre not in {"save_issue", "update_issue", "create_issue"}:
        return None
    estado = str(ti.get("state") or ti.get("status") or "").strip().lower()
    existente = bool(ti.get("id")) and nombre != "create_issue"
    if existente:
        if estado and estado not in ESTADOS_PERMITIDOS:
            return f"mover un issue a «{estado}» lo hace un ingeniero (HITL-2); el agente solo comenta"
        if "description" in ti or "patch" in ti:
            return "la descripción (y sus criterios de aceptación) no la cambia un agente: deja un comentario"
        return None
    if estado and estado != "triage":
        return "los issues que crea un agente van a Triage con la etiqueta agent-proposed"
    return None


def main() -> None:
    """Punto de entrada."""
    datos = entrada()
    razon = motivo(datos.get("tool_name", ""), datos.get("tool_input") or {})
    if razon:
        bloquear(razon)


if __name__ == "__main__":
    main()
