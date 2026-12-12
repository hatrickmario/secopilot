---
name: sync-contracts
description: Regenera backend/openapi.json desde los esquemas de secopilot.contrato cuando la historia declara un cambio de contrato. La usa el dev.
---
<!-- ADR-007 §8.4 y ADR-008 (G4). -->
1. Comprueba que `## Contracts changed` del `tasks.md` del change no es `none`. Si lo es y el contrato cambia,
   detente: es un cambio no declarado y va como hallazgo.
2. Desde `backend/` del worktree: `uv run python -m secopilot.api.exportar_openapi`.
3. Revisa el diff de `backend/openapi.json`: cada cambio debe corresponder a un contrato declarado.
4. `make contrato` debe pasar (G4 compara el generado con el versionado y exige `summary`, modelo de respuesta y
   errores declarados).
5. Commit con los trailers de la historia y `Role: dev`.
