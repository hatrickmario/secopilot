# Proposal: cliente-modelo

Issue: [EBI-116](https://linear.app/ebis-lab/issue/EBI-116) · S1-16 · Sprint 1

## Why

La extracción (S1-06), la validación (S1-07) y la valoración (S1-11b) llaman al modelo. Sin un cliente común, cada
etapa lo haría a su manera y las pruebas no podrían correr sin clave ni red (ADR-008 §3.11).

## What Changes

- `ClienteModelo` con cuatro implementaciones: `ClienteAnthropic`, `ClienteGrabador`, `ClienteReproductor` y
  `ClienteSimulado`, elegidas con `SECOPILOT_CLIENTE_MODELO`.
- Validación de la salida contra el JSON Schema del prompt y un reintento si no es JSON válido.
- Semáforo `MODELO_CONCURRENCIA_MAX` y datos de cada llamada (modelo, versión del prompt, tokens, duración,
  reintentos) para el registro de S1-12b.
- `prompts/umbrales.yaml` con los valores iniciales de ADR-008 §3.8 y §3.12.

## Out of scope

- Los prompts de producto (S1-06, S1-07, S1-11b). Decidir la concurrencia (S5-07). Elegir otro modelo.
- La primera `make grabar` real: la hace un ingeniero cuando S1-06 tenga su prompt.
