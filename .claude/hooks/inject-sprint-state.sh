#!/usr/bin/env bash
# Hook inject-sprint-state (SessionStart). ADR-007 §8.3 y §10.2.
# Inyecta el status del sprint en curso (backlog/sprints/current) y sus bloqueos abiertos.
# La salida estándar de un hook SessionStart entra en el contexto de la sesión.
set -euo pipefail
raiz="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"
cat >/dev/null || true
actual="$raiz/backlog/sprints/current"
[ -f "$actual" ] || exit 0
n="$(tr -d '[:space:]' <"$actual")"
[ -n "$n" ] || exit 0
status="$raiz/backlog/sprints/S${n}-status.md"
echo "[factory] Sprint en curso: S${n}"
if [ -f "$status" ]; then
  cat "$status"
  bloqueos="$(grep -E '\| *(blocked|awaiting-human) *\|' "$status" || true)"
  if [ -n "$bloqueos" ]; then
    echo
    echo "Bloqueos abiertos:"
    echo "$bloqueos"
  fi
else
  echo "No existe S${n}-status.md: el orquestador lo reconstruye desde S${n}-plan.md, Linear y GitHub."
fi
