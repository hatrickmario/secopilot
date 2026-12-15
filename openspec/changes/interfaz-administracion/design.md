# Design: interfaz-administracion

## Context

ADR-004 (React, TypeScript, Vite), ADR-008 §3.8 (cookie del mismo origen por el proxy de Vite, `X-Requested-With`) y
§3.9 (avance por sondeo). Herramientas aprobadas en P5. Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `make frontend-test` (`npm ci && npx vitest run --reporter=junit --outputFile=…`) y `make e2e-navegador`
  (Playwright contra la API y el worker locales). Los dos objetivos los deja el PR de planning (P2).
- Rutas de la aplicación: `/entrar`, `/licitaciones`, `/licitaciones/nueva`, `/licitaciones/:id`.
- `frontend/src/api/cliente.ts`: los tipos de la API se escriben a mano a partir de `backend/openapi.json`; generarlos
  exigiría una dependencia que P5 no aprobó.
- El aviso de IA es el componente `AvisoIA`, con el texto «El contenido que cargas se envía a servicios externos de
  IA. No cargues documentos confidenciales.».

## Decisions

- **Trazabilidad.** El check `trace` lee el JUnit de G1. Las pruebas de aceptación de la interfaz son de Vitest con
  la API simulada a partir de respuestas fijas, y cada una lleva el id del escenario al principio de su nombre:
  `it("[interfaz-administracion:<slug>] …")`. El PR de planning amplía `tools/trace_check.py` para leer ese prefijo
  del nombre del caso, y añade a la CI un trabajo que ejecuta `make frontend-test` y pasa su JUnit a `trace`.
- Las pruebas de Playwright (`frontend/e2e/`) recorren el mismo flujo contra la API real con `ClienteReproductor`;
  las lanza un ingeniero con `make e2e-navegador` y no entran en la CI en este sprint (P5).
- El sondeo del avance es cada 2 s mientras haya trabajos pendientes o en curso.
