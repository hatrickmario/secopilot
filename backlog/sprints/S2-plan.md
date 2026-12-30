# S2 · Plan

Planning del Sprint 2 (S2-01, [EBI-45](https://linear.app/ebis-lab/issue/EBI-45)), en `planning/S2`, con Fabián y la
sesión principal (Claude Code), 19-dic. Modo de orquestación: B (`.factory/profile.yaml`). Lanza el run MJ; revisa y
aprueba los PR con `hitl-approved` Fabián (respuesta P8). Este PR lo revisa y lo fusiona MJ (HITL-1).

Objetivo del milestone: cualquier proceso del dataset entra completo en el borrador: ZIP, todos los formatos, páginas
escaneadas, proyecto y definitivo, adendas cargadas al crear y la ficha completa de SECOP II.

Fechas: **19 a 26 de diciembre** (P11). HITL-1 el 20 o 21-dic, run desde el merge y close (S2-12) el 26-dic; el
25-dic es festivo.

## 1. Entradas leídas

- Milestone «Sprint 2» de Linear: 6 Features (EBI-17 a EBI-22), los 12 elementos del plan (S2-01 a S2-12), las
  historias que dejó el close de S1 (EBI-141, EBI-142, EBI-145 a EBI-150) y los dos fallos de interfaz de MJ del 18-dic
  (EBI-153 y EBI-154, en *Triage*), con todos sus comentarios. EBI-135 y EBI-140 vienen de `S1-findings.md`.
- PRD 1.6 (§3, §4, §5.5, FR-02, FR-05, FR-06, FR-28, FR-30), `docs/workflows/tender-management.md`, ADR-005, ADR-006,
  ADR-007 §7.1 y §8.2 a §8.4, ADR-008 (§3.5, §3.7, §3.10 a §3.15), `docs/adr/decisiones-sprint-0.md`,
  `docs/proceso/dor-dod.md`, `docs/spikes/ocr.md` y `docs/spikes/memoria-32gb.md`.
- `S1-lessons.md` (L1 a L9), `S1-report.md` y `S1-status.md`.
- El código de `master` en `ffa681d`: `dominio/`, `contrato/`, `servicios/lectura.py`, `servicios/extraccion.py`,
  `servicios/documentos.py`, `servicios/repositorio.py`, `lectores/pdf.py`, `prompts/umbrales.yaml` y el `Makefile`.

## 2. Revisión de cada historia (paso 2)

«Toca» resume los bounded contexts del perfil y lo compartido que decide los lotes (§8.2). «IA» dice si toca
`ai_sensitive_paths` o `ai_sensitive_packages` (HITL-4). «Protegidas» son las rutas de `protected_paths` que la
historia necesita; las prepara este PR (L1, §5.6) salvo las grabaciones, que se hacen en el run.

| Issue | Criterios observables | Depende de | Toca | Contratos | IA | Protegidas | Pts |
|---|---|---|---|---|---|---|---|
| EBI-147 · Unificar la subida | Sí (propuesta del close; se concretan en el change) | — | servicios | Ninguno | No | — | 3 |
| EBI-141 · Publicación atómica | Sí (4) | EBI-147 | servicios, persistencia (migración), dominio | 409 en adjuntar, decidir y publicar (códigos existentes) | No | — | 5 |
| EBI-145 · Valoración con la extracción real | Sí (propuesta aprobada por MJ, 17-dic) | — | `tests/aceptacion` (tester), `tests/e2e` | Ninguno | No (no toca `ia/**`) | `backend/tests/grabaciones/**` (`make grabar` por un agente, P7) | 2 |
| EBI-142 · Quitar una evidencia ilegible | Sí (5) | — | api, contrato, servicios, dominio | `PUT …/evidencias` (lista más corta), 409 `evidencia-ilegible` | No | — | 3 |
| EBI-146 · Prueba «página rechazada» | Sí (1) | — | `tests/aceptacion` (tester) | Ninguno | No | — | 1 |
| EBI-149 · Pruebas pendientes de S1 | Sí (4 puntos) | — | servicios, persistencia, harness, pruebas | Ninguno | No | — | 3 |
| S2-07 · EBI-81 · Corregir la ficha | Sí (5) | S1-03 | api, contrato, servicios, dominio, persistencia (migración) | `PATCH /licitaciones/{l}`; ficha con tres valores | No | — | 3 |
| S2-02 · EBI-46 · Descomprimir ZIP | Sí (7) | EBI-147, EBI-141 | servicios (descompresión, P3), dominio, persistencia (migración), api, contrato | `Documento` (ruta interna, rechazados del ZIP), causas de rechazo nuevas | No (P3) | `eval/comprobaciones-locales.md` | 8 |
| EBI-140 · Marcas de agua | Sí (4) | — | lectores (`pdf.py`), fábricas | Ninguno | **Sí** | — | 5 |
| S2-04c · EBI-155 · Calidad de lectura | Sí (7) | — | lectores, dominio, servicios, persistencia (migración), contrato | `Documento.calidad`, `paginas_lectura_deficiente`; `Requisito.lectura_deficiente` | **Sí** (`lectores/**`, `prompts/umbrales.yaml`) | `eval/comprobaciones-locales.md` | 5 |
| S2-03 · EBI-47 · DOCX, XLSX y HTML | Sí (7) | S2-04c | lectores, dominio, servicios, persistencia (migración), contrato, `uv.lock` (python-docx, openpyxl, html5lib) | `Bloque.localizador`, `caja` opcional, `Requisito.localizador`; formatos admitidos | **Sí** | `eval/comprobaciones-locales.md` | 8 |
| S2-04 · EBI-48 · OCR en segundo plano | Sí (8, sin las tablas) | S2-04c, S2-03 | lectores (`MotorOcr`), servicios, trabajos, persistencia (migración), contrato, `ocr/` (proyecto nuevo) | `Documento.paginas_ocr`; tiempos de OCR en la ejecución | **Sí** | `Makefile` (`make ocr`), `eval/comprobaciones-locales.md` | 8 |
| EBI-135 · Normalizar tablas | Sí (8 + los 6 de tablas de S2-04) | S2-04c, S2-04 | lectores (`tablas.py`), servicios (petición de extracción) | Texto de las filas de tabla | **Sí** | `backend/tests/grabaciones/**` (`make grabar` por un agente, P7) | 8 |
| S2-05 · EBI-78 · Clasificar documentos | Sí (6) | S2-03, S2-04 | ia (prompt nuevo), trabajos (`clasificacion`), dominio, persistencia (migración), api, contrato | `PATCH …/documentos/{d}`; rol, versión, categorías y vigencia | **Sí** (`prompts/**`, `ia/**`; grabación nueva) | `backend/tests/grabaciones/**` (P7), `eval/comprobaciones-locales.md` | 8 |
| S2-06 · EBI-79 · Precedencia y avisos | Sí (11) | S2-05 | dominio (`precedencia`), servicios, contrato | `Licitacion.avisos`, `Documento.vigencia` calculada, `Requisito.documento_vigente` | No (los términos llegan en este PR, §5.6) | `prompts/reglas/avisos.yaml` (este PR) | 5 |
| S2-08 · EBI-84 · Agregar, retirar, reemplazar y reintentar | Sí (5, sin «Reextraer») | S2-06, EBI-141 | api, contrato, servicios, dominio, persistencia (migración) | `PUT`/`DELETE …/documentos/{d}`, `POST …/trabajos/{t}/reintentar` | No | — | 8 |
| S2-08b · EBI-156 · Reextraer | Sí (6) | S2-08 | api, contrato, servicios, trabajos | `POST …/documentos/{d}/reextraer` | No | — | 5 |
| S2-09 · EBI-101 · Detalle de la licitación | Sí (7) | Todo el lote 1 | `frontend/**`, `backend/tests/e2e/**` | Consume la API | No | — | 8 |
| EBI-153 · Formulario de «Descartar» | Sí (1) | — | `frontend/**` | Ninguno | No | — | 2 |
| EBI-154 · Tabla con más de 200 requisitos | Sí (3 + criterio de MJ) | — | `frontend/**`, `backend/tests/e2e/**` | Ninguno | No | — | 3 |
| EBI-150 · Limpieza de salud | Sí (4) | — | api, contrato (`salud`), pruebas compartidas con el lote 1 (P23) | Ninguno (el OpenAPI no cambia) | No | — | 1 |
| S2-10 · EBI-102 · Harness: precedencia y OCR | Sí (4) | S2-04, S2-06; `make eval CONJUNTO=dev` necesita S2-11 | harness | Ninguno | No | `Makefile` (`eval CONJUNTO=`, este PR) | 5 |
| S2-11 · EBI-103 · Guía v1 y primer proceso anotado | Sí (3) | S0-08, S0-11 | `eval/` (anotación, la hace Fabián) | — | — | — | Anotación: 6 h |

S2-01 (planning) y S2-12 (close) no son de código: no llevan change ni puntos. **Suma: 107 puntos en 22 historias
de código**, más S2-11 (6 h de anotación). Puntos provisionales: el close de S2 es la segunda calibración
(`dor-dod.md`).

### 2.1 Camino crítico

```
EBI-147 → EBI-141 → S2-02 ─────────────────────────────────────────────┐
S2-04c → S2-03 → S2-04 → EBI-135 → S2-05 → S2-06 → S2-08 → S2-08b → S2-09
                         S2-04 + S2-06 → S2-10 (y S2-11 para medir)
```

Casi todas comparten `backend/alembic/versions/`, `backend/openapi.json`, `secopilot.contrato`, `servicios/lectura.py`
y `backend/tests/fabricas/`. Seis tocan `lectores/**`, `ia/**` o `prompts/**`. Por §8.2 van en el mismo lote.

### 2.2 Valores de referencia que toca el sprint (criterio de S2-01)

| Valor | Fuente | ¿Cambia en este sprint? |
|---|---|---|
| Confianza | PRD (manda) y S7-04 | No |
| Dimensionamiento de ADR-002 | ADR-002 «Valores de referencia» | No; S2-02 y S2-04 traen filas nuevas (documentos por ZIP, páginas de OCR) que el close compara |
| Tiempos de OCR | `docs/spikes/ocr.md` (10,4 s/página, 1 a la vez, Mac de 48 GB) | Se miden integrados en S2-04 (fila `S2-04-ocr`) y van al informe del close |
| Latencia por requisito (14 s) | ADR-003 | No se mide en S2 |
| Calidad de lectura | Nuevo (P2): heurística y umbral 0,80 [Sup] | Se mide en `S2-04c-calidad` y se recalibra en el close |

### 2.3 Lecciones de S1 aplicadas

| Lección | Cómo entra en este plan |
|---|---|
| L1 · rutas protegidas que detienen el lote | §5.6: este PR deja `make ocr`, `make eval CONJUNTO=`, las filas de comprobaciones locales y `prompts/reglas/avisos.yaml`. Cada change lista las protegidas que necesita y ninguna queda para el run salvo las grabaciones |
| L2 · HITL-4 en serie | Las seis historias de IA van seguidas en el lote 1 (#8 a #13). `make grabar` autorizado a un agente para EBI-145, EBI-135 y S2-05 (P7). Las horas de espera por HITL-4 se anotan en el status |
| L3 · `design.md` que se queda atrás | Cada `tasks.md` trae una sección `## Desviaciones` vacía, que el PR de la historia rellena y el close aplica |
| L4 · tester y Vitest | Las pruebas de EBI-153, EBI-154 y S2-09 las escribe el agente tester |
| L5 · fallo que pasa al relanzar | Lo aplica `gate-review`; el status lleva su fila en `S2-findings.md` |
| L6 · Linear por detrás | `implement-story` pasa el issue a *Done* en el merge y avisa de la Feature |
| L7 · lecciones durante el run | `S2-status.md` lleva la sección «Lecciones del run» desde el principio |
| L8 · aprobaciones en solitario | MJ lanza el run y Fabián revisa todos los PR con `hitl-approved` (P8). La excepción en solitario solo si Fabián no está en 4 h y el lote espera |
| L9 · e2e de punta a punta | G3 en cada PR del lote 1 desde S2-02. El e2e de navegador se adelanta a EBI-154, la primera historia de interfaz |

## 3. Decisiones del planning (paso 3)

Preguntas a Fabián, una a una, el 19-dic. La respuesta queda aquí.

| # | Pregunta | Respuesta |
|---|---|---|
| P0 | El close de S1 pedía replanificar los Sprints 2 a 8 con las horas reales antes de este planning, y no se hizo (el milestone seguía en 16–17-dic, vencido) | **Replanificar solo el Sprint 2 aquí.** Este plan fija sus fechas y su alcance. Los Sprints 3 a 8 se replanifican en el close de S2 con las horas reales de los dos sprints. Queda como desviación del proceso de S1-report |
| P1 | ¿Qué historias del close de S1 entran, además de S2-02 a S2-10? | **Todas las propuestas**: EBI-147 y EBI-141; EBI-135 y EBI-140; EBI-142, EBI-145, EBI-146, EBI-149 y EBI-150; EBI-153 y EBI-154. EBI-148 **no entra al run** y pasa al milestone del Sprint 3 (19-dic): va con el prompt de extracción v2 (EBI-136) para regrabar una sola vez. EBI-153 y EBI-154 salen de *Triage* por decisión de Fabián (HITL-2): las mueve él |
| P2 | ¿Cómo llega PaddleOCR-VL real al worker? | **Proceso de OCR aparte.** `make ocr` levanta un servidor local de OCR en su propio entorno (paddle y llama-server, como el spike), y el worker usa `MotorOcrHttp`. Paddle no entra en el `uv.lock` del backend ni en la CI |
| P3 | ¿Cómo se calcula la calidad de lectura? | **Heurística determinista**, igual para texto nativo y OCR. Umbral inicial 0,80 [Sup] en `prompts/umbrales.yaml`. La mide la comprobación local y la recalibra el close. Detalle en §4.4 |
| P4 | ¿La descompresión de ZIP se queda en `lectores/`? | **Pasa a `servicios/`.** No cambia lo que lee el modelo, así que S2-02 no es HITL-4. Este PR actualiza ADR-008 §3.15. No da paralelismo: S2-02 comparte contrato y migraciones con el lote 1 |
| P5 | R7 (gold set de piloto, 3 procesos), que se decidía en este planning | **Sigue en reserva.** El gold set se queda en el mínimo de R4 (6 procesos). R6 se puede decidir en el close de S2 |
| P6 | Nivel B de la puerta de S0: ¿bastan los minutos estimados del piloto (4 y 3 min por requisito) para planificar S2-11? | **Sí.** S2-11 anota las horas reales y el close las compara. Con P5, el nivel B queda cerrado |
| P7 | ¿Un agente puede lanzar `make grabar` en el run? | **Sí, solo para EBI-145, EBI-135 y S2-05** y solo este sprint. La evaluación local (HITL-4) la lanza una persona |
| P8 | ¿Quién lanza el run y quién revisa los PR con HITL? | **MJ lanza el run (`/sprint-run 2`) y Fabián revisa y aprueba** los PR de HITL-3 y HITL-4. Este PR de planning lo revisa MJ |
| P9 | División de las historias de 13 | **S2-04** → EBI-48 se queda con el OCR (8), sus criterios de tablas pasan a EBI-135 (8), y la calidad de lectura sale a [EBI-155](https://linear.app/ebis-lab/issue/EBI-155) S2-04c (5). **S2-08** → EBI-84 se queda con agregar, retirar, reemplazar y reintentar (8), y «Reextraer», con el criterio de MJ del 16-dic, pasa a [EBI-156](https://linear.app/ebis-lab/issue/EBI-156) S2-08b (5). Ningún criterio cambia; las relaciones de bloqueo se actualizan en Linear |
| P10 | EBI-154: ¿cómo se consigue un caso con más de 200 requisitos? | **Sembrar la base de datos** en el e2e de API y en el de navegador (250 requisitos, sin modelo ni grabación). Vitest usa un fixture de 250 filas |
| P11 | Fechas | **19 a 26-dic**, close el 26-dic. El milestone cambia de fecha en Linear |
| P12 | ¿Dónde vive el servidor de OCR? | **`ocr/`, con su propio proyecto de uv** (`pyproject.toml` y `uv.lock` propios: paddlepaddle 3.3.1 y paddleocr 3.8.0, como el spike). Lo crea EBI-48. `make ocr` llega en este PR |
| P13 | EBI-140 bloquea S2-11 en Linear | **Se quita el bloqueo** (pasa a «relacionado»): MJ midió que el pliego que anota S2-11 no tiene marcas de agua |
| P14 | ¿Quién anota S2-11? | **Fabián**, en paralelo con el run |
| P15 | ¿Puede el sprint usar los informes de evaluación de las entidades (`3-Evaluacion*/`)? | **No**, como en S1 (P6). Ninguna historia ni comprobación local los lee |
| P16 | ¿Cómo entran DOCX, XLSX y HTML en un modelo que trabaja por página? | **Unidad lógica más localizador** (§4.3). `pagina` pasa a ser la unidad de extracción y `Bloque` y `Requisito` añaden `localizador` |
| P17 | ¿Se divide otra vez EBI-48 por la calidad? | **Sí**: es P9, EBI-155 |
| P18 | ¿La autorización de `make grabar` cubre EBI-135? | **Sí** (incluida en P7) |
| P19 | Puntos por historia (DoR, punto 7) | **Confirmados** los de §2: 107 en total, ya en el campo *Estimate* de Linear |
| P20 | Tres decisiones de los changes cambian lo que dice un issue: el selector «Estado de revisión» y «Confirmar uno» en EBI-154; `documento_ids` y `indexacion_fallida` como ilegible en EBI-142; una revisión propia por documento en la huella del trabajo en S2-08b, en lugar de subir `version_extraccion` | **Aceptadas las tres.** Quedan en el `design.md` de cada change y en un comentario en cada issue |
| P21 | ¿El sandbox del run tiene red para `make grabar` y `uv add`? | **Sí**: el run de S1 en la máquina de MJ los usó (pypi.org, files.pythonhosted.org, api.anthropic.com y registry.npmjs.org). En esta sesión, la comprobación del modo automático bloqueó un `npx` de un subagente; si pasa en el run, el lote se para y se anota como hallazgo |
| P22 | EBI-146, EBI-149 y EBI-150 solo añaden pruebas de un comportamiento que ya está en `master`: sus pruebas de aceptación no pueden dar rojo | **Historias de solo pruebas** (§4.10). El tester hace su commit con `Red-Evidence: no aplica: …` y la justificación (ADR-007 §7.2: «las que ya pasan se justifican»). El orquestador no exige el rojo en esas tres, y el `test-reviewer` comprueba que fallarían si se quitara el comportamiento |
| P23 | EBI-150 comparte archivos con el lote 1 (`test_comprobaciones_locales.py`, `aceptacion/conftest.py`, `unitarias/api/`) | **Pasa al lote 1, detrás de EBI-149.** El lote 3 se queda con S2-10 |
| P24 | ¿EBI-135 cambia el prompt de extracción? | **No: solo la petición.** El texto y la versión del prompt no cambian; se regraban solo las peticiones de páginas con tabla y lo que dependa de sus respuestas, y se borran las grabaciones huérfanas. Una instrucción sobre el formato iría en EBI-136 (Sprint 3) |
| P25 | El criterio de EBI-84 «los requisitos añadidos a mano se conservan» no se puede probar hasta S3-05 | **Pasa a S3-05 (EBI-111)** con una nota en los dos issues |

### 3.1 Ampliación del 29-dic

MJ revisó las tablas del pliego de la demo tras fusionarse EBI-135 y decidió incluir en este sprint las dos historias que
salen de ahí. El PR que añade esta sección las aprueba (HITL-1 y HITL-3) y lo revisa Fabián.

| # | Pregunta | Respuesta |
|---|---|---|
| P26 | ¿Las historias de los hallazgos 36 y 43 a 47 van en el Sprint 2 o en el 3? | **En el Sprint 2** (MJ, 29-dic): EBI-159 y EBI-160, en un lote 4 propio. Suma: 117 puntos en 24 historias |
| P27 | ¿Dónde se confirma la causa en el pliego real? | **La mide MJ en su Mac** con un script que enmascara letras y cifras, antes del rojo de EBI-159. Ningún agente abre el pliego |

## 4. Diseño común (paso 5)

Lo que comparten varias historias. Cada change lo cita en su `design.md` y no lo redefine. Manda sobre los textos de
los issues donde los concreta.

### 4.1 Subida común (EBI-147)

`servicios/subida.py` reúne el flujo de `servicios/documentos.py` (licitación) y `servicios/repositorio.py` (empresa):
nombre, extensión, firma, tamaño, huella, duplicado, S3, fila y encolar `lectura`. Lo parametriza un `DestinoSubida`
(licitación con su `licitacion_id`, o repositorio de la empresa). Las funciones públicas de los dos servicios mantienen
su firma, y las pruebas de aceptación de `adjuntar-pdf` y `repositorio-empresa` pasan sin tocarlas. S2-02, S2-03 y S2-08
amplían solo `subida.py`. La reconciliación del documento «En cola» sin trabajo va en S2-08 (`reintentar`), no en
EBI-147.

### 4.2 Escritura en un borrador (EBI-141)

Toda escritura sobre una licitación en borrador, de la API o del worker, pasa por
`servicios.borrador.escribir_en_borrador(contenedor, licitacion_id, owner_id, escribir, deshacer)`. Los repositorios
no comparten transacción (una por operación del almacén, ADR-008 §3.2), así que primero ejecuta `escribir`. Después,
en su propia transacción, anota el cambio con
`UPDATE licitaciones SET version_cambios = version_cambios + 1 WHERE id = ? AND estado = 'borrador'`. Si afecta a 0
filas, la licitación ya se publicó: ejecuta `deshacer`, que quita la fila, el objeto de S3 y el trabajo, y responde
409 `licitacion-publicada`. El `design.md` de `publicacion-atomica` explica por qué no queda ninguna ventana. El
cierre de las etapas `extraccion` y `validacion` no puede deshacer, así que comprueba el estado con
`SELECT … FOR UPDATE` en su transacción de `cerrar`. Si la licitación ya está publicada, el trabajo termina `hecho`
sin escribir y emite el evento `secopilot.escritura_descartada`. `publicar` comprueba las condiciones, lee
`version_cambios` y pasa a `publicada` con `… WHERE estado = 'borrador' AND version_cambios = ?`. Si no coincide,
responde 409 `publicacion-no-permitida` con `condiciones_incumplidas: ["cambios_concurrentes"]`. La usan todas las
historias del lote 1 posteriores: adjuntar, decidir, ficha, `PATCH` de documentos, expansión de un ZIP, reemplazar,
retirar, reextraer y escribir el resultado de las etapas de extracción y validación. Por eso EBI-141 va al principio.
Una licitación publicada nunca reescribe sus requisitos.

### 4.3 Unidad de extracción y localizador (S2-03, P16)

- `Bloque.pagina` y `Requisito.pagina` pasan a ser la **unidad de extracción**, numerada desde 1 dentro del documento.
  En PDF es la página. En DOCX es una sección de párrafos, filas y notas consecutivos de hasta unos 3.000 caracteres,
  que se corta entre bloques y nunca dentro de uno. En XLSX es una hoja, partida en tramos de 200 filas si es más
  larga. En la página HTML del proceso es una sección del cuestionario.
- `Bloque.localizador: str` es el localizador legible de FR-05, por ejemplo `p. 12`, `párrafo 12`, `tabla 2, fila 3`,
  `nota 4`, `Hoja1!B3` o `pregunta 3.2`. `Bloque.caja` pasa a ser opcional: solo la tienen los PDF, y es la zona.
- `Requisito.localizador` es el localizador de su `bloque_id`.
- La extracción, la verificación de la cita y la huella del requisito no cambian: siguen trabajando por unidad.
- La calidad de lectura de DOCX, XLSX y HTML es 1 (criterio de S2-03).

### 4.4 Calidad de lectura (S2-04c, P3)

- `dominio/calidad.py`: `calidad_unidad(texto: str, *, tabla_sin_estructura: bool = False) -> float | None`,
  pura y determinista (`None` si la unidad no tiene palabras). Fórmula base: palabras legibles sobre palabras totales. Una palabra legible es:
  - una palabra alfabética de 2 o más letras con al menos una vocal;
  - un número, con separadores `.`, `,`, `-`, `/` o `%`;
  - un identificador alfanumérico;
  - y un signo suelto es neutro: no suma ni resta (manda el `design.md` de `calidad-lectura`).
- Penalizaciones: cada glifo `(cid:…)` o U+FFFD cuenta como una palabra ilegible. Una tabla sin estructura deja la
  unidad en `min(calidad, 0,5)`. Una página sin palabras que espera el OCR (o sin motor de OCR) tiene calidad `null` y no cuenta en la del documento; si después del OCR sigue sin palabras, su calidad es 0 y lleva la marca (lectura en frío de S2-05).
- El `design.md` de `calidad-lectura` fija la lista exacta y los casos de la tabla de pruebas.
- Umbral: `calidad_lectura_umbral: 0.80` en `prompts/umbrales.yaml` (lo añade S2-04c).
- Bajo el umbral, la página lleva la marca «Lectura deficiente» (`paginas_lectura_deficiente` en `Documento`). La
  calidad del documento es la de su peor página.
- Las propuestas que salen de una página marcada llevan `lectura_deficiente: true` y quedan `pendiente_revision`
  con motivo `lectura_deficiente`, aunque la validación las respalde.

### 4.5 OCR (S2-04, P2, P12)

- `lectores/ocr.py`: el `Protocol` `MotorOcr` con `reconocer(imagen_png: bytes) -> PaginaOcr`, de bloques de texto
  con caja y de tablas con sus celdas; `MotorOcrDeterminista`, que devuelve el texto que la fábrica incrustó en la
  página (ADR-008 §3.11); y `MotorOcrHttp(url)`.
- Se elige con `SECOPILOT_MOTOR_OCR=determinista|http` y `SECOPILOT_OCR_URL`. El worker renderiza la página a
  300 DPI con pypdfium2 y respeta el semáforo `OCR_CONCURRENCIA_MAX`.
- El OCR corre **dentro de la etapa `lectura`** del documento: no se añade ninguna etapa. Cada documento tiene su
  trabajo, así que los demás se leen y se extraen sin esperar.
- El avance `paginas_ocr: {hechas, total}` se escribe en una transacción corta por página, como el latido.
- Caché por (`owner_id`, huella del documento, página, versión del motor): dos empresas no comparten resultados.
- La ejecución registra `ocr_segundos_por_pagina` y `ocr_paginas_en_paralelo`.
- `ocr/` es un proyecto de uv aparte, con un servidor HTTP mínimo: `POST /ocr` con el PNG devuelve el JSON de
  `PaginaOcr`. Lo arranca `make ocr` (necesita llama-server, como el spike), y lo usa solo la comprobación local.
- PP-DocLayoutV3 con `use_ocr_for_image_block=True` (hallazgo principal del spike).

### 4.6 Tablas (EBI-135)

- `lectores/tablas.py`: `normalizar_tabla(celdas, …) -> TablaNormalizada`. Es común al texto nativo (`pdf.py`) y al
  OCR, cuyas tablas llegan en HTML desde PaddleOCR-VL.
- Cada fila de tabla queda como un bloque `fila_tabla`:
  - `texto` es el literal de sus celdas unidas con ` | `, como hoy, y contra él se verifica la cita;
  - `texto_extraccion` son los pares `encabezado: valor`, que es lo que recibe el modelo.
- Una tabla que no se reconoce no se adivina: la página lleva `tabla_sin_estructura` (§4.4).
- Cambia lo que recibe el modelo en las páginas con tabla: se regraban S1-06 y S1-07 (P7).

### 4.7 Documento clasificado y vigencia (S2-05, S2-06)

- Cada documento de una licitación tiene `rol`, `version`, `categorias` y `vigencia`. Cada uno se devuelve como
  `ValorCorregible = {sistema, usuario, efectivo}`, y manda `usuario` si no es `null`.
- La ficha de S2-07 usa el mismo esquema para `fecha_cierre` y `presupuesto_oficial`. Allí `sistema` es el valor de
  SECOP II.
- Rol: `pliego`, `anexo_tecnico`, `formato`, `estudio_previo`, `adenda`, `cuestionario`, `otro`. Versión: `proyecto`,
  `definitivo`, `unica`. Vigencia: `vigente`, `sustituido`, `retirado`. Un documento sin rol está `sin_clasificar`
  (estado del documento, ADR-008 §3.7).
- `PATCH /licitaciones/{l}/documentos/{d}` con cualquiera de `rol`, `version`, `categorias` y `vigencia`: el valor
  fija el del usuario y `null` lo borra. Lo crea S2-05.
- **La vigencia calculada no se guarda: se calcula al leer**, con `dominio.precedencia.calcular_vigencia(documentos)`
  sobre el estado actual, como el registro de S1-12b. Así el resultado no depende del orden de llegada.
- `retirado` lo deja solo `DELETE` (S2-08), y un documento reemplazado queda `retirado` con `reemplazado_por`.
- La etapa `extraccion` comprueba la vigencia al empezar y no llama al modelo si el documento no está vigente.
- `servicios.precedencia.encolar_pendientes(licitacion_id)` encola la extracción de los documentos vigentes que no la
  tienen. Corre al cerrar una clasificación y tras cada cambio de documentos o de su rol, versión o vigencia.
- Las propuestas no se borran nunca por la vigencia: `Requisito.documento_vigente` dice si cuentan. Las condiciones
  de publicación, los pendientes, `confirmar-pendientes` y el catálogo de las empresas solo cuentan las de documentos
  vigentes.
- La etapa `clasificacion` ya está en `Etapa` y en `ETAPAS_POR_AMBITO` (licitación); S2-05 la registra. En el
  repositorio de la empresa sigue sin registrar (S4).

### 4.8 Linaje y huella (S2-08)

ADR-008 §3.5 define la huella del requisito como texto literal normalizado y localizador. Hoy incluye además el
`documento_id`, y por eso un reemplazo nunca conservaría las decisiones. S2-08 añade `documentos.linaje_id`: el id
del primer documento de su cadena de reemplazos. La migración lo rellena con `linaje_id = id`, así que las huellas
existentes no cambian. La huella pasa a ser `sha256(linaje_id | unidad | texto literal normalizado)`.

### 4.9 Pruebas y fábricas

- Fábricas nuevas en `backend/tests/fabricas/` (nombres `SINT-`), las escribe el dev de cada historia con la firma que
  fija su `design.md`:
  - `zip.py` (S2-02: anidados y hostiles);
  - `docx.py`, `xlsx.py` y `html.py` (S2-03);
  - en `pdf.py`: páginas imagen con texto incrustado para el OCR determinista (S2-04), texto en diagonal (EBI-140),
    variantes de tabla (EBI-135) y glifos `(cid:…)` (S2-04c);
  - `carpeta_proceso.py` (S2-05): pliego proyecto y definitivo, dos anexos, un formato, una adenda y la página del
    proceso.
- **Sembrado de la base de datos para el e2e** (`backend/tests/e2e/sembrado.py`), común a EBI-154 y S2-09. Escribe
  con los repositorios de `persistencia`, sin modelo ni OCR.
- G1 sigue sin red y sin modelo real: el OCR determinista, `ClienteSimulado` y las grabaciones.

### 4.10 Historias de solo pruebas (P22)

EBI-146, EBI-149 y EBI-150. El commit `Role: tester` lleva `Red-Evidence: no aplica: <comportamiento ya en master, commit>; N pruebas en verde` y la justificación. El paso 2 de `implement-story` no exige el rojo en ellas. Lo que sí tiene rojo son las unitarias del dev (EBI-149: hallazgos 24, 29 y 30). En EBI-146 el `tasks.md` lo marca la sesión del run en un commit `Role: dev`.

### 4.11 Respuestas comunes de la lectura en frío (19-dic)

Mandan sobre lo anterior de este plan y de los changes.

- **Dos órdenes en `escribir_en_borrador` (EBI-141).** La regla de §4.2 («escribir y después anotar») solo vale para
  las escrituras que impiden publicar, como adjuntar, porque el documento sin trabajo queda `en_cola`. Las que pueden
  cumplir una condición de publicación (decidir un requisito, confirmar los pendientes y retirar un documento)
  **anotan primero y escriben después**. Con ese orden, si `publicar` ve la escritura, también ve el contador
  cambiado y su `UPDATE … AND version_cambios = ?` falla. Lo fija un parámetro `orden` de `escribir_en_borrador`.
- **`make grabar` (P7).** Lo lanza la sesión del run (modo B, la de MJ), con su autorización en el momento, como en S1
  (commits `5d07da3` y `0f6c2e2`). Lo limita a las pruebas de la historia con `PRUEBA=` y hace commit `Role: dev`
  que solo toca `backend/tests/grabaciones/**`. Nunca lo lanzan los subagentes `tester` ni `dev`, y no cambia
  `.claude/**`.
- **Contact set.** Toda historia con tareas de integración (G2) o e2e (G3) incluye `backend/tests/integracion/**` o
  `backend/tests/e2e/**`. Las que cambian rutas, condiciones o huellas descritas en ADR-008 incluyen
  `docs/adr/ADR-008-backend-api.md` y lo actualizan en su PR.
- **`trace` solo lee el JUnit de G1 y de Vitest.** Cada `#### Scenario:` de una spec tiene su prueba en G1 o en
  Vitest. Lo que solo se comprueba en G3 o en el navegador va en `tasks.md` como verificación del dev, no como
  escenario.
- **Códigos de error.** Un recurso que no existe es `<recurso>-no-encontrado` (`documento-no-encontrado`,
  `trabajo-no-encontrado`), como en `api/errores.py`.
- **ZIP como contenedor (S2-02).** Un documento con `tipo_contenido = zip` no pasa por ninguna etapa tras su
  expansión. No se clasifica, no tiene vigencia, no cuenta en las condiciones de publicación (cuentan sus hijos) y,
  al retirarlo, se retiran sus hijos (S2-08). Una licitación publicada durante la expansión se trata como en
  EBI-141: el trabajo termina `hecho` sin escribir y emite `secopilot.escritura_descartada`.
- **Sembrado del e2e (EBI-154, S2-09).** `sembrado.py` escribe con SQLAlchemy Core sobre las tablas, sin tipos de
  dominio, para que mypy no lo ate al lote 1. Las migraciones del lote 1 añaden columnas que admiten nulos o llevan
  valor por defecto. Si una historia del lote 1 no puede cumplirlo, toca `sembrado.py` (`backend/tests/e2e/**` en su
  Contact set).
- **Extracción omitida (S2-06).** `encolar_pendientes` solo encola la extracción de documentos vigentes. Si al
  empezar el documento ya no está vigente, la etapa no llama al modelo y `cerrar` borra el trabajo (evento
  `secopilot.extraccion_omitida`), de modo que vuelva a encolarse si recupera la vigencia. La condición «sin
  extracción hecha» mira la revisión actual del documento (1 hasta S2-08b). La reconciliación de S2-08 incluye los
  documentos vigentes y clasificados sin extracción.

### 4.12 Formato del gold v1 (S2-10 y S2-11)

`harness-precedencia` propone el formato v1 del gold, con las claves `documento`, `documentos` (secciones por
documento), `celdas` y `muestreo_especificaciones`. La guía de anotación v1 de S2-11 (Fabián) usa esos nombres, y un
cambio se anota en `## Desviaciones` de `harness-precedencia`.

### 4.13 Lectura en frío

Cada `design.md` termina con «Respuestas de la lectura en frío (DoR, 19-dic)», que manda sobre lo anterior del mismo
archivo.

## 5. Lotes (paso 8)

Reglas de ADR-007 §8.2. `max_parallel_devs: 3`, y hay tres lotes. Puntos provisionales.

### 5.1 Lote 1 · backend (serie, 18 historias, 89 puntos)

Comparten migraciones, `backend/openapi.json`, `secopilot.contrato`, `servicios/lectura.py`, las fábricas y `uv.lock`.
Las seis de IA (#10 a #15) van seguidas para reservar las ventanas de HITL-4 (L2).

| # | Historia | Change | Pts | IA | Paso humano que la detiene |
|---|---|---|---|---|---|
| 1 | EBI-147 · Unificar la subida | `unificar-subida` | 3 | No | — |
| 2 | EBI-141 · Publicación atómica | `publicacion-atomica` | 5 | No | — |
| 3 | EBI-145 · Valoración con la extracción real | `valoracion-extraccion-real` | 2 | No | `make grabar` (agente, P7); revisión HITL-3 de la grabación |
| 4 | EBI-142 · Quitar una evidencia ilegible | `quitar-evidencia` | 3 | No | — |
| 5 | EBI-146 · Prueba «página rechazada» | `extraer-requisitos` (el change existente) | 1 | No | — |
| 6 | EBI-149 · Pruebas pendientes de S1 | `pruebas-pendientes-s1` | 3 | No | — |
| 7 | EBI-150 · Limpieza de salud | `limpieza-salud` | 1 | No | — |
| 8 | S2-07 · EBI-81 · Corregir la ficha | `corregir-ficha` | 3 | No | — |
| 9 | S2-02 · EBI-46 · Descomprimir ZIP | `descomprimir-zip` | 8 | No | Fila `S2-02-zip` |
| 10 | EBI-140 · Marcas de agua | `marcas-de-agua` | 5 | Sí | Evaluación local (`S1-06-extraccion` sin regresión) |
| 11 | S2-04c · EBI-155 · Calidad de lectura | `calidad-lectura` | 5 | Sí | Fila `S2-04c-calidad` |
| 12 | S2-03 · EBI-47 · DOCX, XLSX y HTML | `leer-docx-xlsx-html` | 8 | Sí | Fila `S2-03-formatos` |
| 13 | S2-04 · EBI-48 · OCR en segundo plano | `ocr-segundo-plano` | 8 | Sí | `make ocr` y fila `S2-04-ocr` en el Mac de referencia |
| 14 | EBI-135 · Normalizar tablas | `normalizar-tablas` | 8 | Sí | `make grabar` (agente, P7) y evaluación local (`S1-06-extraccion` frente al 16-dic) |
| 15 | S2-05 · EBI-78 · Clasificar documentos | `clasificar-documentos` | 8 | Sí | `make grabar` (agente, P7) y fila `S2-05-clasificacion` |
| 16 | S2-06 · EBI-79 · Precedencia y avisos | `precedencia-documentos` | 5 | No | — |
| 17 | S2-08 · EBI-84 · Agregar, retirar, reemplazar y reintentar | `operar-documentos` | 8 | No | — |
| 18 | S2-08b · EBI-156 · Reextraer | `reextraer-documento` | 5 | No | — |

EBI-147 va primera (decisión de MJ en #67: antes de S2-02) y EBI-141 justo detrás, porque todas las escrituras
posteriores usan `escribir_en_borrador` (§4.2). EBI-146 y EBI-149 van juntas porque las dos tocan
`tests/aceptacion/test_extraer_requisitos.py`, y EBI-150 detrás de EBI-149 porque comparten
`tests/unitarias/test_comprobaciones_locales.py` (P23). S2-04c va antes que S2-03 y S2-04, que calculan su calidad con ella.

Cambio de orden permitido sin replanificar: si el lote espera una ventana de HITL-4, el orquestador puede adelantar
S2-06 a S2-08b, que no son de IA, siempre que su dependencia esté fusionada. Lo anota en `S2-status.md`.

### 5.2 Lote 2 · interfaz (serie, 3 historias, 13 puntos)

`frontend/**`, `frontend/e2e/**` y archivos nuevos de `backend/tests/e2e/` (`sembrado.py`, `test_requisitos_total.py`
y `test_documentos.py`). No comparte archivos con el lote 1.

| # | Historia | Change | Pts | Empieza cuando |
|---|---|---|---|---|
| 1 | EBI-153 · Formulario de «Descartar» | `formulario-descartar` | 2 | Al lanzar el run |
| 2 | EBI-154 · Tabla con más de 200 requisitos | `tabla-requisitos-completa` | 3 | Al lanzar el run |
| 3 | S2-09 · EBI-101 · Detalle de la licitación | `detalle-licitacion` | 8 | S2-08b fusionada (lote 1, #18) |

### 5.3 Lote 3 · harness (1 historia, 5 puntos)

| # | Historia | Change | Pts | Empieza cuando |
|---|---|---|---|---|
| 1 | S2-10 · EBI-102 · Harness: precedencia y OCR | `harness-precedencia` | 5 | S2-06 fusionada (lote 1, #16). `make eval CONJUNTO=dev` espera además a S2-11 |

### 5.3.1 Lote 4 · tablas (serie, 2 historias, 10 puntos; añadido el 29-dic)

`lectores/pdf.py`, `lectores/tablas.py` y sus fábricas. No comparte código con las historias que quedan en los lotes 1 a 3;
con EBI-79 a EBI-156 solo coincide en `docs/adr/ADR-008-backend-api.md` y, EBI-160, en la descripción de un campo de
`backend/openapi.json`.

| # | Historia | Change | Pts | IA | Empieza cuando |
|---|---|---|---|---|---|
| 1 | EBI-159 · Texto con fondo y texto superpuesto | `fondos-y-texto-superpuesto` | 5 | Sí | Este PR fusionado y el diagnóstico de MJ contrastado (P27) |
| 2 | EBI-160 · Encabezados y filas entre páginas | `encabezados-entre-paginas` | 5 | Sí | EBI-159 fusionada |

Paso humano de las dos: evaluación local de `S1-06-extraccion` y revisión de las páginas que miró MJ. Ninguna espera
`make grabar`.

### 5.4 Dependencias entre lotes y paralelismo

- Lote 2, #3, espera al lote 1, #18 (S2-08b).
- Lote 3, #1, espera al lote 1, #16 (S2-06).

Son las únicas dependencias entre lotes. Al lanzar el run arrancan los lotes 1 y 2; el lote 3 espera a S2-06. Nunca hay más de tres lotes a la vez.

**Trabajo humano en paralelo:** S2-11 (Fabián, 6 h). Las revisiones HITL-3 y HITL-4 las hace Fabián en un plazo de
4 h en horario de trabajo.

### 5.5 Calendario (P11)

Supuestos que el close compara con lo real:

- HITL-1 de este PR el 20 o 21-dic, y run desde el merge.
- El lote 1 es el camino crítico: 18 historias en serie, a unas cuatro fusionadas por día. Termina hacia el 24-dic, con
  seis evaluaciones HITL-4, tres `make grabar` y cuatro filas de comprobación local.
- S2-09 cierra el 24-dic. S2-10 cabe en paralelo hacia el 23-dic. S2-11 termina antes del 24-dic para medir S2-10.
- Close (S2-12) el 26-dic. Si el lote 1 no termina el 24-dic, la línea de corte del sprint es S2-08b y S2-09, que
  pasarían al Sprint 3 con la aprobación del autor.

### 5.6 Rutas protegidas que deja este PR (L1)

| Ruta | Qué deja | Para |
|---|---|---|
| `Makefile` | `make ocr`: arranca el servidor de `ocr/` y falla con un aviso claro hasta que EBI-48 lo crea | S2-04 |
| `Makefile` | `make eval CONJUNTO=dev`: recorre la partición del gold set con `SECOPILOT_GOLD_DIR` y falla con aviso hasta S2-10 | S2-10 |
| `eval/comprobaciones-locales.md` | Filas `S2-02-zip`, `S2-04c-calidad`, `S2-03-formatos`, `S2-04-ocr` y `S2-05-clasificacion`. Sus rutinas las añade cada historia en `harness/comprobaciones_locales.py`, que no es protegida | S2-02, S2-04c, S2-03, S2-04, S2-05 |
| `prompts/reglas/avisos.yaml` | Los términos de los avisos de S2-06, que el modelo no lee | S2-06 |
| `docs/adr/ADR-008-backend-api.md` | §3.15: la descompresión de ZIP pasa a `servicios/` (P4) | S2-02 |

Las grabaciones (`backend/tests/grabaciones/**`) no se pueden preparar: las hace `make grabar` en el run (P7), y su PR
lleva `hitl-approved`.

## 6. DoR por issue (paso 9)

La lectura en frío la hicieron seis subagentes nuevos, sin el contexto del planning, el 19-dic; cada uno leyó entre
tres y cuatro issues con sus changes. Todos los changes tenían al menos una pregunta, y casi todos alguna bloqueante:
huecos entre changes, Contact sets sin integración ni e2e, códigos de error, escenarios que `trace` no ve, y el
`make grabar` del run. Todas tienen respuesta:

- en la sección «Respuestas de la lectura en frío (DoR, 19-dic)» del `design.md` de cada change (EBI-146, en el
  `tasks.md` de `extraer-requisitos`);
- en un comentario en cada issue de Linear;
- las comunes, en §4.11 y en las decisiones P22 a P25.

Los puntos de la DoR (ADR-007 §7.1) son: 1 Feature padre o justificación; 2 criterios observables; 3 dependencias;
4 change validado; 5 datos de prueba; 6 spike; 7 tipo y estimación; 8 paralelismo; 9 lectura en frío. El punto 4 se
cumple cuando MJ aprueba este PR. `openspec validate --all --strict`: 40 de 40 el 19-dic.

| Issue | Change | Pts | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Resultado |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| EBI-147 | `unificar-subida` | 3 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #1 | ✓ | Listo tras HITL-1 |
| EBI-141 | `publicacion-atomica` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #2 | ✓ | Listo tras HITL-1 |
| EBI-145 | `valoracion-extraccion-real` | 2 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #3 | ✓ | Listo tras HITL-1; `make grabar` en la sesión del run (§4.11) |
| EBI-142 | `quitar-evidencia` | 3 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #4 | ✓ | Listo tras HITL-1 |
| EBI-146 | `extraer-requisitos` | 1 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #5 | ✓ | Listo tras HITL-1; solo pruebas (P22) |
| EBI-149 | `pruebas-pendientes-s1` | 3 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #6 | ✓ | Listo tras HITL-1; solo pruebas en aceptación (P22) |
| EBI-150 | `limpieza-salud` | 1 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #7 | ✓ | Listo tras HITL-1; solo pruebas (P22) |
| S2-07 · EBI-81 | `corregir-ficha` | 3 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #8 | ✓ | Listo tras HITL-1 |
| S2-02 · EBI-46 | `descomprimir-zip` | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #9 | ✓ | Listo tras HITL-1 |
| EBI-140 | `marcas-de-agua` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #10 | ✓ | Listo tras HITL-1 |
| S2-04c · EBI-155 | `calidad-lectura` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #11 | ✓ | Listo tras HITL-1 |
| S2-03 · EBI-47 | `leer-docx-xlsx-html` | 8 | ✓ | ✓ | ✓ | PR | ✓ | ADR-005 (PoC) | ✓ | Lote 1, #12 | ✓ | Listo tras HITL-1 |
| S2-04 · EBI-48 | `ocr-segundo-plano` | 8 | ✓ | ✓ | ✓ | PR | ✓ | S0-05 hecho | ✓ | Lote 1, #13 | ✓ | Listo tras HITL-1; `make ocr` y llama-server en el Mac para su HITL-4 |
| EBI-135 | `normalizar-tablas` | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #14 | ✓ | Listo tras HITL-1; Fabián escribe las comprobaciones de celda e identificador antes de su HITL-4 |
| S2-05 · EBI-78 | `clasificar-documentos` | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #15 | ✓ | Listo tras HITL-1; `make grabar` en la sesión del run |
| S2-06 · EBI-79 | `precedencia-documentos` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #16 | ✓ | Listo tras HITL-1 |
| S2-08 · EBI-84 | `operar-documentos` | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #17 | ✓ | Listo tras HITL-1 |
| S2-08b · EBI-156 | `reextraer-documento` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 1, #18 | ✓ | Listo tras HITL-1 |
| EBI-153 | `formulario-descartar` | 2 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 2, #1 | ✓ | Listo tras HITL-1 y tras salir de *Triage* (Fabián) |
| EBI-154 | `tabla-requisitos-completa` | 3 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 2, #2 | ✓ | Listo tras HITL-1 y tras salir de *Triage* (Fabián) |
| S2-09 · EBI-101 | `detalle-licitacion` | 8 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 2, #3 | ✓ | Listo tras HITL-1 |
| S2-10 · EBI-102 | `harness-precedencia` | 5 | ✓ | ✓ | ✓ | PR | ✓ | — | ✓ | Lote 3, #1 | ✓ | Listo tras HITL-1; `make eval CONJUNTO=dev` espera a S2-11 |

**Ampliación del 29-dic (§3.1).** La lectura en frío la hizo un subagente nuevo; sus preguntas están respondidas al final de
cada `design.md`. Los puntos los propone la sesión del run, con EBI-140 (5) como referencia.

| Issue | Change | Pts | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Resultado |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| EBI-159 | `fondos-y-texto-superpuesto` | 5 | ✓ | ✓ | ✓ | PR | ✓ | Diagnóstico de MJ (P27) | ✓ | Lote 4, #1 | ✓ | Listo tras aprobar el PR y contrastar el diagnóstico |
| EBI-160 | `encabezados-entre-paginas` | 5 | ✓ | ✓ | EBI-159 | PR | ✓ | El mismo | ✓ | Lote 4, #2 | ✓ | Listo cuando se fusione EBI-159 |

S2-11 (EBI-103, anotación) no es de código: no lleva change. Su DoR es la del tipo «anotación» de `dor-dod.md`:
Fabián la anota en paralelo con el run y su guía v1 usa el formato de §4.12. Los 22 issues de código quedan listos
tras HITL-1.
