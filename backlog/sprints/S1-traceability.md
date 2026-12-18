# S1 · Trazabilidad

Auditoría del close del Sprint 1 (skill `traceability-audit`, S1-15 · EBI-115), 2026-12-18. Alcance: milestone «Sprint 1» de Linear (6 Features EBI-11 a EBI-16, las 18 historias del plan, EBI-137, EBI-138 y EBI-143, y los hallazgos de S0-boot EBI-123 a EBI-130) y los PR #51 a #108 de GitHub, paginados hasta el final (PR, eventos y archivos). La trazabilidad de S0 está en [S0-traceability.md](S0-traceability.md).

Límite de esta auditoría: el estado de los issues de Linear **no se releyó** (esta sesión no tuvo herramienta de Linear). Se tomó del contexto que dio la sesión principal (21 historias en *Done*, Features EBI-12 a EBI-15 en *Backlog*, EBI-123 a EBI-130 en *Backlog*) y de los espejos en GitHub (#80 a #88, #102 a #104). Las propuestas sobre Linear hay que contrastarlas con Linear antes de aplicarlas. Por encargo de la sesión principal, esta auditoría no movió ni comentó ningún issue.

## Cruces

| Cruce | Resultado |
|---|---|
| Linear ↔ GitHub | Las 21 historias en *Done* tienen su PR fusionado en `master` (todos con base `master`; la cadena #69 a #89 se fusionó el 17-dic). Cerrados sin fusionar: #61 (sustituido por #62) y #78 (sustituido por #79). Issues abiertos con PR fusionado: EBI-125 y EBI-127 (pendiente 1) |
| Linear ↔ OpenSpec | 17 changes archivados en `openspec/changes/archive/2026-12-18-*`, con su historia en *Done* y su spec en `openspec/specs/`; todos con las tareas marcadas. `extraer-requisitos` sigue abierto con EBI-69 y EBI-138 en *Done* (pendiente 4). Sin changes huérfanos ni historias sin change |
| Feature ↔ hijos | Pendiente 3 |
| Milestone ↔ sprint | Las 21 historias coinciden con `S1-status.md`. Sobran en el status los EBI-123 a EBI-130 del milestone; faltan en el status dos PR de historia (pendientes 2 y 5) |
| Docs vivos ↔ código | Pendiente 8 |
| Findings ↔ Triage | Pendientes 6 y 7 |
| Aprobaciones | Ver `## Aprobaciones` y pendientes 9 y 10 |

## Corregidas

Ninguna. No se tocó Linear (encargo de la sesión principal). Las correcciones de estado que sí contradicen un PR fusionado (pendientes 1 y 3) se proponen abajo para que las acepten los ingenieros.

## Pendientes

Propuestas para el PR de cierre. Los cambios de estado en Linear los aceptan los ingenieros (HITL-2).

### Linear ↔ GitHub

1. **EBI-125 y EBI-127 siguen abiertos con su PR fusionado.** El change `sesion-perfiles` (#55, archivado) los recoge: prueba «salud sin sesión» (EBI-125) y 401 y 403 en G4 (EBI-127). Propuesta: pasarlos a *Done* con el enlace a #55.

### Milestone ↔ sprint

2. **EBI-123, 124, 126, 128, 129 y 130 están en el milestone y no en `S1-status.md` ni en el plan** (el plan solo asigna EBI-125 y EBI-127, a S1-02). Propuesta: decidir uno a uno si pasan al Sprint 2 o se cierran, y anotarlo en el status. No se puede cerrar el milestone con ellos en *Backlog* sin esa decisión.
3. **Features (Feature ↔ hijos).** EBI-12, EBI-13, EBI-14 y EBI-15 están en *Backlog* con todos sus hijos del plan en *Done* (EBI-13 también con EBI-138 si cuelga de ella). Propuesta: pasarlas a *Done* con el PR de cierre. Comprobar en Linear a qué Feature cuelgan EBI-137, EBI-138 y EBI-143; si cuelgan de una Feature con otros hijos abiertos, no cerrarla. EBI-16 (S1-14, harness) no se mencionó en el contexto: verificar su estado, que debe ser *Done* igual que EBI-12 a EBI-15. EBI-11 (S1-01 y S1-15) pasa a *Done* al fusionar el PR de cierre, con EBI-115.

### Linear ↔ OpenSpec

4. **`extraer-requisitos` abierto a propósito.** Su escenario «Página rechazada por el modelo» (#85, EBI-138) está en `specs/` y en la tarea 1.8 (marcada), pero ninguna prueba de aceptación lo cubre (las cinco de `backend/tests/aceptacion/` llevan otros `scenario`). El PR de cierre no puede escribirla (solo el tester). Propuesta: historia técnica pequeña para el Sprint 2 («prueba de aceptación del escenario de página rechazada» y archivar el change), en Triage con `agent-proposed`. Hasta entonces el change sigue abierto con el issue *Done*.
5. **PR de historia que no aparecen en `S1-status.md`:** #79 (`EBI-66/leer-pdf`, corrección del texto girado, tocó `lectores/**`) y #92 (`factory/g4-descargas-binarias`). También faltan los PR de estado y de proceso #63, #64, #65, #68, #77, #90, #91, #97, #98, #101, #105 y #108, y #51 a #53 (previos o de planning). Propuesta: añadir al menos #79 y #92 a «Otros PR del sprint»; los de estado no hacen falta.

### Findings ↔ Triage

6. **Hallazgos de `S1-findings.md` sin issue.** Los que cambian código, pruebas o prompts y no tienen issue: 20 (migrar huellas si cambia `normalizar`), 21 (`SECOPILOT_MODELO` sin efecto), 22 (cifras de `S1-06-extraccion`), 23 (versión del prompt en `registrar_etapa`), 24 (casos de descarte; el de aceptación es del tester), 25 (fragmento citado de tres bloques, a decidir con la evaluación local), 26 (`</pagina>` en la petición de extracción), 29 y 30 (consistencia de la lista y espera de la comprobación local), 32, 34 y 35 (harness). Propuesta: un issue en Triage con `agent-proposed` por cada grupo, o anotar en el close que se descartan. Los que solo piden documentación van al PR de cierre y no necesitan issue: 12, 19, 31, 33 y 36 (15 y 27 se aceptan como límite o apaño local, 1, 9, 10 y 37 ya se resolvieron). Con issue: 2 y 7 (EBI-135, #80), 3 a 6 y 8 (EBI-136, #81), 9 (EBI-137), 10 (EBI-138), 11 (EBI-139, #84), 13 (EBI-135), 14 (EBI-140, #86), 16 a 18 y 28 (EBI-84/EBI-24), 37 (EBI-143), 38 (EBI-144, #103), 39 (EBI-145, #104).
7. **EBI-141 y EBI-142 (#87 y #88) sin la etiqueta `agent-proposed`**, y no figuran en `S1-findings.md` (solo en el status). Los propuso la revisión de #72 a #74. Propuesta: añadir la etiqueta y dos filas a los hallazgos, o dejarlo anotado si se consideran historias de los ingenieros.

### Docs vivos ↔ código

8. **Documentos desactualizados.**
   - `README.md`, § Sprint 1: las seis Features dicen *Backlog* (se actualiza cuando pasen a *Done*, pendiente 3). La línea 106 («su diagrama se añade cuando tengan código») ya no vale: `frontend/`, `harness` y el resto de paquetes tienen código.
   - `CLAUDE.md` línea 5: «el frontend (React, ADR-004) aún no tiene código». `frontend/` tiene `src/`, `e2e/` y `package.json` desde #94 y #96.
   - `design.md` (ruta protegida, PR de cierre con `hitl-approved`): `leer-pdf` (tabla `lecturas`, `EtapaFallida`, `cerrar(resultado=)`, escenario del texto girado, hallazgo 12), `repositorio-empresa` (fábricas), `harness-v0` (bucket propio, `## Public interface`, `--gold` exige `--tramo`), `valorar-requisitos` (alias `E1` a `E6`, desempate), `interfaz-administracion` (fixtures en `frontend/src/aceptacion/fixtures/`), `interfaz-empresa` (ruta de evidencias), `publicar-licitacion`, `abrir-postulacion`, `confirmar-analisis`, `borrador-desde-secop` (plazo real de hasta unos 60 s con una fuente lenta, #107: anotarlo o abrir historia para S2) y el resto de la lista «Pendiente para el close» del status.
   - ADR-008: §3.2 (unidad de trabajo por operación), §3.5 (`GET …/ejecuciones/{e}`, hallazgo 31), §3.7 (etapas, `ResultadoEtapa`, versión del ámbito `repositorio`), §3 (`pillow` y `pypdfium2` a producción). ADR-003 §2.2 (apartado del diseño de #70). ADR-005 (transitivas de pdfplumber y licencias).
   - El commit `dc427f6` (docstring de #58) no entró en el merge: va en el PR de cierre.

### Aprobaciones y evaluación local

9. **Evaluación local incompleta en PR ya fusionados.** Todos los PR de historia con rutas de `ai_sensitive_paths` (#54, #66, #69, #70, #71, #76, #79, #85; #78 se cerró sin fusionar) tienen la sección `## Evaluación local` en el cuerpo, pero en cuatro es un marcador o va con retraso: #66 y #70 conservan «_Pendiente: la rellena un ingeniero._» (la evaluación de #66 está en el comentario de Fabián del 16-dic; la de #70 en el spike de #76 y #89); #79 dice «Pendiente de repetir con `890ec91`»; #76 se corrió después de fusionar y remite a #89. Propuesta: confirmar con los ingenieros que esas cuatro quedan cubiertas y anotarlo aquí, o completar los cuerpos.
10. **Aprobaciones en solitario que dicen «se confirma en el cierre»** (#55, #58, #66). Propuesta: que Fabián las revise en el close, como pide ADR-007 §5.3.1, y lo deje escrito. Motivos cortos o genéricos (cumplen los 20 caracteres): #59 «Confirmado por el equipo», #64 «Mejora sprint status aprobado», #99 «Se aprueban los cambios de pruebas».

## Aprobaciones

PR fusionados #51 a #108 con `hitl-approved` (eventos `labeled` vía `gh api`, paginados; ninguno tiene `unlabeled`). Cuerpo y comentarios revisados para el bloque «Aprobación en solitario» (ADR-007 §5.3.1); en todos está en un comentario del propio autor, ninguno en el cuerpo, y la regla admite las dos formas.

Etiqueta puesta por otro ingeniero:

| PR | Autor | Etiqueta puesta por | Fecha (UTC) |
|---|---|---|---|
| #53 (planning/S1) | hatrickmario | fabianbecerra | 12-15 03:49 |
| #54 (S1-16, EBI-116) | hatrickmario | fabianbecerra | 12-15 17:51 |
| #71 (S1-07, EBI-72) | hatrickmario | fabianbecerra | 12-17 04:32 |
| #60 (humo-import-pliego) | fabianbecerra | hatrickmario | 12-15 23:51 |

Etiqueta puesta por el propio autor (`hatrickmario`), todas **autoaprobadas**:

| PR | Qué es | Fecha (UTC) | Rutas protegidas o IA | Bloque «Aprobación en solitario» (comentario) | Evaluación local |
|---|---|---|---|---|---|
| #51 | CLAUDE.md | 12-15 01:48 | (S0, ya en S0-traceability) | Sí | n. a. |
| #52 | close/S0 | 12-15 02:04 | `.claude/**` | Sí | n. a. |
| #55 | S1-02 | 12-15 18:28 | ninguna en el diff | Sí | n. a. |
| #56 | S1-12a | 12-15 20:24 | ninguna en el diff | Sí | n. a. |
| #58 | S1-12b | 12-15 23:44 | ninguna en el diff | Sí | n. a. |
| #59 | S1-04 | 12-16 00:08 | ninguna en el diff | Sí | n. a. |
| #62 | estado en el repo | 12-15 23:48 | sí (6 archivos) | Sí | n. a. |
| #64 | status al iniciar issue | 12-16 00:35 | sí (1) | Sí | n. a. |
| #66 | S1-05 | 12-16 03:26 | `lectores/**`, `uv.lock` | Sí | Marcador «Pendiente»; confirmada por Fabián después (comentario) |
| #69 | S1-06 | 12-16 20:45 | `prompts/**`, `ia/**`, 3 protegidas | Sí | Sí |
| #70 | S1-09b | 12-16 15:16 | `ia/**`, `uv.lock` | Sí | Marcador «Pendiente» |
| #76 | S1-11b | 12-17 15:01 | `prompts/**`, `ia/**`, 3 protegidas | Sí | Sí, tras fusionar (remite a #89) |
| #79 | corrección del lector (EBI-66) | 12-16 20:56 | `lectores/**` | Sí | «Pendiente de repetir» |
| #85 | EBI-138 | 12-17 17:43 | `prompts/**`, `ia/**` | Sí, 12-17 17:44 (un minuto después de la etiqueta) | Sí |
| #89 | spike del IDF | 12-17 16:59 | sí (1) | Sí | Sí |
| #93 | `frontend/src/aceptacion/**` en `protected-diff` | 12-17 21:53 | `tools/**` | Sí | n. a. |
| #99 | `frontend-test` con `tsc` y build | 12-17 23:26 | `Makefile` | Sí | n. a. |
| #100 | certificados de `e2e-navegador` | 12-17 23:28 | `Makefile` | Sí | n. a. |

Sobre los que el status pide confirmar:

- **#85:** confirmado. La etiqueta la puso `hatrickmario`, autor del PR (12-17 17:43), y el comentario «## Aprobación en solitario» del mismo autor llegó a las 17:44 («Se valida, y actualiza «Evaluación local» - Aprobado»). Es la excepción en solitario de ADR-007 §5.3.1, no una aprobación del otro ingeniero. Tiene `## Evaluación local` con la corrida del 17-dic.
- **#66, #93, #99 y #100:** etiqueta del autor y bloque «## Aprobación en solitario» con motivo, también como comentario.

Sin la etiqueta y sin rutas protegidas en el diff (por eso `protected-diff` no la pedía): el resto de PR de historia (#57, #67, #72, #73, #74, #94, #95, #96, #106, #107), los de estado y #92. No quedó ningún PR fusionado con rutas protegidas y sin etiqueta. #61 y #78 se cerraron sin fusionar.

Observación: #55, #56, #58 y #59 llevan la etiqueta, pero en su diff no se encontró ninguna ruta de `protected_paths` (solo `backend/tests/aceptacion/conftest.py` y `backend/tests/integracion/conftest.py`, que no son `backend/tests/conftest.py`). Pudo ser por una dependencia o por precaución; no hay discrepancia que corregir.

Salvo #53, #54 y #71 (aprobados por Fabián) y #60 (de Fabián, aprobado por MJ), todas las aprobaciones del sprint con etiqueta son de MJ sobre PR propios: 18 autoaprobados, ninguno revisado antes por el otro ingeniero.
