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
| P1 | ¿Se mueve la fecha de cierre o se recorta el alcance? Con 117 puntos provisionales, una cadena de diez historias y los pasos humanos de grabación y HITL-4, el sprint no cabe en el 15-dic | **Mover la fecha, mismo alcance** (MJ, 15-dic). Revierte B4. La nueva fecha sale del plan de lotes (§5.5) y se escribe en el milestone. El close (S1-15) replanifica los sprints 2 a 8 con las horas reales |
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

- **Fábricas y tester.** Un commit `Role: tester` solo toca `backend/tests/aceptacion/`. Por eso las fábricas las
  escribe el dev de cada historia, con la firma y el texto que fija su `design.md`. Las pruebas del tester las
  importan y están en rojo hasta que existen.
- **Etapas activas.** `Contenedor.en_memoria(etapas=…)` activa solo las etapas que cada prueba necesita. Al cerrar un
  trabajo, la cola encola la siguiente etapa registrada (`cola-trabajos`, respuestas 4 y 5). Así la llegada de una
  etapa nueva no cambia el resultado de las pruebas de historias anteriores.
- **Umbrales y precios.** Las claves de `prompts/umbrales.yaml` y el formato de `prompts/precios.yaml` están en
  `cliente-modelo` (respuestas 5 y 6). Este punto sustituye lo que decía antes sobre los precios en
  `secopilot.config`.
- **Lectura en frío.** Cada `design.md` termina con «Respuestas de la lectura en frío (DoR, 15-dic)», que manda sobre
  lo anterior del mismo archivo.

## 5. Lotes (paso 8)

Reglas de ADR-007 §8.2: van en el mismo lote las historias que comparten archivos, contratos, migraciones, rutas de
IA o `uv.lock`. `max_parallel_devs: 3` → como mucho tres lotes a la vez. Puntos provisionales.

### 5.1 Lote 1 · backend (serie, 15 historias, 102 puntos)

Comparten `backend/alembic/versions/`, `backend/openapi.json`, `secopilot.contrato`, el `Contenedor`, el
`conftest.py` de aceptación y `uv.lock`; seis tocan además `ia/**` o `prompts/**`. Por eso van en serie, en este
orden, cada una sobre la anterior ya fusionada.

| # | Historia | Pts | IA (HITL-4) | Paso humano que la detiene |
|---|---|---|---|---|
| 1 | S1-16 · EBI-116 · Cliente del modelo | 5 | Sí | Revisión HITL-4 (sin grabación real) |
| 2 | S1-02 · EBI-41 · Sesión y dos perfiles | 8 | No | — |
| 3 | S1-12a · EBI-100 · Cola, worker y avance | 8 | No | — |
| 4 | S1-03 · EBI-43 · Borrador desde SECOP II | 8 | No | Grabaciones de SECOP II en el PR de planning |
| 5 | S1-12b · EBI-133 · Registro y trazas | 5 | No | — |
| 6 | S1-04 · EBI-44 · Adjuntar PDF | 8 | No | — |
| 7 | S1-05 · EBI-66 · Leer PDF | 8 | Sí | Fila S1-05 de `make comprobar-local` |
| 8 | S1-06 · EBI-69 · Extraer requisitos | 8 | Sí | `make grabar` y extracción manual |
| 9 | S1-07 · EBI-72 · Validación por agente | 8 | Sí | `make grabar` |
| 10 | S1-08 · EBI-75 · Pendientes y publicar | 5 | No | — |
| 11 | S1-09a · EBI-94 · Repositorio de empresa | 5 | No | — |
| 12 | S1-09b · EBI-131 · Indexar el repositorio | 8 | Sí | Revisión HITL-4 (`Embebedor` determinista en pruebas) |
| 13 | S1-10 · EBI-96 · Postulación y evidencias | 5 | No | — |
| 14 | S1-11a · EBI-98 · Confirmar el análisis | 5 | No | — |
| 15 | S1-11b · EBI-132 · Valorar dos requisitos | 8 | Sí | `make grabar` y fila S1-11b de `make comprobar-local` |

S1-16 va primera porque crea `prompts/umbrales.yaml` (§4), que leen S1-04 y siguientes. S1-12a va antes de S1-03
porque S1-03 no la necesita pero S1-04 sí, y así S1-03 y S1-12b quedan juntas en la migración. S1-09a puede
adelantarse a S1-06 si el lote espera una grabación: es el único cambio de orden permitido sin replanificar, y el
orquestador lo anota en `S1-status.md`.

### 5.2 Lote 2 · interfaz (serie, 2 historias, 13 puntos)

Solo `frontend/**` y `backend/tests/e2e/**`; no comparte archivos con el lote 1.

