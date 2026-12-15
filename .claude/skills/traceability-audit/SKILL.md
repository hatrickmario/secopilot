---
name: traceability-audit
description: Auditoría de trazabilidad del close. Cruza Linear, GitHub, OpenSpec, los documentos vivos, los hallazgos y las aprobaciones, y escribe S<n>-traceability.md. La usa el traceability-auditor.
argument-hint: "<n>"
---
<!-- ADR-007 §7.4. El cruce escenario ↔ prueba ya lo garantiza el check trace; esto mira lo que la CI no ve. -->
Sprint `S$ARGUMENTS`. Para cada cruce, lista las discrepancias:

| Cruce | Qué buscar |
|---|---|
| Linear ↔ GitHub | Issue *Done* sin PR fusionado; PR fusionado con el issue abierto |
| Linear ↔ OpenSpec | Historia sin change; change sin issue; change archivado con el issue abierto |
| Feature ↔ hijos | Issue padre (Feature) del milestone que no está en *Done* con todos sus hijos en *Done*, o en *Done* con algún hijo abierto |
| Milestone ↔ sprint | Issues del milestone que no están en `S$ARGUMENTS-status.md`, o al revés |
| Docs vivos ↔ código | README, C4 o ADRs que mencionan componentes, contratos u órdenes que cambiaron o ya no existen |
| Findings ↔ Triage | Hallazgos de `S$ARGUMENTS-findings.md` sin issue `agent-proposed`, o al revés |
| Aprobaciones | PRs con `hitl-approved` y quién puso la etiqueta (`gh api repos/{owner}/{repo}/issues/<n>/events`); marca los que la recibieron del propio autor |

**Corrige** solo estados y enlaces de Linear que contradicen un PR fusionado. **Propón** todo lo demás.

Escribe `backlog/sprints/S$ARGUMENTS-traceability.md` con tres secciones: `## Corregidas`, `## Pendientes`
(con la propuesta para el PR de cierre) y `## Aprobaciones`.
