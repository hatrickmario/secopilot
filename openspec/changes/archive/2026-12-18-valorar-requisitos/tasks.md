## 1. Tareas

- [x] 1.1 `estado_final` en `dominio` (100 % de ramas)
- [x] 1.2 `Reordenador`, `ReordenadorBge` (extra `modelos`) y `ReordenadorDeterminista`
- [x] 1.3 Recuperación híbrida limitada a los documentos vinculados y fragmentos del proceso
- [x] 1.4 Prompt y esquema en `prompts/valoracion/v1/`; `Valorador` con el modelo
- [x] 1.5 Detenerse y pedir `make grabar`; seguir con la grabación subida
- [x] ~~1.6 e2e (G3): la postulación de punta a punta con la API y el worker reales y `ClienteReproductor`~~ Sale de
  la historia: el e2e lo cubre `interfaz-empresa` (`design.md`, respuesta 6). Decisión del PR #76.
- [x] 1.7 PR con `## Evaluación local` (HITL-4): fila de S1-11b de `make comprobar-local` (close de S1: «Evaluación local» de #76 y #89)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_valorar_requisitos.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-14")`, `fr("FR-11")` o `fr("FR-13")`:

- `valorar-requisitos:existencia-y-representacion-legal` → FR-14; `ClienteReproductor`, `usa_modelo`
- `valorar-requisitos:documento-no-asociado` → FR-11; `ClienteSimulado` que registra la petición
- `valorar-requisitos:objeto-de-la-experiencia` → FR-13; `ClienteReproductor`, `usa_modelo`
- `valorar-requisitos:cita-falsa` → FR-14; `ClienteSimulado`

## Contact set

- `prompts/valoracion/**`
- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/contrato/**`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/openapi.json`

## Contracts changed

none (rellena `confianza` y `subcondiciones`, que publica `confirmar-analisis`)
