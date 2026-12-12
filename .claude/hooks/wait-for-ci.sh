#!/usr/bin/env bash
# Hook wait-for-ci (PostToolUse: Bash). ADR-007 §10.2.
# Tras un `git push`, recuerda esperar a la CI antes de declarar nada.
set -euo pipefail
if grep -q 'git[^"]*push' <<<"$(cat)"; then
  printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"[factory] Has hecho push. Antes de declarar nada, espera a la CI en segundo plano con `gh pr checks <n> --watch` (Gate 1). Gate 2 solo con Gate 1 en verde."}}'
fi
