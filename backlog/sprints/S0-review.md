# S0 · Review

Close del Sprint 0 (S0-12, [EBI-99](https://linear.app/ebis-lab/issue/EBI-99)), pasos 1 a 5 de `/sprint-close`. Fecha: 2026-12-15. Lo preparó Claude a petición de MJ.

## 1. Objetivo del milestone: puerta de salida

El Sprint 0 no tiene incremento de producto que demostrar con E2E ni con el gold set: su objetivo es la puerta de salida (S0-12). No hubo evaluación local con la partición `dev`, porque todavía no hay gold set anotado ni código de IA.

### Nivel A: bloquea el Sprint 1

| # | Comprobación | Resultado | Evidencia |
|---|---|---|---|
| 1 | Estructura de carpetas y `make setup && make test` en verde (S0-01) | Pasa | #16. `make setup && make test` en verde sobre `master` (ee8de40, 2026-12-15): 132 pruebas de `tools/` más G0, G1 y G4 |
| 2 | `make humo` de los cuatro servicios, con MariaDB 12.3 (S0-02) | Pasa | #17. 5 de 5 en el Mac sobre b8f2402 (close de `S0-boot`, #40); `G6 humo` en verde en la CI de cada PR del periodo |
| 3 | Factory probada con `S0-boot` y sus diez validaciones (S0-03) | Pasa | `S0-boot-validaciones.md` y `S0-boot-report.md`. V1, V4, V5, V8 y V10 fallaron y se aplicó la alternativa del ADR-007 (v1.7, §15.4), que cuenta como evidencia |
| 4 | JSON estricto al 100 % y citas verificadas al 95 % o más con Claude Haiku 5.5 (S0-06) | **Pasa por decisión del autor** | `docs/spikes/extraccion.md`: JSON 10 de 10 (100 %); citas 90 de 95 (94,7 %). Los 5 fallos son del lector de tablas, no del modelo; precisión humana 20/20. Como falla un punto del nivel A, decide el autor: MJ lo dio por cumplido el 12-dic y eligió «Seguir» en este close (15-dic) |
| 5 | Un proceso localizado por su código en SECOP II (S0-07) | Pasa | #18, `docs/spikes/secop-ficha.md`: 5 de 5 procesos localizados con `urlproceso.url` que contiene el código |
| 6 | ADR-008 revisado para los dos roles (S0-13) | Pasa | #20, ADR-008 §3.4, §3.5 y §3.8 |

**Decisión: seguir.** MJ la eligió el 15-dic. El nivel A tiene evidencia desde el 12-dic, así que no aplica la regla de retraso del nivel A.

### Nivel B: bloquea el Sprint 2 y se comprueba en S2-01 (16-dic)

| Comprobación | Estado | Pendiente | Dueño | Fecha |
|---|---|---|---|---|
| Memoria (S0-04) | Hecho: 10,17 GB libres como mínimo en el Mac de 48 GB, que es la máquina de referencia | — | — | — |
| OCR medido y `OCR_CONCURRENCIA_MAX` (S0-05) | Hecho: valor 1; mejoras de tablas en S2-04 | — | — | — |
| Kappa y minutos por requisito del piloto (S0-08) | **Decisión escrita, sin medir**: minutos estimados (4 y 3) y kappa en S3-09 | Confirmar en S2-01 que la estimación basta para planificar el Sprint 2 | MJ | 16-dic |
| Gold set dimensionado y fecha de congelación (S0-11) | Hecho: mínimo del PRD, congelación el 3-ene-2027 | ~~Comprobar los 5 procesos de telecomunicaciones (B2)~~ **Hecho:** MJ, 15-dic, ninguno lo es | MJ | 15-dic |
| PRD 1.6 completo (S0-09) | Hecho (#36) | — | — | — |
| ADR-002, ADR-003 y ADR-007 (S0-14) | Hecho (#29, #30) | — | — | — |
| Definición de hecho v1 (S0-10) | Hecho (#41) | — | — | — |

## 2. Feedback del ingeniero

MJ (15-dic): «Por ahora sirvió todo». Su duda: ¿se usó `docs/workflows/tender-management.md` en los issues?

Respuesta, con evidencia de Linear (búsqueda de «tender-management» y «workflows»): **en parte.** Cinco issues lo citan: S1-03, S1-08, S1-10, S1-11 y S2-08. Otros que implementan una sección del flujo no lo citan:

| Sección del flujo | Issue que la implementa sin citarlo |
|---|---|
| Documentos y requisitos | S1-04 (EBI-44) |
| Validar requisitos antes de publicar | S1-07 (EBI-72) y S3-05 (EBI-111) |
| Repositorio de documentos de empresa | S1-09 (EBI-94) y S4-02 (EBI-24) |

Ningún change de OpenSpec lo cita: el único change del Sprint 0 fue `salud`, que no toca el flujo. `CLAUDE.md` sí lo nombra en «Dónde mirar» (#51), pero la skill `backlog-to-change`, que escribe los changes, no lo pide. Mejora en B6 y en la lección L6.

## 3. Backlog: propuestas (HITL-2)

Se proponen aquí y no se crean: en Linear no hay estado *Triage* ni etiqueta `agent-proposed` (hallazgo 7). Las aceptan los ingenieros.

| # | Propuesta | Razón |
|---|---|---|
| B1 | **S1-14 (EBI-114):** mientras no exista `piloto/gold.json`, el informe de `make eval` da los recuentos, la validación y la coincidencia entre dos ejecuciones, pero no la precisión ni el recall. Se miden cuando haya un tramo anotado (S2-11 o la anotación del tramo del piloto). Quitar S0-08 de sus bloqueantes, o dejarlo como «gold opcional» | El piloto no se anotó (hallazgo 1) |
| B2 | **Hecho (MJ, 15-dic): ninguno es de telecomunicaciones.** Comprobar a mano en SECOP II que 10203660, 7850126, 8064830, 9085292 y 8647934 no son de telecomunicaciones, y anotarlo en `eval/gold/plan.md` §4 | Regla 8 del PRD §7.1; datos.gov.co no responde desde las sesiones de Claude (hallazgo 4) |
| B3 | Crear el estado *Triage* y las etiquetas `agent-proposed` y `blocked` en Linear, y `needs-eval` en GitHub. Después, crear los issues de los 8 hallazgos de `S0-boot-findings.md`. **En parte (15-dic):** Claude creó las tres etiquetas a petición de MJ; activar *Triage* (Settings > Team > Triage) lo hace un ingeniero | Criterio de S0-03 sin cumplir (hallazgos 7 y 8) |
| B4 | ~~Fijar las nuevas fechas del Sprint 1~~ **Resuelta (MJ, 15-dic): se mantienen las fechas del plan** | El Sprint 1 estaba previsto para el 14 y el 15 de diciembre (hallazgo 9) |
| B5 | ~~Activar «Parent auto-close» en el equipo Ebis~~ **Hecho (MJ, 15-dic)** | Hallazgo 6, lección L1 |
| B6 | Añadir la referencia a la sección de `docs/workflows/tender-management.md` en S1-04, S1-07, S1-09, S3-05 y S4-02 | Feedback de MJ; lección L6 |

## 4. Sprint 1 revisado con lo aprendido

El Sprint 1 está detallado en Linear (S1-01 a S1-16). Revisión de sus issues frente a los resultados del Sprint 0:

| Issue | Revisión |
|---|---|
| S1-03 (EBI-43) | Coincide con S0-07: identifica el proceso por `urlproceso.url` y usa las respuestas guardadas. Sin cambios |
| S1-05 (EBI-66) | Ya trae el criterio de tablas de S0-06 (filas en bloques propios). Sin cambios |
| S1-06 (EBI-69) | Modelo y esquema de S0-06. Sin cambios |
| S1-14 (EBI-114) | Depende del gold del piloto, que no existe: propuesta B1 |
| S1-02 (EBI-41) | Recoge los hallazgos 3 y 5 de `S0-boot-findings.md` (prueba «sin sesión» y errores 401 y 403 en G4). Se añaden en su planning |

## 5. Documentos vivos

- `README.md`: estado actualizado al cierre del Sprint 0 (en este PR).
- `.claude/skills/traceability-audit/SKILL.md`: nuevo cruce «Feature ↔ hijos» (L1, en este PR).
- PRD, C4 y ADR: sin cambios. Las decisiones del Sprint 0 ya entraron en sus PR (#29, #30, #36, #41, #44 y #49), y `docs/adr/decisiones-sprint-0.md` las resume.
- OpenSpec (paso 8): no hay changes activos. `salud` se archivó en #40.
