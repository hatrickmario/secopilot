## 1. Tareas

- [x] 1.1 `emparejamiento` y `metricas` puros, con unitarias al 100 % de ramas
- [x] 1.2 Cliente HTTP del harness sobre `secopilot.contrato`
- [x] 1.3 `secopilot.harness.eval` con informe Markdown y JSON
- [x] 1.4 Corrida `SINT-` del harness en `make humo` (el objetivo lo deja el PR de planning) (close de S1: `make humo` pasó con #95 en el Mac de MJ, 17-dic)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_harness_v0.py`, con `@pytest.mark.fr("FR-26")` (las de informe también
`fr("FR-27")`), API en proceso, `ClienteReproductor` y gold sintético en `tmp_path`:

- `harness-v0:coincide` → FR-26
- `harness-v0:otra-pagina` → FR-26
- `harness-v0:solape-bajo` → FR-26
- `harness-v0:dos-candidatos` → FR-26
- `harness-v0:con-gold` → FR-26, FR-27
- `harness-v0:sin-gold` → FR-26, FR-27
- `harness-v0:procedencia-y-registro` → FR-26, FR-27
- `harness-v0:coincidencia-entre-ejecuciones` → FR-26, FR-27

Manual (ingeniero, no CI): `make eval PROCESO=CO1.NTC.10633812 PLIEGO=<ruta> GOLD=<ruta> TRAMO=<desde>-<hasta>`.

## Contact set

- `backend/src/secopilot/harness/**`

## Contracts changed

none
