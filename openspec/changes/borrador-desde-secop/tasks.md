## 1. Tareas

- [ ] 1.1 `ClienteSecop`, `ClienteSecopReal` y `ClienteSecopReproductor` en `persistencia/secop`
- [ ] 1.2 Migración de `licitaciones` con índice único sobre `codigo` y `tipo_propietario`/`owner_id`
- [ ] 1.3 Servicio y rutas de `/secop/procesos` y `/licitaciones`; `CatalogoPublicado` con `@lectura_publicada`
- [ ] 1.4 Prueba de arquitectura (G1) de `@lectura_publicada` y de `owner_id` en los repositorios (ADR-008 §3.4)
- [ ] 1.5 Anotar en `docs/spikes/secop-ficha.md` la regla de varias fichas o ninguna
- [ ] 1.6 Regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_borrador_desde_secop.py`, con `@pytest.mark.fr("FR-28")` (consulta) o
`@pytest.mark.fr("FR-01")` (creación y listado) y `@pytest.mark.scenario`:

- `borrador-desde-secop:ficha-del-proceso-de-la-demo` → FR-28; reproductor con la grabación de S0-07
- `borrador-desde-secop:dato-no-informado` → FR-28; respuesta `SINT-` sin `precio_base`
- `borrador-desde-secop:codigo-no-encontrado` → FR-28
- `borrador-desde-secop:fuente-caida` → FR-28
- `borrador-desde-secop:varias-fichas` → FR-01; respuesta `SINT-` con dos filas
- `borrador-desde-secop:borrador-creado` → FR-01
- `borrador-desde-secop:codigo-con-licitacion` → FR-01
- `borrador-desde-secop:borrador-invisible-para-empresas` → FR-01

Integración (G2, del dev): una sola licitación por código y listados por perfil en MariaDB.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/config.py`
- `.env.example`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `docs/spikes/secop-ficha.md`

## Contracts changed

- GET /api/v1/secop/procesos
- POST /api/v1/licitaciones (cuerpo `{codigo, url_proceso}`; 422 `ficha-no-coincide`)
- GET /api/v1/licitaciones
- GET /api/v1/licitaciones/{licitacion_id}
