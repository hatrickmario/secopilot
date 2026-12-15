# Proposal: cola-trabajos

Issue: [EBI-100](https://linear.app/ebis-lab/issue/EBI-100) · S1-12a · Sprint 1 (mitad «a» de S1-12, decisión P4)

## Why

Sin trabajo en segundo plano, un pliego de 100 páginas bloquea la petición. La cola va antes que las etapas que
orquesta para que cada etapa se escriba una sola vez (ADR-008 §3.7).

## What Changes

- Tabla `trabajos` (migración) y el worker `python -m secopilot.trabajos.worker`, con reclamo por `SKIP LOCKED`,
  latido, `huella_trabajo` única, reintentos hasta `intentos_max` y estado `fallido` con causa.
- Registro de etapas: cada historia posterior registra la suya con `registrar_etapa`.
- Estados de trabajo y de documento con su nombre de API (ADR-008 §3.7).
- Avance por ámbito, por sondeo y con ETag.
- `drenar(contenedor)` para ejecutar la cola en el mismo hilo en las pruebas de G1 (diseño común).

## Out of scope

- Las etapas: cada una la registra su historia. El registro de ejecuciones y las trazas (S1-12b).
- Cancelar o priorizar trabajos. La concurrencia del modelo más allá de ADR-008 (Sprint 5). Reanálisis (S7-02).
