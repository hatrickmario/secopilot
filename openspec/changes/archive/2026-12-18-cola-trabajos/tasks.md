## 1. Tareas

- [x] 1.1 Enumeraciones y `estado_documento` en `dominio` (100 % de ramas)
- [x] 1.2 Migración de `trabajos` con `huella_trabajo` única
- [x] 1.3 `encolar`, `reclamar`, `reencolar_vencidos` (`@acceso_global`) y cierre por `token_reclamo`
- [x] 1.4 `registrar_etapa`, `drenar` y el worker con latido
- [x] 1.5 Servicio y rutas de avance con ETag; regenerar `backend/openapi.json`
- [x] 1.6 Integración (G2): dos workers sin doble escritura y latido vencido que se reencola
- [x] 1.7 `reclamar` repite su transacción (hasta 3 veces, con una espera corta) cuando InnoDB la aborta por
  interbloqueo (1213) con varios workers (EBI-143, hallazgo 37 del Sprint 1). Otros errores suben sin reintento

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_cola_trabajos.py`, con `@pytest.mark.scenario` y sin FR
(infraestructura). El avance se prueba sobre un ámbito sembrado con `encolar`, sin depender de S1-03.

- `cola-trabajos:trabajo-encolado-y-ejecutado`
- `cola-trabajos:encolar-dos-veces-lo-mismo`
- `cola-trabajos:fallo-persistente`
- `cola-trabajos:fallo-transitorio`
- `cola-trabajos:estados-derivados`
- `cola-trabajos:documento-con-un-trabajo-fallido`
- `cola-trabajos:avance-por-etapa` → por el servicio de avance, no por HTTP (el ámbito aún no existe en la API)
- `cola-trabajos:avance-sin-cambios` → ídem, con el ETag que calcula el servicio

Integración (G2, del dev): dos workers y latido vencido (criterio 2 de S1-12).

## Contact set

- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`

## Contracts changed

- GET /api/v1/licitaciones/{licitacion_id}/avance
- GET /api/v1/postulaciones/{postulacion_id}/avance
