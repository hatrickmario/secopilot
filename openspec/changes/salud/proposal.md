# Proposal: salud

Issue: [EBI-122](https://linear.app/ebis-lab/issue/EBI-122) · Sprint `S0-boot` (ADR-007 §15.1, paso 3)

## Why

`S0-boot` necesita una historia trivial que recorra la factory de punta a punta: planning aprobado, pruebas en
rojo del tester, implementación del dev, Gate 1 y Gate 2, merge y close abreviado. El endpoint de salud del
ADR-008 §3.5 es esa historia: no tiene lógica de producto y deja el primer contrato del OpenAPI.

## What Changes

- La aplicación FastAPI de `secopilot.api`, con prefijo `/api/v1`.
- `GET /api/v1/salud`, perfil `publico`, que responde `{"estado": "ok"}`.
- La exportación del OpenAPI (`python -m secopilot.api.exportar_openapi`) y el primer `backend/openapi.json`.

## Out of scope

- Comprobar MariaDB, S3 o Qdrant desde la salud: lo hace `make humo`.
- Arrancar la API y el worker en `make humo` (S1-12).
- La sesión y la autenticación de `/api/v1/openapi.json` (S1-02).