| # | Historia | Pts | Empieza cuando |
|---|---|---|---|
| 1 | S1-13a · EBI-113 · Proyecto, sesión y administración | 8 | S1-08 fusionada (lote 1, #10) |
| 2 | S1-13b · EBI-134 · Flujo de empresa | 5 | S1-11b fusionada (lote 1, #15) |

### 5.3 Lote 3 · harness (1 historia, 8 puntos)

Solo `backend/src/secopilot/harness/**`. Comparte el paquete con `comprobaciones_locales` de S1-04, en otro
archivo.

| # | Historia | Pts | Empieza cuando |
|---|---|---|---|
| 1 | S1-14 · EBI-114 · Harness v0 | 8 | S1-04, S1-07 y S1-12b fusionadas (lote 1, #9) |

### 5.4 Dependencias entre lotes y paralelismo

Las tres dependencias de arriba son las únicas entre lotes. El lote 1 corre desde el principio; los lotes 2 y 3
se lanzan cuando su historia bloqueante se fusiona. Nunca hay más de tres lotes a la vez.

### 5.5 Nueva fecha (P1)

**Sprint 1: 14 a 22 de diciembre** (antes, 15 de diciembre). Supuestos, que el close compara con lo real:

- HITL-1 de este PR el 16-dic y el run desde ese día.
- El lote 1 es el camino crítico: 15 historias en serie, unas tres fusionadas por día contando Gate 2 y las
  esperas humanas (tres `make grabar`, seis revisiones HITL-4 y dos filas de `make comprobar-local`). Termina hacia
  el 20-dic.
- El lote 2 acaba un día después que el lote 1 (S1-13b, 21-dic). El lote 3 cabe en paralelo hacia el 18-dic.
- Close (S1-15) el 22-dic, con `make eval` en la máquina del ingeniero.

Los Sprints 2 a 8 no se mueven en este PR: el close de S1-15 los replanifica con las horas reales (P1).

## 6. DoR por issue (paso 9)

La lectura en frío la hicieron seis subagentes nuevos, sin el contexto del planning. Cada uno leyó tres issues y sus
changes. Hicieron unas cien preguntas, más de la mitad bloqueantes, y todas tienen respuesta:

- en la sección «Respuestas de la lectura en frío» del `design.md` de cada change;
- en un comentario en cada issue de Linear, que enlaza esa sección.

Los puntos de la DoR (ADR-007 §7.1) son:

1. Feature padre.
2. Criterios observables.
3. Dependencias.
4. Change validado.
5. Datos de prueba.
6. Spike.
7. Tipo y estimación.
8. Paralelismo.
9. Lectura en frío.

El punto 4 se cumple cuando el otro ingeniero aprueba este PR.

| Issue | Change | Pts | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Resultado |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1-16 · EBI-116 | cliente-modelo | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #1 | ✓ | Listo tras HITL-1 |
| S1-02 · EBI-41 | sesion-perfiles | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #2 | ✓ | Listo tras HITL-1 |
| S1-12a · EBI-100 | cola-trabajos | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #3 | ✓ | Listo tras HITL-1 |
| S1-03 · EBI-43 | borrador-desde-secop | 8 | ✓ | ✓ | ✓ | PR | **✗** | — | ✓ | Lote 1, #4 | ✓ | **No listo:** falta la grabación de SECOP II (punto 5) |
| S1-12b · EBI-133 | registro-ejecuciones | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #5 | ✓ | Listo tras HITL-1 |
| S1-04 · EBI-44 | adjuntar-pdf | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #6 | ✓ | Listo tras HITL-1; el revisor confirma la lectura del gold set (respuesta 2) |
| S1-05 · EBI-66 | leer-pdf | 8 | ✓ | ✓ | ✓ | PR | ✓ | S0-05 hecho | ✓ | Lote 1, #7 | ✓ | Listo tras HITL-1 |
| S1-06 · EBI-69 | extraer-requisitos | 8 | ✓ | ✓ | ✓ | PR | ✓ | S0-06 hecho | ✓ | Lote 1, #8 | ✓ | Listo tras HITL-1 |
| S1-07 · EBI-72 | validar-requisitos | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #9 | ✓ | Listo tras HITL-1 |
| S1-08 · EBI-75 | publicar-licitacion | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #10 | ✓ | Listo tras HITL-1 |
| S1-09a · EBI-94 | repositorio-empresa | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #11 | ✓ | Listo tras HITL-1 |
| S1-09b · EBI-131 | indexar-repositorio | 8 | ✓ | ✓ | ✓ | PR | ✓ | S0-04 hecho | ✓ | Lote 1, #12 | ✓ | Listo tras HITL-1 |
| S1-10 · EBI-96 | abrir-postulacion | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #13 | ✓ | Listo tras HITL-1 |
| S1-11a · EBI-98 | confirmar-analisis | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #14 | ✓ | Listo tras HITL-1 |
| S1-11b · EBI-132 | valorar-requisitos | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #15 | ✓ | Listo tras HITL-1 |
| S1-13a · EBI-113 | interfaz-administracion | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 2, #1 | ✓ | Listo tras HITL-1; el agente necesita llegar a `registry.npmjs.org` |
| S1-13b · EBI-134 | interfaz-empresa | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 2, #2 | ✓ | Listo tras HITL-1 |
| S1-14 · EBI-114 | harness-v0 | 8 | ✓ | ✓ | ✓ | PR | **✗** | — | ✓ | Lote 3 | ✓ | **No listo:** faltan las grabaciones de SECOP II (la de la demo y `SINT-HUMO-001`) |

Las dos historias que no están listas dependen del
mismo dato: dónde están las respuestas del spike S0-07. Cuando lleguen a `backend/tests/grabaciones/secop/` en este
PR, pasan a «Listo». Hasta entonces, el lote 1 puede empezar con S1-16, S1-02 y S1-12a, porque no dependen de
S1-03.
