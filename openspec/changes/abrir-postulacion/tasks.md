## 1. Tareas

- [x] 1.1 Migraciones de `postulaciones` y `vinculos`
- [x] 1.2 Servicio de postulación: abrir o recuperar, vincular, contar los requisitos sin evidencia
- [x] 1.3 Rutas de `/postulaciones` y de evidencias; regenerar `backend/openapi.json`
- [x] 1.4 Integración (G2): dos empresas sobre la misma licitación en MariaDB y S3

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_abrir_postulacion.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-01")`, `fr("FR-31")` o `fr("FR-27")`. La licitación publicada se prepara con
`ClienteSimulado` en extracción y validación.

- `abrir-postulacion:licitacion-publicada-en-el-catalogo` → FR-01
- `abrir-postulacion:aplicar-a-la-licitacion` → FR-01
- `abrir-postulacion:aplicar-otra-vez` → FR-01
- `abrir-postulacion:asociar-un-documento-del-repositorio` → FR-31
- `abrir-postulacion:cargar-una-evidencia-nueva` → FR-31
- `abrir-postulacion:postulacion-reabierta` → FR-31
- `abrir-postulacion:dos-empresas-en-la-misma-licitacion` → FR-27
- `abrir-postulacion:documento-de-otra-empresa` → FR-27

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`

## Contracts changed

- POST /api/v1/postulaciones
- GET /api/v1/postulaciones
- GET /api/v1/postulaciones/{postulacion_id}
- PUT /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias
- POST /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias
