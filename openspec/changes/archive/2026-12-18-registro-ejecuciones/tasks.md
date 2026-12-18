## 1. Tareas

- [x] 1.1 Migración de `ejecuciones` y `llamadas_modelo`
- [x] 1.2 Coste con precios fechados: lo calcula `ClienteValidado` con `prompts/precios.yaml` (S1-16); la ejecución fija `precios_fecha` y `hash_precios` al abrirse (lectura en frío, resp. 2)
- [x] 1.3 Apertura de la ejecución desde la cola; etapas, término y duración derivados de `trabajos` al leer
- [x] 1.4 Trazas del worker (`traceparent`, span raíz, atributos `secopilot.*`; `TracerProvider` con exportador OTLP y filtro de ADR-009 §3.3.3 en `main`)
- [x] 1.5 Ruta de la ejecución y `ultima_ejecucion_id`; regenerar `backend/openapi.json`
- [x] 1.6 Dejar en el PR los comandos `make humo` y `make humo-observabilidad` para el ingeniero (G6, lectura en frío resp. 7) (close de S1: comandos en #58; G6 en verde en el Mac de MJ el 17-dic sobre `713032e`)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_registro_ejecuciones.py`, con `@pytest.mark.scenario` y sin FR. La
etapa de prueba se registra desde la prueba, como en `cola-trabajos`.

- `registro-ejecuciones:ejecucion-registrada`
- `registro-ejecuciones:coste-con-precios-fechados`
- `registro-ejecuciones:span-del-trabajo-enlazado` → `InMemorySpanExporter`
- `registro-ejecuciones:atributos-sin-texto-de-documentos`

G6 (del ingeniero o la CI, nunca el agente): `make humo` y `make humo-observabilidad` con la API y el worker.

## Contact set

- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/dominio/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}
- GET /api/v1/licitaciones/{licitacion_id}: campo opcional `ultima_ejecucion_id`
