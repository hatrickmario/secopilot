## 1. Tareas

- [ ] 1.1 (tester) Caso de aceptación de la cita de otra página; `Red-Evidence: no aplica` (historia de solo pruebas, P22)
- [ ] 1.2 `secopilot.pagina_propuesta` en el evento de cita descartada
- [ ] 1.3 Lista y total de requisitos en una sola consulta con el nombre del documento (MariaDB y memoria)
- [ ] 1.4 `espera_s` e `intervalo_s` en el contexto de la comprobación local
- [ ] 1.5 Unitarias de `metricas_gold` (confirmado y desempate por `orden`)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_extraer_requisitos.py` (archivo compartido con EBI-146, que va antes en
el lote), con `@pytest.mark.fr("FR-08")`:

- `pruebas-pendientes-s1:cita-de-otra-pagina` → FR-08; `ClienteSimulado`

Aceptación en `backend/tests/aceptacion/test_pruebas_pendientes_s1.py`, con `@pytest.mark.fr("FR-30")`:

- `pruebas-pendientes-s1:paginas-que-suman-el-total` → FR-30; `licitacion_con_requisitos`

Unitarias del dev, con `@pytest.mark.scenario` para el check `trace`:

- `pruebas-pendientes-s1:evento-con-la-pagina-enviada` → `tests/unitarias/` (exportador de spans en memoria)
- `pruebas-pendientes-s1:requisito-sin-documento` → `tests/unitarias/` (almacén en memoria)
- `pruebas-pendientes-s1:espera-agotada-en-segundos` → `tests/unitarias/` (`test_comprobaciones_locales.py`)
- `pruebas-pendientes-s1:propuestas-confirmadas-en-las-metricas-del-gold` → `tests/unitarias/test_harness_metricas.py`
- `pruebas-pendientes-s1:desempate-por-orden` → `tests/unitarias/test_harness_metricas.py`

Integración (G2, del dev): `elementos` y `total` de la misma consulta en MariaDB, recorriendo todas las páginas y
tras borrar un documento.

## Contact set

- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/src/secopilot/harness/informe.py`
- `backend/src/secopilot/dominio/requisitos.py`
- `backend/tests/unitarias/**`
- `backend/tests/integracion/**`

## Contracts changed

none

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
