## 1. Tareas

- [x] 1.1 Fábrica `pliego_sint_s1()` con el texto literal de los dos requisitos de S1-11b
- [x] 1.2 Prompt y esquema en `prompts/extraccion/v1/`
- [x] 1.3 Migración de `requisitos`; etapa `extraccion` encolada al terminar la `lectura` del documento
- [x] 1.4 Verificación de la cita y registro del descarte
- [x] 1.5 Ruta de requisitos; regenerar `backend/openapi.json`
- [x] 1.6 Detenerse y pedir `make grabar` a un ingeniero; seguir con la grabación subida
- [x] 1.7 PR con `## Evaluación local` (HITL-4): `make eval` aún no existe, así que la evaluación es la extracción
  del pliego de la demo lanzada por un ingeniero, con recuentos agregados (close de S1: «Evaluación local» de #69, 16-dic)
- [x] 1.8 Páginas rechazadas (EBI-138, hallazgo 10 del Sprint 1): se guardan las páginas que respondieron y las que el
  modelo rechaza quedan en `Documento.paginas_sin_extraer`. Cambia la respuesta 6 del design, que hacía fallar el
  documento entero; los demás fallos siguen siendo atómicos
- [ ] 1.9 Prueba de aceptación del escenario «Página rechazada por el modelo» ([EBI-146](https://linear.app/ebis-lab/issue/EBI-146),
  Sprint 2). Historia de solo pruebas (`backlog/sprints/S2-plan.md` P22, §4.10): EBI-138 (#85) ya implementó el
  comportamiento, así que la prueba pasa en verde y el commit `Role: tester` lleva `Red-Evidence: no aplica: …` con esa
  justificación. Respuestas de la lectura en frío (19-dic):
  - El rechazo no lo da `ClienteSimulado` (solo devuelve texto): el tester define en el archivo de aceptación una
    subclase que lanza `FalloModelo("rechazo")` en la página elegida, envuelta en `ClienteValidado`, como
    `_SimuladoQueRechaza` de `tests/unitarias/test_extraccion_servicio.py`.
  - La prueba afirma `paginas_sin_extraer == [n]`, que están los requisitos de las demás páginas y que el estado del
    documento es `procesado`, no `extraccion_fallida`.
  - Esta casilla la marca la sesión del run en un commit `Role: dev` que solo toca este `tasks.md`.
  Con la prueba fusionada, el change se archiva en el close de S2

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_extraer_requisitos.py`, con `@pytest.mark.fr("FR-07")` (los de
extracción) o `@pytest.mark.fr("FR-08")` (los de cita) y `@pytest.mark.scenario`:

- `extraer-requisitos:pliego-sintetico-extraido` → FR-08; `ClienteReproductor`, `usa_modelo`
- `extraer-requisitos:requisitos-de-s1-11-presentes` → FR-07; `ClienteReproductor`, `usa_modelo`
- `extraer-requisitos:cita-no-verificada` → FR-08; `ClienteSimulado`
- `extraer-requisitos:salida-mal-formada-persistente` → FR-07; `ClienteSimulado`
- `extraer-requisitos:tipo-o-categoria-fuera-del-esquema` → FR-07; `ClienteSimulado`
- `extraer-requisitos:pagina-rechazada-por-el-modelo` → FR-07; `ClienteSimulado` (EBI-146): se guardan los requisitos
  de las demás páginas y `Documento.paginas_sin_extraer` trae la rechazada

Integración (G2, del dev): la etapa `extraccion` en la cola real con `ClienteReproductor`.

## Contact set

- `prompts/extraccion/**`
- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py` (rutina de S1-06-extraccion)

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}/requisitos
- `Documento`: campo opcional `requisitos_descartados`; `causa_fallo` también se rellena con `extraccion_fallida`
- `Documento`: campo opcional `paginas_sin_extraer` (EBI-138)
