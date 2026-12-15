# Design: confirmar-analisis

## Context

ADR-008 §3.4 (al confirmar se fijan requisitos y vínculos), §3.5 (rutas) y §3.7 (ámbito `postulacion`, efecto del
fallo de `valoracion`). PRD §5.2 (estados). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `POST /api/v1/postulaciones/{postulacion_id}/confirmar` (empresa) → 202 `{"ejecucion_id"}`. Si ya está `enviada`:
  409 `postulacion-enviada`.
- Con la postulación `enviada`, `PUT` y `POST` de evidencias dan 409 `postulacion-enviada`.
- `GET /api/v1/postulaciones/{postulacion_id}/resultados` → `{"elementos": [Resultado], "total"}`. `Resultado`:
  `{"requisito_id", "estado": "cumple" | "no_cumple" | "insuficiente" | "sin_evidencia" | "incierto" |
  "no_analizado" | null, "explicacion", "cita_requisito", "cita_evidencia": {"documento_id", "pagina", "texto"} |
  null, "origen": "ia" | "regla" | null, "causa_fallo": str | null, "subcondiciones": [...]}`. `null` mientras el
  trabajo no termina.
- `secopilot.dominio.cumplimiento.estado_sin_modelo(evidencias: int) -> EstadoCumplimiento | None`: `sin_evidencia`
  si no hay evidencias; `None` si hay que valorar.
- `secopilot.trabajos.etapas.valoracion`: función registrada de la etapa. Llama a un `Valorador` (`Protocol`) que
  S1-11b implementa con el modelo; en esta historia el `Contenedor` lo resuelve con `ClienteSimulado`.
- `Postulacion.sin_evidencia` ya lo da `abrir-postulacion`; antes de confirmar la interfaz lo muestra.

## Decisions

- Un fallo del valorador agotados sus reintentos deja el trabajo `fallido` y el resultado `no_analizado` con su
  causa; nunca otro estado.
- «Sin evidencia» lo decide la política sin encolar llamada al modelo: el trabajo de `valoracion` termina `hecho`
  con `origen = regla`.
