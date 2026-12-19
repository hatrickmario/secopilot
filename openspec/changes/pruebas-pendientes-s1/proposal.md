# Proposal: pruebas-pendientes-s1

Issue: [EBI-149](https://linear.app/ebis-lab/issue/EBI-149) · Sprint 2 · lote 1, #6 (`backlog/sprints/S2-plan.md` §5.1).
Hallazgos 24, 29, 30 y 34 de `backlog/sprints/S1-findings.md` (Gate 2 del Sprint 1).

## Why

Cuatro hallazgos de Gate 2 dejaron sin prueba, o con una prueba lenta, comportamientos que ya existen:

- **24.** Ninguna prueba distingue, en el evento `secopilot.cita_descartada`, la página enviada al modelo de la que dijo
  el modelo. La aceptación tampoco cubre una cita de otra página.
- **29.** Si un documento desaparece entre las dos lecturas de `listar_requisitos`, la lista sale más corta que su
  `total`.
- **30.** Si una ejecución no termina, una prueba de la comprobación local tarda hasta una hora en fallar.
- **34.** Ninguna prueba del harness tiene propuestas `confirmado` ni el desempate por `orden`.

## What Changes

- Caso de aceptación de la cita de otra página, y el evento `secopilot.cita_descartada` con la página enviada y la
  propuesta.
- La lista de requisitos y su `total` salen de la misma consulta, con el nombre del documento unido.
- La espera de la comprobación local se puede fijar, y su prueba falla en segundos.
- Unitarias de `harness.informe.metricas_gold` con propuestas `confirmado` y el desempate por `orden`.

## Out of scope

- Los hallazgos 21 a 26 de extracción y validación que tocan `ia/**` (EBI-148, que va con el prompt v2 en el Sprint 3).

No toca `ai_sensitive_paths` (`servicios/extraccion.py` no lo es) ni rutas protegidas.
