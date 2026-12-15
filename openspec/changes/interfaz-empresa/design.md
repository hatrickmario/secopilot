# Design: interfaz-empresa

## Context

Parte del proyecto, el cliente de la API, la sesión y `AvisoIA` que deja S1-13a (`interfaz-administracion`). Usa
las rutas de `abrir-postulacion`, `confirmar-analisis` y `valorar-requisitos`. Diseño común en
`backlog/sprints/S1-plan.md` §4.

## Public interface

- Rutas de la aplicación: `/catalogo`, `/postulaciones/:id`, `/postulaciones/:id/resultado`.
- Tras confirmar, la pantalla consulta `GET …/avance` cada 2 s hasta que termina y luego muestra
  `GET …/resultados`.
- Los requisitos sin valoración se muestran con la etiqueta de API de «Sin evidencia».

## Decisions

- **Trazabilidad**, como en S1-13a: aceptación en Vitest con el id del escenario al principio del nombre del caso,
  leída por `trace` desde el JUnit de `make frontend-test`.
- **Verificación G3**, como pide el issue: `backend/tests/e2e/test_flujo_empresa.py` recorre el mismo flujo contra
  la API y el worker con `ClienteReproductor` y la grabación de S1-11b. La lanza un ingeniero o la CI con `make e2e`.
- El flujo con navegador (Playwright) se añade a `frontend/e2e/` para `make e2e-navegador`, fuera de la CI (P5).
