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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Tipo o categoría fuera del esquema.**
   - En el esquema del modelo, `tipo` y `categoria` son `str`, no enum.
   - El dominio valida cada propuesta: una con un valor fuera de la lista se descarta sola y suma en
     `requisitos_descartados`.
   - Un fallo de estructura (JSON inválido, campos que faltan) sí es `esquema_incumplido` y lleva a
     `extraccion_fallida`.
2. **Verificación de la cita.**
   - El texto de la página es la unión de sus bloques, en orden, con `\n`.
   - Se normalizan igual la página y la cita: NFKC, ` | ` → espacio, minúsculas y espacios y saltos de línea
     colapsados.
   - `bloque_id` es el bloque donde empieza la cita.
3. **Pruebas de historias anteriores.**
   - `Contenedor.en_memoria(etapas=…)` activa solo las etapas de cada prueba (`cola-trabajos`, respuesta 5). Las
     pruebas de S1-05 no ven `extraccion`.
   - El cliente del modelo por defecto en memoria es `ClienteSimulado([])`. Si se agota, lanza
     `FalloModelo("simulado_agotado")`.
4. **Fábrica y texto sembrado, fijados ahora (los escribe el dev).**
   - `pliego_sint_s1()` tiene 3 páginas.
   - Página 1: el requisito (1) del issue, tal cual, y un párrafo sin obligaciones.
   - Página 2: el requisito (2) del issue, tal cual, y una mención a la póliza de cumplimiento que no se exige al
     proponente («La entidad podrá solicitar al adjudicatario una póliza de cumplimiento.»).
   - Página 3: el sembrado de S1-07, constante `REQUISITO_SEMBRADO_S1_07` = «El proponente debe presentar la
     constancia de visita técnica al sitio de la obra.». En su página no hay nada que diga si es habilitante o
     ponderable.
   - Los dos textos del issue dejan de ser «propuestos»: son los definitivos.
5. **Huella del requisito.** SHA-256 de `f"{documento_id}|{pagina}|{normalizar(texto_literal)}"`, con la misma
   normalización de la respuesta 2.
6. **Fallos y descartes.**
   - Si una página falla tras el reintento, falla el trabajo entero, sin guardar nada del documento (es atómico).
   - Un descarte suma en `requisitos_descartados` y emite el evento `secopilot.cita_descartada` (ADR-009).
   - La evaluación local (tarea 1.7) es la fila `S1-06-extraccion` de `eval/comprobaciones-locales.md`, sin valor
     esperado.
