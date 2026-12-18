# S1 · Estado del sprint

Objetivo: un proceso real recorre todo el flujo con lo mínimo de cada paso (`S1-plan.md`).
Fechas: 14 a 18 de diciembre; close (S1-15, EBI-115) el 18-dic. Los sprints duran de 2 a 3 días (MJ, 18-dic); el
22-dic de `S1-plan.md` §5.5 quedó superado.
Estado: cerrado.
Actualizado: 2026-12-18, por MJ con la sesión del close (Claude Code). Fuente de verdad: Linear y GitHub; si este
archivo no coincide con ellos, mandan ellos y se corrige aquí.
Próxima acción: Fabián revisa y fusiona el PR de cierre (#114) con `hitl-approved`. Después, replanificar los sprints 2
a 8 con las horas reales (15 h frente a 9, +67 %, `S1-report.md`) y lanzar `/sprint-planning 2`.

## Close (18-dic)

E2E en navegador 2 de 2 y horas reales (15 h) de MJ, 18-dic; la evaluación `dev` no se midió porque aún no hay gold
anotado (S2-11). Resuelto en la rama `close/S1`: los `design.md` y la spec de «Pendiente para el close», ADR-003, 005, 007 y 008,
`ConfigS3` a `Config`, el docstring de `dc427f6`, las herramientas del tester (EBI-144), el archivo de 17 changes en
OpenSpec y la auditoría (`S1-traceability.md`). El plazo de SECOP II (#107) queda anotado en el `design.md` (peor caso
de unos 60 s). Los hallazgos y pendientes sin issue pasaron a Triage (EBI-146 a EBI-152), con los precios de Haiku 5.5 (EBI-151) y
los nombres de personas en la grabación de SECOP II (EBI-152). MJ decidió el 18-dic: los precios entran en #117, y la
grabación no quita los nombres, porque la información de SECOP II es pública (EBI-152 se propone cancelar). Linear ya tiene EBI-43 y EBI-133 en
*Done*. El caso dudoso de S1-07 y el punto 2 de #59 los decidió MJ el 17-dic (comentario en EBI-115); el punto 1 lo
resolvió #92.

## Historias

Run lanzado por MJ con `/sprint-run 1` (modo B). El lote 1 se detuvo en S1-04 (ver «Por qué se detuvo»).

| Lote | Orden | Historia | Estado | PR | Bloqueo o paso humano |
|---|---|---|---|---|---|
| 1 | 1 | S1-16 · EBI-116 · Cliente del modelo | merged | #54 | — |
| 1 | 2 | S1-02 · EBI-41 · Sesión y dos perfiles | merged | #55 | — |
| 1 | 3 | S1-12a · EBI-100 · Cola, worker y avance | merged | #56 | — |
| 1 | 4 | S1-03 · EBI-43 · Borrador desde SECOP II | merged | #57 | — |
| 1 | 5 | S1-12b · EBI-133 · Registro y trazas | merged | #58 | G6 en verde el 17-dic en el Mac de MJ sobre `713032e`: `make humo` y `make humo-observabilidad` (sin harness, que llega con S1-14) |
| 1 | 6 | S1-04 · EBI-44 · Adjuntar PDF | merged | #59 | Fila S1-04 de `make comprobar-local` |
| 1 | 7 | S1-05 · EBI-66 · Leer PDF | merged | #66 | Fila S1-05 de `make comprobar-local` (aprobación en solitario de MJ; se confirma en el close) |
| 1 | 8 | S1-06 · EBI-69 · Extraer requisitos | merged | #69 | «Evaluación local» del 16-dic en `S1-findings.md` |
| 1 | 9 | S1-07 · EBI-72 · Validación por agente | merged | #71 | «Evaluación local» del 16-dic en #71; `hitl-approved` de Fabián |
| 1 | 10 | S1-08 · EBI-75 · Pendientes y publicar | merged | #72 | Revisión de sus puntos en #72; sigue en EBI-141 (Sprint 2) |
| 1 | 11 | S1-09a · EBI-94 · Repositorio de empresa | merged | #67 | Fila S1-09a de `make comprobar-local` |
| 1 | 12 | S1-09b · EBI-131 · Indexar el repositorio | merged | #70 | — |
| 1 | 13 | S1-10 · EBI-96 · Postulación y evidencias | merged | #73 | Revisión de sus puntos en #73 |
| 1 | 14 | S1-11a · EBI-98 · Confirmar el análisis | merged | #74 | Revisión de sus puntos en #74; sigue en EBI-142 (Sprint 2) |
| 1 | 15 | S1-11b · EBI-132 · Valorar dos requisitos | merged | #76, #89 | «Evaluación local» y spike del IDF con modelos reales en #89 |
| 2 | 1 | S1-13a · EBI-113 · Proyecto, sesión y administración | merged | #94 | Análisis de sus puntos en #94 (17-dic). `make e2e-navegador` lo lanza un ingeniero |
| 2 | 2 | S1-13b · EBI-134 · Flujo de empresa | merged | #96 | Análisis de sus puntos en #96 (17-dic); el e2e de navegador usa #100 |
| 3 | 1 | S1-14 · EBI-114 · Harness v0 | merged | #95 | Puntos aprobados por MJ (17-dic). `make humo` y `make eval` pasaron en su Mac |

Otros PR del sprint:

| PR | Qué es | Estado |
|---|---|---|
| #60 | `factory/humo-import-pliego`: `tools/humo.py` importa la fábrica de PDF sin `type: ignore` | merged (devolvió G0 a verde en #59) |
| #62 | `factory/estado-sprint-en-repo`: estado del sprint versionado en el repo | merged |
| #75 | `factory/estado-s1-lote-1-pr-encadenados`: estado tras la cadena #69 a #74 | merged |
| #85 | EBI-138: una página rechazada por el modelo no descarta las demás (corrige S1-06). Pasó al Sprint 1 con 2 puntos | merged (evaluación local de MJ; `hitl-approved` lo puso MJ, autor del PR: confirmar en el close que fue la excepción en solitario de ADR-007 §5.3.1) |
| #89 | `factory/spike-idf-modelos-reales`: evaluación local de S1-11b y spike del IDF con modelos reales | merged |
| #93 | `factory/aceptacion-frontend`: `protected-diff` trata `frontend/src/aceptacion/**` como carpeta del tester (toca `tools/`, HITL-3) | merged (aprobación en solitario de MJ) |
| #100 | `factory/e2e-navegador-certificados`: `make e2e-navegador` prepara los certificados de SINT-A (punto 3 de la revisión de #96, aprobado por MJ) | merged (aprobación en solitario de MJ) |
| #106 | EBI-143 · `EBI-143/cola-trabajos`: `reclamar` repite la transacción (hasta 3 veces) cuando InnoDB la aborta por interbloqueo (1213). Pasó al Sprint 1 con 1 punto (MJ, 18-dic) | merged |
| #107 | EBI-137 · `EBI-137/borrador-desde-secop`: la consulta a SECOP II espera la respuesta hasta el plazo total de 30 s, no 10 s por fase. Pasó al Sprint 1 con 1 punto (MJ, 18-dic) | merged |
| #79 | `EBI-66/leer-pdf`: el lector lee el texto girado (hallazgo 1, corrige S1-05) | merged |
| #92 | `factory/g4-descargas-binarias`: G4 admite 2xx binarias y la descarga se declara solo binaria (#59, punto 1) | merged |
| #99 | `factory/frontend-tipos`: `make frontend-test` ejecuta `tsc --noEmit` y `vite build` (punto 3 de la revisión de #94, aprobado por MJ) | merged (aprobación en solitario de MJ) |

## PR encadenados

La cadena se fusionó entera el 17-dic: #69 y #71 (Fabián), #72 a #74, #76, #85 y #89 (MJ). No queda ningún PR abierto.

- **Migraciones.** En `master`, de `0008_fragmentos` (#70) a `0014_paginas_sin_extraer` (#85). Quien aplicara en local
  las de las ramas con la numeración anterior debe recrear la base.
- La rama `factory/integracion-s1-08-s1-09b` ya no hace falta: se puede borrar.

## Por qué se detuvo el lote 1 en S1-04

1. **`tools/humo.py:260` (ruta protegida).** Importaba `tests.fabricas.pdf.pliego_sint_s1` con
   `# type: ignore[import-not-found]`. En cuanto S1-04 crea `backend/tests/fabricas/pdf.py` (lo pide el plan §4),
   `mypy ../tools` da `unused-ignore` y `attr-defined`, y G0 queda en rojo en S1-04 y en todo lo que venga detrás.
   El arreglo está en #60. El objetivo `e2e-navegador` del `Makefile` también importa `pliego_sint_s1`.
2. **S1-05, S1-06, S1-07 y S1-11b son HITL-4** y S1-06, S1-07 y S1-11b necesitan `make grabar`. S1-09a depende de S1-05.
3. **Lotes 2 y 3** empiezan cuando S1-08 y S1-07 estén fusionadas.

## Decisiones tomadas en Gate 2 que afectan al resto del sprint

- **Sin SQLite en G1** (ADR-008 §3.14). Cada almacén es un `Protocol` en `servicios/puertos.py`, con implementación en
  memoria en `servicios/memoria.py` y la SQL en `persistencia/`. Lo pidió el revisor de diseño en S1-02.
- **G2 real en la CI.** Las historias traen pruebas en `backend/tests/integracion/` y la CI las corre contra MariaDB y
  Versity. Destaparon dos fallos reales (bajada de la migración 0001 por el error 1553 y `Result.tuples()` deprecado).
- **Propietario obligatorio** en toda lectura de tabla de producto (ADR-008 §3.4), incluida la cola.
- **El registro de la ejecución se calcula al leer** (S1-12b), no al cerrar cada trabajo, para evitar carreras.

## Decisiones de los ingenieros

- **PR #72 a #74 (MJ, 17-dic):** se fusionan con sus puntos revisados. Dos historias nuevas en Triage para el Sprint 2:
  [EBI-141](https://linear.app/ebis-lab/issue/EBI-141) (carrera entre publicar y adjuntar o decidir; una publicada
  nunca reescribe sus requisitos) y [EBI-142](https://linear.app/ebis-lab/issue/EBI-142) (quitar una evidencia
  ilegible para poder confirmar). Los dos ingenieros pueden revisar PR.
- **PR #76 y #89 (MJ, 17-dic):** el IDF compartido se mide con datos sintéticos (opción A). Con bge-m3, el reranker y
  Qdrant real cumple el criterio de salida (`spikes/idf/README.md`), con poco margen (iguales@6 = 0,905): la colección
  compartida se queda. La tarea 1.6 (e2e) de `valorar-requisitos` sale de la historia: la cubre `interfaz-empresa`.
- **PR #85 (MJ, 17-dic):** una página rechazada por el modelo queda en `paginas_sin_extraer` y se guardan las demás. Se
  sigue pudiendo publicar con páginas sin extraer; el aviso va en la historia de interfaz.
- **Grabaciones (MJ, 16-dic):** MJ autorizó que un agente lanzara `make grabar` para las pruebas de S1-06, S1-07 y
  S1-11b. La autorización no cubre otras historias.
- **Escritura del resultado de una etapa (MJ, 15-dic):** la etapa devuelve el resultado y `cerrar` lo escribe en la
  transacción que comprueba `token_reclamo` (ADR-008 §3.7). Criterio de aceptación de S1-05 (EBI-66).
- **Unidad de trabajo por petición (MJ, 15-dic):** una transacción por operación del almacén. Anotarlo en ADR-008
  §3.2 en el close.
- **PR #57 (MJ, 15-dic):** se aprueba la excepción `SINT-` para la grabación real `CO1.NTC.10633812.json`;
  `en_memoria()` siempre con el reproductor; `POST` con código existente devuelve 200 con la existente.
- **PR #58 (MJ, 15-dic):** ejecuciones de administración con `OWNER_ADMINISTRACION`; definiciones del resumen
  confirmadas (duración en reloj de pared). `reintentos_http` = 0 con el cliente real se deja y se documenta como
  «no medido».
- **PR #66 (MJ, 16-dic):** se aceptan las dependencias transitivas de pdfplumber (todas con licencia permisiva). Se
  mantiene la tabla `lecturas` y `design.md` de `leer-pdf` se actualiza en el close. El
  documento «En cola» sin trabajo (doble fallo al encolar y compensar) se deja como está en S1: resubir el archivo ya lo
  repara. Se propone para S2 una reconciliación en el worker, junto a `POST …/trabajos/{t}/reintentar` (S2-08), que
  necesita una función `@acceso_global` (ADR-008 §3.4).
- **PR #67 (MJ, 16-dic):** la versión de la ejecución del ámbito `repositorio` se fija en S1-09b (EBI-131) y en
  ADR-008 §3.7; hoy hay una ejecución por empresa, igual que una por licitación. El flujo de subida duplicado entre
  licitación y repositorio se unifica en una historia técnica al inicio de S2, antes de S2-02. `bloques` y `lecturas` conservan `ambito_id`, el mismo vocabulario que
  `trabajos` y `ejecuciones` (ADR-008 §3.7).
- **PR #70 (MJ, 16-dic):** un fallo del embebedor o de Qdrant en `indexacion` es de infraestructura: se reintenta
  `intentos_max` veces y queda con causa `indexacion:infraestructura:<excepción>`. La colección de Qdrant es una sola
  para todas las empresas (filtro por `owner_id` en la consulta); el efecto del IDF compartido en la rama léxica se
  valida con datos en la evaluación local de S1-11b ([comentario en #76](https://github.com/hatrickmario/secopilot/pull/76#issuecomment-7775651377)).
  La historia que añada el borrado de documentos del repositorio debe llamar a `indice.borrar` (fragmentos huérfanos).
- **Estado del sprint en el repo (MJ, 15-dic):** este archivo, `current`, `S<n>-findings.md` y `S<n>-lessons.md` se
  versionan durante el run, no solo en el close, para que los dos ingenieros vean el mismo estado (ADR-007 v1.8,
  §8.3).

- **PR #95 (MJ, 17-dic):** se aprueban las sugerencias del [análisis](https://github.com/hatrickmario/secopilot/pull/95#issuecomment-7823176570).
  - El entorno propio usa un bucket por repetición. El prefijo de S3 puede llegar cuando `ConfigS3` pase a `Config`.
  - Con `--api` la coincidencia queda «no medida».
  - Con más de dos repeticiones, la coincidencia se mide por pares consecutivos. Comparar todos los pares queda para
    S3-08.
  - `--gold` exige `--tramo` (`bcd3a78`).
  - La interfaz del harness pasa a `design.md` en el close.

## Pendiente de decidir

- **El caso dudoso de S1-07 pasa la validación (#71).** Con el modelo real, el agente respalda el requisito sembrado de la
  visita técnica, pensado para quedar pendiente. Hay que decidir si el prompt debe ser más estricto.
- **PR #59 (análisis del 15-dic, [comentario](https://github.com/hatrickmario/secopilot/pull/59#issuecomment-7750727487)):**
  1. G4 y respuestas binarias: propuesta de arreglarlo en #59 (G4 admite 2xx binarias, se quita el `application/json`
     falso de la descarga; `test_openapi.py` entra en el Contact set de `adjuntar-pdf`).
  2. `ConfigS3` en `persistencia/objetos.py`: propuesta de moverla a `Config` en la próxima historia que declare
     `config.py`.

## Pendiente para el close

- **`design.md` de `harness-v0` (#95; MJ, 17-dic):**
  - En la sección de las decisiones, «prefijo de almacenamiento» pasa a «bucket propio por repetición»
    (`SECOPILOT_S3_BUCKET`).
  - `## Public interface` recoge `Elemento`, `Par`, `Emparejamiento`, `Api`,
    `ejecutar(argv, *, abrir_api, variables, hoy)` y el esquema JSON del informe, que hoy están en el docstring de
    `test_harness_v0.py`.
  - Con `--api` la coincidencia no se mide (`entorno_compartido`).
  - `--gold` exige `--tramo`.
  - Con más de dos repeticiones, la coincidencia se calcula por pares consecutivos.
- **`make eval` con servicios reales (#95):** tras fusionar #95, una corrida en el Mac de MJ con el pliego sintético
  (`PROCESO=SINT-HUMO-001`, 2 repeticiones). Comprueba que no quedan la base, la colección, el bucket ni el permiso de
  MariaDB. Autorizada por MJ (17-dic). `make humo` ya pasó con #95. **Hecha (17-dic):** pasó con 2 repeticiones y sin
  residuos, salvo Qdrant, que no se comprobó. El coste sale vacío porque faltan los precios de Haiku 5.5.
- **Lote 2 (#94 y #96), a la vista del close:**
  - `design.md` de `interfaz-administracion` (respuesta 4): las respuestas fijas están en
    `frontend/src/aceptacion/fixtures/`, no en `frontend/src/api/fixtures/`. `design.md` de `interfaz-empresa`
    (respuesta 2): la ruta es `POST /postulaciones/{p}/requisitos/{r}/evidencias`.
  - `Makefile`: `frontend-test` sin `tsc` ni build lo resuelve #99; los certificados de SINT-A para `e2e-navegador`, #100.
  - `.claude/agents/tester.md` no deja al tester ejecutar Vitest: las pruebas de la interfaz las escribió la sesión del
    hilo, con commits `Role: tester` separados. Propuesta aprobada por MJ (17-dic): añadir a sus herramientas
    `Bash(npx vitest run src/aceptacion:*)` y la variante con `npm --prefix frontend` (HITL-3).
  - `@testing-library/dom` 10.4.2 queda como dependencia transitiva (peer de `@testing-library/react`, fijada en el
    lockfile); no se declara en `package.json` (MJ, 17-dic).
  - G3 de empresa admite `no_analizado` con causa de grabación faltante en los requisitos valorados: la grabación de
    la valoración de S1-11b se hizo con la extracción simulada (existencia `documental`) y la real da `juridica`.
    Grabarla es HITL-4 y `make grabar` solo graba la aceptación. Decisión de MJ (17-dic, revisión de #96): la
    aceptación de S1-11b valorará con la salida de la extracción grabada, no con la simulada, para que `make grabar`
    grabe lo que pide G3; después se graba en HITL-4 y se quita el `TODO(HITL-4)` de `test_flujo_empresa.py`.
  - G3 usa `tests/e2e/worker_determinista.py` (embebedor y reordenador deterministas) porque la CI no instala el
    extra `modelos`; se queda así (MJ, 17-dic).
  - G2: `test_dos_workers_no_reclaman_el_mismo_trabajo` falló con `1213 Deadlock found` en #96 y en #99 (17-dic) y
    pasó al relanzarlo. Lo arregla #106 (EBI-143): la reclamación reintenta ante un interbloqueo de InnoDB. G3 de administración no ejercita el descarte porque
    las grabaciones no dejan pendientes (mismo caso dudoso de S1-07).

- **`design.md` de #76 y #85 (MJ, 17-dic; comentarios en EBI-115):** en `valorar-requisitos`, los alias `E1` a `E6`, el
  desempate por documento, página y texto, y los estados sin cita. En `extraer-requisitos`, la respuesta 6 (la
  extracción deja de ser atómica ante un rechazo) y su escenario en la spec.
- **Riesgo aceptado (MJ, #76):** las instrucciones escondidas en un documento de la empresa se resuelven en la v2 del
  prompt de valoración.

- **`design.md` de los PR #72 a #74 (MJ, 17-dic; comentarios en EBI-115):** `publicar-licitacion`, respuesta 3 con
  `sin_documentos_vigentes`; `abrir-postulacion`, formas de respuesta de `PUT …/evidencias` y `GET /postulaciones`;
  `confirmar-analisis`, `GET …/resultados` en borrador y `motivo` en `Valoracion`.

- **Plazo de la consulta a SECOP II (#107, revisión de Fabián, 18-dic):** si la fuente se queda a mitad del cuerpo, la
  consulta puede tardar hasta unos 60 s dentro de la petición del borrador, más que los 30 s del `design.md` de
  `borrador-desde-secop` (respuesta 6). Decidir en el close si se anota así en el `design.md` o se abre una historia
  para S2 que acote el total a 30 s.
- Valorar si el script de grabación de SECOP recorta campos con nombres de personas que el código no usa (#57).
- El commit del docstring de #58 (`dc427f6`) llegó tarde y no entró en el merge: va en el PR del close.
- **`design.md` desactualizados** (ruta protegida): varias historias cambiaron detalles de la `## Public interface`
  (columnas de `ejecuciones`, `DocumentoAvance.causa`, códigos de error).
- **G4 y respuestas binarias**: `tests/contrato/test_openapi.py` exige JSON en toda 2xx; la descarga de PDF se declara
  también como `application/json` para pasar.
- Anotar en ADR-008 §3.2 la unidad de trabajo por operación del almacén.
- ADR-005: añadir las transitivas de pdfplumber y sus licencias; ADR-008 §3: `pillow` y `pypdfium2` pasan a producción (#66).
- Anotar en ADR-008 §3.7 dónde se registran las etapas y cómo se tipa el resultado que escribe `cerrar` (hoy la cola
  solo sabe escribir `ResultadoLectura`; S1-06 necesitará un `ResultadoEtapa` abierto). Gate 2 de #66.
- `design.md` de `leer-pdf` (tabla `lecturas`, `EtapaFallida`, `cerrar(resultado=)`) y de `repositorio-empresa`
  (nombres de las fábricas) desactualizados.
- Flujo de subida casi duplicado entre licitación y repositorio (`servicios/repositorio.py` y `servicios/documentos.py`).
- ADR-008 §3.7: la versión de la ejecución del ámbito `repositorio` es una por carga (`siguiente_version`), #70.
- ADR-003 §2.2: el diseño de #70 se aparta de lo congelado (léxica dispersa calculada en el cliente sin stemmer ni
  stopwords, nombres `denso` y `documento_id`, el padre es la página).
- Linear va por detrás de GitHub: EBI-43 y EBI-133 siguen en *In Progress* con su PR fusionado. Pasarlas a *Done*.

## Resumen del lote 1

Para el `dev` de la siguiente historia (V4). Las decisiones que afectan a las siguientes están arriba, en «Decisiones
tomadas en Gate 2». Los commits de cada historia están en su PR.

- **S1-05 (#66):** `leer_pdf` con pdfplumber 0.11.11; etapa `lectura` registrada en `Contenedor.__init__`; la etapa
  devuelve `ResultadoLectura` y `cerrar(..., resultado=)` lo escribe con el token. `EtapaFallida(causa)` = fallo de
  datos sin reintento. Tablas `bloques` y `lecturas` con `ambito_id`. `cerrar` comprueba con `FOR UPDATE` que el
  documento sigue existiendo (`lectura:documento_retirado`).
- **S1-09a (#67):** `documentos` con `tipo_propietario`, `licitacion_id` nulo y `ambito_id` generado (sin `NOT NULL`:
  MariaDB no lo admite en columnas generadas). La base de la cola de G2 no se revierte entre pruebas: usar empresas
  `uuid4()` propias.
