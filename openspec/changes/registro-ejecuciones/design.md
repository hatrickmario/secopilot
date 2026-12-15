# Design: registro-ejecuciones

## Context

ADR-008 §3.10 (`llamadas_modelo`), §3.12 (qué guarda cada análisis) y §3.16 (trazas); ADR-009 §3 (modelo de
trazas). El cliente del modelo ya devuelve los datos de cada llamada (`cliente-modelo`).

## Public interface

- Una ejecución nace cuando se encola el primer trabajo de un ámbito con una versión nueva (`version_extraccion` o
  `version_analisis`) y termina cuando ninguno de sus trabajos queda `pendiente` ni `en_curso`.
- `GET /api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}` (administración) → `Ejecucion`:
  `{"id", "commit", "modelos": [str], "prompts": {prompt_id: version}, "hash_prompts", "parametros": {},
  "inicio", "fin", "duracion_s", "etapas": [{"etapa", "elementos", "duracion_s", "reintentos", "fallidos"}],
  "tokens_entrada", "tokens_salida", "coste_usd", "precios_fecha"}`.
- `GET /api/v1/licitaciones/{licitacion_id}` añade el campo opcional `ultima_ejecucion_id`.
- Atributos de traza: span raíz `trabajo {etapa}` con link al `traceparent` de la fila, `session.id` = id del ámbito y
  `secopilot.ambito`, `secopilot.etapa`, `secopilot.trabajo_id`, `secopilot.owner_id`. Ningún atributo con texto.

## Decisions

- El coste se calcula con los precios de la configuración (`PRECIOS_MODELO`, `PRECIOS_FECHA`). No van en `prompts/umbrales.yaml` para no tocar `ai_sensitive_paths` (HITL-4) en una historia sin IA.
- La traza a MLflow solo se comprueba en `make humo-observabilidad` (G6); las pruebas corren con
  `OTEL_SDK_DISABLED=true` y comprueban los spans con el exportador en memoria del SDK.
- `GET /api/v1/licitaciones/{licitacion_id}` lo crea S1-03, así que esta historia va después de S1-03 en el lote.
