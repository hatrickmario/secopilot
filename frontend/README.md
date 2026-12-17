Interfaz web en React, TypeScript y Vite (tecnología: ADR-004; ubicación de la carpeta: propuesta del backlog, S0-01).

Versiones fijadas en `package-lock.json` (P5 del planning del Sprint 1). Node 22.22.2 o posterior (lo pide jsdom).

| Comando | Para qué |
|---|---|
| `make frontend-test` (desde la raíz) | `npm ci` y las pruebas de Vitest. Las de aceptación llevan `[<change>:<slug>]` al principio del nombre (check `trace`) |
| `npm run dev` | Servidor de desarrollo en `http://127.0.0.1:5173`; `/api` va por el proxy a `SECOPILOT_API_URL` (por defecto `http://127.0.0.1:8000`) |
| `npm run tipos` | Comprobación de tipos con `tsc` |
| `make e2e-navegador` (desde la raíz) | Playwright contra la API y el worker locales. Lo lanza un ingeniero; no entra en la CI en el Sprint 1 |
