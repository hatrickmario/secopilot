Scripts de las compuertas de CI (ADR-007 §9.1 y Anexo A). Son rutas protegidas y `.github/workflows/ci.yml` los ejecuta desde la rama base, nunca desde la del PR.

| Script | Check |
|---|---|
| `data_guard.py` | `data-guard`: ningún documento salvo `SINT-` en fábricas y `eval/gold-publico/`; nada del gold set; manifiestos de `eval/corridas/` sin texto |
| `protected_diff.py` | `protected-diff`: rutas protegidas solo con `hitl-approved` puesta por otra persona, o por el autor con «Aprobación en solitario» en el cuerpo o en un comentario suyo (ADR-007 §5.3.1); regla del tester |
| `pr_metadata.py` | `pr-metadata` (rama y trailers) y `ai-evidence` (HITL-4) |
| `trace_check.py` | `trace`: cada escenario ADDED/MODIFIED del change con una prueba que pasa |
| `comun.py` | Perfil (`.factory/profile.yaml`), git, evento del PR y API de GitHub |
| `humo.py` | G6, parte de servicios (`make humo`) |
| `proteger_gold.py` | `make proteger-gold`: deny y sandbox de Bash sobre `SECOPILOT_GOLD_DIR` en `.claude/settings.local.json` (S0-14, V8) |

Pruebas: `make herramientas`.
