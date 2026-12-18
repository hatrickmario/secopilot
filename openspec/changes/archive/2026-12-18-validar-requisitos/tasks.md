## 1. Tareas

- [x] 1.1 `estado_tras_validacion` en `dominio` (100 % de ramas)
- [x] 1.2 Prompt y esquema en `prompts/validacion/v1/`
- [x] 1.3 Etapa `validacion` encolada por requisito al terminar la `extraccion`
- [x] 1.4 Campos de revisión, filtro y detalle; recuento en el registro; regenerar `backend/openapi.json`
- [x] 1.5 Detenerse y pedir `make grabar`; seguir con la grabación subida
- [x] 1.6 PR con `## Evaluación local` (HITL-4) (close de S1: «Evaluación local» de #71, 16-dic)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_validar_requisitos.py`, con `@pytest.mark.fr("FR-30")` y
`@pytest.mark.scenario`:

- `validar-requisitos:propuesta-respaldada` → `ClienteReproductor`, `usa_modelo`
- `validar-requisitos:propuesta-no-respaldada` → `ClienteSimulado` (`respalda: false` para `REQUISITO_SEMBRADO_S1_07`); con la grabación, solo la forma
- `validar-requisitos:fallo-del-modelo` → `ClienteSimulado`
- `validar-requisitos:detalle-de-la-propuesta`
- `validar-requisitos:filtro-de-pendientes`
- `validar-requisitos:recuento-por-estado`

Integración (G2, del dev): la etapa `validacion` en la cola real.

## Contact set

- `prompts/validacion/**`
- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/src/secopilot/harness/comprobaciones_locales.py` (S1-06-extraccion espera a la validación)

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}/requisitos: filtro `estado_revision`
- GET /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}
- `Requisito`: campos `motivo_revision`, `fragmento_citado` y `documento_nombre`
- GET /api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}: `etapas[].por_estado`
