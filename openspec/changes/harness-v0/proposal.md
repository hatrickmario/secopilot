# Proposal: harness-v0

Issue: [EBI-114](https://linear.app/ebis-lab/issue/EBI-114) · S1-14 · Sprint 1. Hipótesis H1.

## Why

Mide la extracción y la validación (FR-26) por la misma API que usa la interfaz, con sesión de administración
(FR-27). Da la cifra real de requisitos por pliego y la duración de cada etapa para el close.

## What Changes

- `secopilot.harness`: cliente HTTP de la API, emparejamiento (PRD §7.2 y la medida de solape del issue), métricas e
  informe.
- `make eval PROCESO=<código>` (objetivo que deja el PR de planning, P2): entorno propio por ejecución, sesión de
  administración, borrador con la respuesta guardada, adjunta el pliego, espera, mide y escribe el informe.
- Gold opcional (P3): si hay gold para un tramo, el informe da precisión, recall y exactitud de tipo y categoría
  en ese tramo; si no, da recuentos, validación y coincidencia entre dos ejecuciones, y dice que falta el gold.
- `make humo` corre el harness sobre un proceso `SINT-` con `ClienteReproductor` (G6).

## Out of scope

- Intervalos de confianza (S3-08). Estados y varios perfiles (S5-08). Umbral de aceptación: solo se informa.
