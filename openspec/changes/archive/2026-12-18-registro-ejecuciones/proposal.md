# Proposal: registro-ejecuciones

Issue: [EBI-133](https://linear.app/ebis-lab/issue/EBI-133) · S1-12b · Sprint 1 (mitad «b» de S1-12, decisión P4)

## Why

Sin registro, una ejecución no se puede reproducir ni medir (PRD §8). S1-14 saca de aquí el número de requisitos y
los segundos por requisito.

## What Changes

- Tablas `ejecuciones` y `llamadas_modelo` (migración). Cada ejecución guarda commit, modelos, versión de los prompts,
  hash de `prompts/`, parámetros, duración y elementos por etapa, reintentos, tokens y coste.
- Precios por token en la configuración (`secopilot.config`, `PRECIOS_MODELO` y `PRECIOS_FECHA`), con su fecha.
- Trazas OpenTelemetry del worker hacia MLflow con el modelo de ADR-009 §3: `traceparent` guardado al encolar y span
  raíz `trabajo {etapa}` enlazado a él.
- `GET /api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}` para que el harness lea el registro.
- `make humo` arranca la API y el worker y comprueba la salud (preparado en `tools/humo.py` por el PR de planning,
  decisión P2).

## Out of scope

- Las etapas. Decidir la concurrencia (Sprint 5).
