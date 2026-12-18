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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **G3 de administración: sí.**
   - Esta historia crea `backend/tests/e2e/conftest.py`, que levanta la API y el worker como subprocesos sobre los
     servicios de `compose.test.yml`. Usa `SECOPILOT_CLIENTE_MODELO=reproducir` y `SECOPILOT_CLIENTE_SECOP=reproducir`
     y crea las cuentas con `crear_cuenta --desarrollo`.
   - También crea `backend/tests/e2e/test_flujo_administracion.py`.
   - El Contact set y la lista de pruebas se amplían con `backend/tests/e2e/**`. Lo ejecuta un ingeniero o la CI con
     `make e2e`.
2. **Paquetes.**
   - Los de P5, más `@types/react` 19.3.3 y `@types/react-dom` 19.3.0 (solo tipos; última versión estable publicada
     antes del 8-dic).
   - Sin enrutador: `frontend/src/rutas.ts` usa la History API, en unas 40 líneas.
   - Si el sandbox del agente no llega a `registry.npmjs.org`, el agente para y lo anota como hallazgo.
   - DoD de las historias de interfaz: `make test` y `make frontend-test`.
3. **Issue.** S1-13a ya no depende de S1-11a: se quita el bloqueo con EBI-98, y «Recibe» y «Deja» se ajustan a la
   mitad «a».
4. **API simulada.** Las respuestas viven en `frontend/src/aceptacion/fixtures/*.json`, escritas a mano a partir de
   `backend/openapi.json`. `fetch` se sustituye con `vi.stubGlobal`. No hay MSW.
5. **Etiquetas.** `frontend/src/etiquetas.ts` traduce cada valor de la API (tipo, categoría y estados) a su etiqueta
   del PRD (§5.1, §5.2 y ADR-008 §3.7). Un valor sin etiqueta se muestra tal cual.
6. **Playwright** (`make e2e-navegador`, del ingeniero).
   - Antes hacen falta `make up`, la API y el worker en modo `reproducir` y `make cuentas`.
   - La prueba inicia sesión con `SECOPILOT_CLAVE_ADMIN` y usa `CO1.NTC.10633812` con su grabación.
   - El PDF lo genera el objetivo antes de lanzar Playwright desde `tests.fabricas.pdf.pliego_sint_s1()` y lo
     guarda en un directorio temporal, que pasa en `SINT_PLIEGO`.
   - Vitest excluye `e2e/**`.
7. **Tras iniciar sesión.** Administración va a `/licitaciones` y empresa a `/catalogo`. Un perfil que abre una ruta
   del otro vuelve a su inicio.
