## 1. Tareas

- [ ] 1.1 Migración: `licitaciones.version_cambios` y la clave foránea `vinculos.requisito_id ON DELETE RESTRICT`
- [ ] 1.2 `servicios/borrador.py` con `escribir_en_borrador` y sus dos órdenes, en memoria y en MariaDB
- [ ] 1.3 `publicar` con la versión leída y `cambios_concurrentes`; regenerar `backend/openapi.json`
- [ ] 1.4 Adjuntar, `PATCH …/requisitos/{r}` y `confirmar-pendientes` escriben con `escribir_en_borrador`
- [ ] 1.5 El cierre de `extraccion` y `validacion` no escribe en una licitación publicada (`Cierre.descartado` y evento)
- [ ] 1.6 ADR-008 §3.5 y etiqueta de `cambios_concurrentes` en la interfaz

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_publicacion_atomica.py`, con `@pytest.mark.fr("FR-01")` (publicar) o
`fr("FR-20")` (decisiones) y `@pytest.mark.scenario`. Requisitos con `licitacion_con_requisitos` (`ClienteSimulado`,
sin grabaciones). Costuras de `design.md`.

- `publicacion-atomica:documento-adjuntado-mientras-se-publica` → FR-01
- `publicacion-atomica:publicacion-terminada-durante-una-subida` → FR-01
- `publicacion-atomica:decision-sobre-un-requisito-mientras-se-publica` → FR-20 (confirmar uno, descartar y
  confirmar pendientes, en los dos órdenes)
- `publicacion-atomica:nada-posterior-a-la-publicacion` → FR-01
- `publicacion-atomica:extraccion-sobre-una-licitacion-publicada` → FR-01 (el tester encola un trabajo `extraccion`
  sobre la publicada con `contenedor.trabajos.encolar` y drena)

Integración (G2, del dev): dos sesiones de SQLAlchemy contra MariaDB. Una publica y la otra adjunta o decide entre
la comprobación y el `UPDATE`, en los dos órdenes. Además, la clave foránea rechaza borrar un requisito vinculado.

## Contact set

- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/api/**`
- `backend/alembic/versions/**`
- `backend/src/secopilot/trabajos/**`
- `backend/tests/integracion/**`
- `backend/openapi.json`
- `docs/adr/ADR-008-backend-api.md`
- `frontend/src/api/cliente.ts`
- `frontend/src/etiquetas.ts`

## Contracts changed

- POST /api/v1/licitaciones/{licitacion_id}/publicar: condición `cambios_concurrentes` en `condiciones_incumplidas`
- `CondicionPublicacion`: valor `cambios_concurrentes`

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
