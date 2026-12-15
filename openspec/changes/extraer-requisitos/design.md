# Design: extraer-requisitos

## Context

PRD §5.1 (tipo y categoría) y §6 (texto literal y cita obligatorios; se extrae lo que el documento exige). ADR-008
§3.11 (cliente y grabaciones) y §3.13 (fábricas). Esquema de `docs/spikes/extraccion.md`. Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- `prompts/extraccion/v1/sistema.md`, `prompts/extraccion/v1/esquema.json` y `prompt_id` `extraccion`, versión `v1`.
  El esquema pide `requisitos: [{texto_literal, pagina, tipo, categoria}]` con los enum de tipo (`habilitante`,
  `documento_obligatorio`, `criterio_ponderable`, `especificacion_tecnica`) y categoría (`juridica`, `financiera`,
  `tecnica`, `experiencia`, `equipo_de_trabajo`, `documental`).
- `Requisito` (contrato): `{"id", "documento_id", "texto_literal", "pagina", "bloque_id", "tipo", "categoria",
  "estado_revision", "huella"}`. `estado_revision` nace `null` en esta historia; S1-07 lo rellena.
- `GET /api/v1/licitaciones/{licitacion_id}/requisitos?documento_id=&limite=&desplazamiento=` (administración;
  empresa si está publicada) → `{"elementos": [Requisito], "total"}`.
- `Documento` añade `requisitos_descartados: int` (citas que no se verificaron).
- `backend/tests/fabricas/pdf.py`: `pliego_sint_s1()` → `SINT-pliego.pdf` de 3 páginas con los dos requisitos de
  S1-11b (texto literal en el issue EBI-69), un párrafo sin obligaciones, una mención a un documento que no se
  exige y un requisito sembrado para S1-07 cuyo tipo no se desprende de su página (texto que fija el tester de
  S1-06 y anota en `tasks.md`).

## Decisions

- La extracción se pide por página con los bloques de la página, en orden, para que `pagina` y la cita sean
  verificables. La huella del requisito es SHA-256 del texto literal normalizado y su localizador (ADR-008 §3.5).
- Normalización para la verificación de la cita: minúsculas, espacios y saltos de línea colapsados. Nada más.
- Pruebas: las defensas con `ClienteSimulado`; los escenarios sobre el pliego sintético con `ClienteReproductor`,
  marcados `@pytest.mark.usa_modelo`. Cuando prompt y esquema estén listos, el agente se detiene y pide `make
  grabar` (HITL-4). La grabación la sube un ingeniero a `backend/tests/grabaciones/extraccion/`.
