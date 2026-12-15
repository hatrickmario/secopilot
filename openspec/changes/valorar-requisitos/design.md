# Design: valorar-requisitos

## Context

ADR-003 §2.2 (parámetros congelados), ADR-008 §3.11 (cliente, `Reordenador`, grabaciones), PRD §5.2, §5.3 y §6.
Se apoya en `confirmar-analisis` (etapa y política), `indexar-repositorio` (índice) y `extraer-requisitos` (pliego
sintético). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `prompts/valoracion/v1/sistema.md` y `esquema.json`: `{"estado_propuesto": "cumple" | "no_cumple" |
  "insuficiente" | "incierto", "explicacion", "cita_requisito", "cita_evidencia": {"fragmento_id", "texto"},
  "confianza": number, "subcondiciones": [{"nombre": "objeto_relacionado", "resultado": "relacionado" |
  "no_relacionado" | "indeterminado", "explicacion", "cita": {"fragmento_id", "texto"}}]}`.
- `secopilot.dominio.cumplimiento.estado_final(propuesta, citas_verificadas: bool, es_compuesto: bool) ->
  (EstadoCumplimiento, motivo)`: si alguna cita no se verifica, nunca `cumple`; si el requisito es compuesto (la
  experiencia), como mucho `incierto` con el motivo «faltan subcondiciones por valorar».
- `secopilot.ia.reordenador.Reordenador(Protocol)`: `reordenar(consulta, fragmentos) -> list[Fragmento]`;
  `ReordenadorBge` (real, extra `modelos`) y `ReordenadorDeterminista` (solapamiento léxico, ADR-008 §3.11).
- `Resultado` (de `confirmar-analisis`) se rellena con `origen = "ia"`, `confianza` y `subcondiciones`.

## Decisions

- El requisito de experiencia se marca compuesto por su categoría `experiencia`; en este sprint es la única regla.
- Los fragmentos se ordenan antes del prompt por puntuación redondeada a 4 decimales y, a igualdad, por id (ADR-008
  §3.11), para que la huella de la grabación sea estable.
- Escenarios verosímiles con `ClienteReproductor` y `usa_modelo`; defensas con `ClienteSimulado`. Cuando prompt y
  esquema estén listos, el agente se detiene y pide `make grabar`.
- La fila de S1-11b en `eval/comprobaciones-locales.md` (documentos de CO1.RPL.4734927) no tiene valor esperado: la
  lanza un ingeniero y su resultado solo se informa. Es la evaluación local de HITL-4 de esta historia.
