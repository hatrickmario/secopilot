# Design: borrador-desde-secop

## Context

`docs/spikes/secop-ficha.md`: la regla única es `urlproceso.url` contiene el código, y da la columna de cada dato de
FR-28. Las respuestas reales del spike están en `backend/tests/grabaciones/secop/` (las copia el PR de planning,
decisión P2). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `Ficha` (contrato): `{"codigo", "nombre", "descripcion", "referencia", "entidad", "fase", "fecha_cierre",
  "presupuesto_oficial", "url"}`. Cada dato que la fuente no informa es `null`; la interfaz lo muestra como
  «No informado».
- `GET /api/v1/secop/procesos?codigo=CO1.NTC.10633812` (administración) → 200 `{"fichas": [Ficha]}`, una por fila
  de la fuente que contiene el código exacto. Sin filas: 404 problema `proceso-no-encontrado`. Fuente caída o
  timeout: 502 problema `fuente-no-disponible`.
- `POST /api/v1/licitaciones` (administración) con `{"codigo": str, "ficha": Ficha}` → 201 `Licitacion` en estado
  `borrador`. Si el código ya tiene licitación: 200 con la existente, sin crear otra.
- `GET /api/v1/licitaciones` → `{"elementos": [LicitacionResumen], "total"}`; administración ve borradores y
  publicadas, una empresa solo publicadas (vía `CatalogoPublicado`).
- `GET /api/v1/licitaciones/{licitacion_id}` → `Licitacion`; una empresa recibe 404 si está en borrador.
- `ClienteSecopReproductor(directorio)` lee `<directorio>/<codigo>.json` (la respuesta tal cual de la fuente).
  Un código sin archivo se comporta como «no encontrado»; el archivo `fuente-caida.json` no existe: la caída se
  prueba con un `ClienteSecop` de prueba que lanza `FuenteNoDisponible`.

## Decisions

- **Varias fichas o ninguna.** S0-07 midió una fila por código en los cinco procesos y dejó sin completar qué hacer
  con varias. Se aplica el criterio del issue: con varias filas, administración ve la lista y elige; no se crea
  nada hasta que elige. Con ninguna, 404. Se anota en `docs/spikes/secop-ficha.md`.
- El escenario de varias fichas usa una respuesta de la fuente construida en la prueba con datos `SINT-`, no una
  grabación real, porque no hay ninguna con varias filas.
- La regla de una licitación por código se apoya en un índice único sobre `codigo`.
