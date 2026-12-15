# S1 · Plan

Planning del Sprint 1 (S1-01, [EBI-39](https://linear.app/ebis-lab/issue/EBI-39)), en `planning/S1`. Modo de
orquestación: B (`.factory/profile.yaml`). **Borrador:** las secciones marcadas «pendiente» se cierran con las
respuestas de MJ (paso 3) antes del PR.

Objetivo del milestone: un proceso real recorre todo el flujo con lo mínimo de cada paso. Administración crea el
borrador con el código de SECOP II, se extraen y validan los requisitos y se publica. Una empresa abre su postulación,
asocia evidencias y recibe el estado citado de dos requisitos.

## 1. Entradas leídas

- Milestone «Sprint 1» de Linear: 6 Features (EBI-11 a EBI-16), 16 elementos (S1-01 a S1-16) y los 8 hallazgos de
  S0-boot (EBI-123 a EBI-130). Ningún issue del milestone tiene comentarios a 2026-12-15.
- PRD 1.6, `docs/workflows/tender-management.md`, ADR-007 §7.1, §8.2 y §8.4, ADR-008 completo, ADR-004,
  `docs/adr/decisiones-sprint-0.md`, `docs/proceso/dor-dod.md`, `docs/spikes/secop-ficha.md`.
- `S0-lessons.md` (L1 a L6), `S0-review.md` (B1 a B6) y `S0-findings.md`.

## 2. Revisión de cada historia (paso 2)

«Toca» resume los bounded contexts del perfil y las rutas compartidas que deciden los lotes (§8.2). «IA» dice si
toca `ai_sensitive_paths` o `ai_sensitive_packages` y por tanto necesita HITL-4. «Protegidas» lista las rutas de
`protected_paths` que el issue pide tocar: un agente no puede tocarlas en el run (ver §3, pregunta P2).

| Issue | Criterios observables | Depende de | Toca | Contratos | IA | Protegidas | Puntos (propuesta) |
|---|---|---|---|---|---|---|---|
| S1-02 · EBI-41 · Sesión y dos perfiles | Sí (5) | S1-01 | api, contrato, servicios, dominio, persistencia; **primera migración** (`cuentas`, `sesiones`) | `/sesion` (POST, GET, DELETE); 401/403 en todas | No | `Makefile` (`make cuentas`), `tests/contrato/test_openapi.py` (no protegida) | 8 |
| S1-03 · EBI-43 · Borrador desde SECOP II | Sí (6); falta la regla de «varias fichas» (S0-07 no la completó) | S1-02 | api, contrato, servicios, persistencia (migración `licitaciones`), cliente de la fuente (¿`lectores`?, P5) | `/secop/procesos`, `/licitaciones` (POST, GET), `/licitaciones/{l}` (GET) | No | `backend/tests/grabaciones/secop/**` | 8 |
| S1-04 · EBI-44 · Adjuntar PDF | Sí (6) | S1-03, S1-12 | api, contrato, servicios, persistencia (migración `documentos`, S3) | `/licitaciones/{l}/documentos` (POST, GET) | No | `Makefile` (`make comprobar-local`), `eval/comprobaciones-locales.md`, `prompts/umbrales.yaml` (HITL-4) | 8 |
| S1-05 · EBI-66 · Leer PDF a bloques | Sí (6) | S1-04, S1-12 | lectores, trabajos (etapa `lectura`), persistencia (migración `bloques`) | Estado de documento en `GET …/documentos` | **Sí** (`lectores/**`, `pdfplumber` en `uv.lock`) | `eval/comprobaciones-locales.md` | 8 |
| S1-06 · EBI-69 · Extraer requisitos | Sí (6) | S1-05, S1-16 | ia (prompt), trabajos (`extraccion`), dominio (cita), persistencia (migración `requisitos`), fábricas `SINT-pliego.pdf` | `GET /licitaciones/{l}/requisitos` | **Sí** (`prompts/**`, `ia/**`; grabación nueva) | `backend/tests/grabaciones/**` (la hace una persona) | 8 |
| S1-07 · EBI-72 · Validación por agente | Sí (5) | S1-06 | ia (prompt), trabajos (`validacion`), dominio (regla de estado) | Estado de revisión y motivo en `…/requisitos` | **Sí** (grabación nueva) | `backend/tests/grabaciones/**` | 8 |
| S1-08 · EBI-75 · Resolver pendientes y publicar | Sí (5) | S1-07, S1-12 | api, contrato, servicios, dominio, persistencia | `PATCH …/requisitos/{r}`, `POST …/confirmar-pendientes`, `POST …/publicar` | No | — | 5 |
| S1-09 · EBI-94 · Repositorio de empresa | Sí (5) | S1-02, S1-05 | api, contrato, servicios, persistencia (migración, S3, **Qdrant**), ia (`Embebedor`), lectores (reusa), trabajos (`indexacion`) | `/repositorio/documentos` (POST, GET) | **Sí** (`ia/**`) | `eval/comprobaciones-locales.md` | **13: dividir** (P4) |
| S1-10 · EBI-96 · Postulación y evidencias | Sí (5) | S1-08, S1-09 | api, contrato, servicios, persistencia (migración `postulaciones`, `vinculos`) | `/postulaciones`, `/postulaciones/{p}`, `…/evidencias` (PUT, POST) | No | — | 5 |
| S1-11 · EBI-98 · Analizar dos requisitos | Sí (7) | S1-10, S1-12, S1-06 | ia (prompt, `Reordenador`), trabajos (`valoracion`), dominio (política de estado), servicios, api, persistencia | `POST …/confirmar`, `GET …/resultados`, `GET …/avance` | **Sí** (grabación nueva) | `backend/tests/grabaciones/**`, `eval/comprobaciones-locales.md` | **13: dividir** (P4) |
| S1-12 · EBI-100 · Cola, worker y registro | Sí (7) | S1-01 | trabajos, persistencia (migración `trabajos`, `ejecuciones`, `llamadas_modelo`), dominio (estados), api (avance) | Avance con ETag (forma genérica) | No | `tools/humo.py`, `Makefile` (`humo` arranca API y worker) | **13: dividir** (P4) |
| S1-13 · EBI-113 · Interfaz mínima | Sí (4); faltan las herramientas de prueba (criterio de S1-01) | S1-08, S1-11 | `frontend/**` (proyecto nuevo), `backend/tests/e2e/**` | Consume la API; no la cambia | No | `Makefile` (objetivos del frontend), `.github/**` (CI del frontend) | **13: dividir** (P4) |
| S1-14 · EBI-114 · Harness v0 | Sí (7); B1 pendiente | S1-06, S1-07, S1-12, ~~S0-08~~ (B1) | harness, contrato | Ninguno | No (lee la API) | `Makefile` (`make eval`), `eval/**`, `tools/humo.py` | 8 |
| S1-16 · EBI-116 · Cliente del modelo | Sí (6) | S1-01 | ia, `prompts/umbrales.yaml` | Ninguno | **Sí** (`ia/**`, `prompts/**`) | `Makefile` (`make grabar`), `backend/tests/grabaciones/**` (grabación de ejemplo) | 5 |

S1-01 (planning) y S1-15 (close) no son de código: no llevan change ni puntos.

**Puntos.** Provisionales (`dor-dod.md`): se calibran en los closes de los Sprints 1 y 2. Suma propuesta antes de
dividir: 117 puntos en 14 historias de código. Tras dividir (P4): 18 historias, ninguna de más de 8 puntos.

### 2.1 Camino crítico

```
S1-02 → S1-03 → S1-04 → S1-05 → S1-06 → S1-07 → S1-08 → S1-10 → S1-11 → S1-13
S1-12 ──┘ (antes de S1-04)        S1-16 ──┘ (antes de S1-06)
                          S1-05 → S1-09 ──────────────┘ (antes de S1-10)
                                  S1-06 + S1-07 + S1-12 → S1-14
```

Diez historias seguidas en la cadena principal. Además, casi todas comparten `backend/alembic/versions/`,
`backend/openapi.json` y `secopilot.contrato`, así que por §8.2 van en el mismo lote aunque no dependan entre sí.
Solo S1-16 (`ia/`, sin migración ni API) y la parte pura del harness (emparejamiento de S1-14) pueden ir en un lote
aparte.

### 2.2 Valores de referencia que toca el sprint (criterio de S1-01)

| Valor | Fuente | ¿Cambia en este sprint? |
|---|---|---|
| Confianza | PRD (manda) y S7-04 | No: S1-11 la guarda sin calibrar |
| Dimensionamiento de ADR-002 | ADR-002 «Valores de referencia» | No; S1-14 trae el número real de requisitos por pliego |
| Tiempos de OCR | `docs/spikes/ocr.md` | No: el OCR entra en S2-04 |
| Latencia por requisito (14 s) | ADR-003 | Se mide en S1-12 y S1-14; se lleva al close |

### 2.3 Revisión de S0-review §4 y lecciones

- **B1 (L4):** S1-14 sin el gold del piloto: resuelto en P3.
- **B6 (L6):** S1-04, S1-07 y S1-09 no citan su sección de `docs/workflows/tender-management.md`. Cada change la
  enlaza en su `proposal.md`, y el issue la añade en sus referencias.
- **S1-02:** recoge EBI-125 (prueba «sin sesión» de salud) y EBI-127 (401 y 403 en G4).
- **L2:** el cuerpo de cada PR compara su diff con `protected_paths` antes de escribir «Rutas protegidas».

## 3. Preguntas para MJ (paso 3)

Una a una; la respuesta queda aquí.

| # | Pregunta | Respuesta |
|---|---|---|
| P1 | ¿Se mueve la fecha de cierre o se recorta el alcance? Con 117 puntos provisionales, una cadena de diez historias y los pasos humanos de grabación y HITL-4, el sprint no cabe en el 15-dic | **Mover la fecha, mismo alcance** (MJ, 15-dic). Revierte B4. La nueva fecha sale del plan de lotes (§4) y se escribe en el milestone. El close (S1-15) replanifica los sprints 2 a 8 con las horas reales |
| P2 | ¿Quién prepara las rutas protegidas que piden las historias (objetivos del `Makefile`, `tools/humo.py`, `eval/comprobaciones-locales.md`, grabaciones de SECOP II)? | **El PR de planning** (MJ, 15-dic). Una sola revisión HITL-3; los objetivos lanzan los módulos que fija cada change, y fallan hasta que la historia se fusiona |
| P3 | ¿Qué mide S1-14 sin `piloto/gold.json` (B1)? | **B1: gold opcional** (MJ, 15-dic), con una condición: la precisión y el recall de extracción se siguen midiendo a medida que avanza la anotación. `make eval` los calcula siempre que exista gold para un tramo (el del piloto, o los de S2-11 en adelante) y, si no lo hay, da los recuentos, la validación por agente y la coincidencia entre dos ejecuciones, y dice en el informe que falta el gold. S0-08 sale de los bloqueantes de S1-14 |
| P4 | ¿Se dividen así las cuatro historias de 13 puntos? | **Sí, las cuatro** (MJ, 15-dic). S1-09a (EBI-94, carga y lectura, 5) y S1-09b ([EBI-131](https://linear.app/ebis-lab/issue/EBI-131), indexación, 8, IA); S1-11a (EBI-98, confirmar y política de estado sin modelo, 5) y S1-11b ([EBI-132](https://linear.app/ebis-lab/issue/EBI-132), valoración con el modelo, 8, IA); S1-12a (EBI-100, cola, worker y avance, 8) y S1-12b ([EBI-133](https://linear.app/ebis-lab/issue/EBI-133), registro, trazas y `make humo`, 5); S1-13a (EBI-113, proyecto, sesión y administración, 8) y S1-13b ([EBI-134](https://linear.app/ebis-lab/issue/EBI-134), empresa, 5). Los criterios se reparten sin cambiar ninguno; las relaciones de bloqueo están en Linear |
| P5 | ¿Qué herramientas de prueba usa el frontend (criterio de S1-01)? | **Vitest y Playwright** (MJ, 15-dic). Versiones con la regla del ADR-008 (última estable publicada hasta el 8-dic, consultada en npm el 15-dic): react y react-dom 19.3.1, vite 8.4.1, @vitejs/plugin-react 6.3.1, typescript 7.0.2; vitest 5.1.2, @testing-library/react 16.3.3, @testing-library/user-event 14.6.14, jsdom 31.0.1; @playwright/test 1.65.2. Las fija S1-13a en `frontend/package-lock.json`. El e2e de navegador no entra en la CI en este sprint |
| P6 | ¿Puede el sprint usar los informes de evaluación de las entidades (`3-Evaluacion*/`)? | **No** (MJ, 15-dic). Ninguna historia ni comprobación local del Sprint 1 los lee |

## 4. Diseño común (paso 5)

Lo que comparten varias historias. Cada change lo cita en su `design.md` y no lo redefine.

- **Aplicación y dependencias.** `secopilot.api.app.crear_app(contenedor: Contenedor | None = None)`. `Contenedor`
  vive en `secopilot.servicios.contenedor` y reúne los repositorios, el almacén de objetos, el cliente de la fuente
  de SECOP II, el cliente del modelo y el embebedor. `Contenedor.en_memoria()` da implementaciones en memoria y
  deterministas para G1; `Contenedor.desde_config()` las reales. Lo crea S1-02 y cada historia añade sus piezas.
- **Cola en las pruebas de aceptación.** `secopilot.trabajos.worker.drenar(contenedor) -> int` ejecuta en el mismo
  hilo todos los trabajos pendientes hasta vaciar la cola y devuelve cuántos ejecutó. Lo crea S1-12a. Las pruebas de
  G1 lo llaman después de la petición que encola; el worker real corre en G2 y G3.
- **Clientes de prueba.** `backend/tests/aceptacion/conftest.py` (no protegido) da los fixtures `contenedor`,
  `cliente_anonimo`, `cliente_admin`, `cliente_sint_a` y `cliente_sint_b`, con la sesión iniciada y la cabecera
  `X-Requested-With: secopilot-web`. Lo crea el tester de S1-02; los demás testers lo amplían.
- **Fuente de SECOP II.** `ClienteSecop` (`Protocol`) en `secopilot.persistencia.secop`, con `ClienteSecopReal`
  (httpx contra datos.gov.co, regla `urlproceso.url` contiene el código, de S0-07) y `ClienteSecopReproductor`
  (lee `backend/tests/grabaciones/secop/<codigo>.json`). Se elige con `SECOPILOT_CLIENTE_SECOP`. Va en
  `persistencia` porque es una fuente de datos externa, como S3 y Qdrant, y así no cae en `lectores/**`, que
  pediría HITL-4 sin tocar la IA.
- **Migraciones.** Una por historia, en `backend/alembic/versions/`, numeradas por orden del lote. S1-02 crea la
  configuración de Alembic.
- **Errores.** RFC 9457 (`application/problem+json`) con `type` = `https://secopilot.local/problemas/<codigo>`, desde
  S1-02. Cada historia declara sus códigos en `design.md`.
- **Umbrales.** `prompts/umbrales.yaml` con los valores de ADR-008 §3.12 y §3.8 lo crea S1-16, la primera historia
  del lote. Las demás solo lo leen.
- **Fábricas `SINT-`.** `backend/tests/fabricas/pdf.py` (reportlab y Pillow) la crea S1-04 con `SINT-pliego.pdf`
  mínimo; S1-05 añade la tabla y la página sin texto; S1-06 fija el texto de los dos requisitos de S1-11b; S1-09a
  añade los certificados de `SINT-A`. reportlab 5.1.3 y Pillow 13.0.0 entran como dependencias de desarrollo en
  S1-04 (ADR-008 §3.13).

## 5. Lotes (paso 8)

Pendiente.

## 6. DoR por issue (paso 9)

Pendiente.
