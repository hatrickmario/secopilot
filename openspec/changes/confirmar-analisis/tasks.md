## 1. Tareas

- [ ] 1.1 `estado_sin_modelo` en `dominio` (100 % de ramas)
- [ ] 1.2 Migración de `resultados`; ámbito `postulacion` con la etapa `valoracion` y el `Valorador`
- [ ] 1.3 Servicio y ruta de `confirmar`; solo lectura de la enviada
- [ ] 1.4 Ruta de resultados; regenerar `backend/openapi.json`
- [ ] 1.5 Integración (G2): confirmación y etapa `valoracion` en la cola real con `ClienteSimulado`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_confirmar_analisis.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-32")` o `fr("FR-14")`, todas con `ClienteSimulado` (sin grabaciones):

- `confirmar-analisis:postulacion-confirmada` → FR-32
- `confirmar-analisis:requisitos-sin-evidencia-antes-de-confirmar` → FR-32
- `confirmar-analisis:requisito-sin-evidencias` → FR-14
- `confirmar-analisis:valoracion-fallida` → FR-14
- `confirmar-analisis:resultado-en-otra-sesion` → FR-32
- `confirmar-analisis:evidencias-en-proceso` → FR-32

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`

## Contracts changed

- POST /api/v1/postulaciones/{postulacion_id}/confirmar
- GET /api/v1/postulaciones/{postulacion_id}/resultados
- `Resultado` completo, con `motivo`, `confianza` y `subcondiciones` (design, respuesta 4)
