## 1. Tareas

- [x] 1.1 Transiciones de revisión y condiciones de publicación en `dominio` (100 % de ramas)
- [x] 1.2 Migración de la tabla `decisiones_requisito` (respuestas de la lectura en frío del `design.md`)
- [x] 1.3 Servicios y rutas de `PATCH`, `confirmar-pendientes` y `publicar`
- [x] 1.4 Solo lectura de la publicada en adjuntar y en requisitos
- [x] 1.5 Requisitos activos para empresas en `CatalogoPublicado`; regenerar `backend/openapi.json`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_publicar_licitacion.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-20")` (resolver), `fr("FR-01")` (publicar) o `fr("FR-09")` (descartar). Las propuestas se
siembran con `ClienteSimulado` en extracción y validación, sin grabaciones.

- `publicar-licitacion:confirmar-uno` → FR-20
- `publicar-licitacion:confirmar-todos-los-pendientes` → FR-20
- `publicar-licitacion:descartar-sin-motivo` → FR-09
- `publicar-licitacion:descartar-con-motivo` → FR-09
- `publicar-licitacion:publicar-con-pendientes` → FR-01
- `publicar-licitacion:publicar-con-documentos-en-proceso` → FR-01
- `publicar-licitacion:publicar-sin-documentos` → FR-01
- `publicar-licitacion:publicacion-correcta` → FR-01
- `publicar-licitacion:solo-lectura-tras-publicar` → FR-01

Integración (G2, del dev): publicación y solo lectura en MariaDB con el estado de los documentos de la cola.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/alembic/versions/**`
- `backend/openapi.json`

## Contracts changed

- PATCH /api/v1/licitaciones/{licitacion_id}/requisitos/{requisito_id}
- POST /api/v1/licitaciones/{licitacion_id}/requisitos/confirmar-pendientes
- POST /api/v1/licitaciones/{licitacion_id}/publicar
- `Requisito`: campos `decidido_por`, `decidido_en` y `motivo_descarte`
