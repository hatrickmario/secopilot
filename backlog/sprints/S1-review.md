# S1 · Review

Close del Sprint 1 (S1-15, [EBI-115](https://linear.app/ebis-lab/issue/EBI-115)), pasos 1 a 8 de `/sprint-close`.
Lo preparó Claude el 18-dic a petición de MJ, en la rama `close/S1`, con las respuestas de MJ del mismo día.

## 1. Objetivo del milestone

Objetivo: un proceso real recorre todo el flujo con lo mínimo de cada paso. Administración crea el borrador con el
código de SECOP II, se extraen y validan los requisitos y se publica. Una empresa abre su postulación, asocia
evidencias y recibe el estado citado de dos requisitos.

| Comprobación | Resultado | Evidencia |
|---|---|---|
| E2E de punta a punta en la CI (G3), administración y empresa | Pasa | CI de `master` en `3f8cb10` (18-dic): G0 a G6 y `openspec` en verde. `tests/e2e/test_flujo_administracion.py` y `test_flujo_empresa.py` con worker determinista |
| E2E en navegador (`make e2e-navegador`) | Pasa | Mac de MJ, 18-dic: 2 de 2 con Playwright (`flujo-administracion.spec.ts` y `flujo-empresa.spec.ts`) contra la API y el worker locales en modo `reproducir` |
| Proceso real con el modelo real | Pasa, con métricas de la evaluación local | Pliego de la demo (68 páginas), 16-dic: 381 de 394 citas verificadas (96,7 %), 605 s; muestra humana de 20 con 16 requisitos correctos (80 %) y tipo bien en 12 de 16 (`S1-findings.md`). Validación por agente (#71) y valoración de dos requisitos (#76, #89) con modelos reales |
| Harness v0 con servicios reales | Pasa | `make eval PROCESO=SINT-HUMO-001`, 2 repeticiones, en el Mac de MJ (17-dic), sin residuos salvo Qdrant, que no se comprobó. Coste vacío: faltan los precios de Haiku 5.5 en `prompts/precios.yaml` |
| Evaluación con la partición `dev` del gold set | **No medida** | MJ, 18-dic: todavía no hay anotaciones en `dev/`. El primer proceso de desarrollo anotado es S2-11 (EBI-103); la anotación es humana (`eval/guia-anotacion.md`) y un agente no lee ni anota documentos reales. La medida del sprint es la evaluación local del pliego de la demo |

**Conclusión:** el objetivo se cumple. El flujo completo corre en G3 y con un pliego real; el punto débil
medido es el tipo del requisito (75 %), que ataca el prompt v2 (EBI-136).

## 2. Feedback del ingeniero

MJ (18-dic) no comentó el incremento en sí. Pidió cómo lanzar el proyecto, con qué URL y credenciales entrar y dónde
cargar datos: el repositorio no tenía una guía de arranque local de punta a punta. Se añade en este PR en `README.md`
(«Arrancar en local»). Propuesta para el close de S2: que los dos ingenieros recorran el flujo en el navegador con esa
guía antes de escribir el feedback.

Sobre la duración: los sprints son de 2 a 3 días (MJ, 18-dic), no de una semana. El Sprint 1 fue del 14 al 18-dic y el
close se hizo el 18-dic, no el 22-dic que decía el plan (§5.5 de `S1-plan.md`).

## 3. Backlog

Propuestas. Los ingenieros las aceptan sacándolas de *Triage* o moviendo el issue (HITL-2); Claude no mueve nada.

**Issues nuevos en Triage (18-dic), etiqueta `agent-proposed`, milestone Sprint 2 (EBI-146 a EBI-152):**

| Issue | Qué | Por qué |
|---|---|---|
| [EBI-146](https://linear.app/ebis-lab/issue/EBI-146) | Prueba de aceptación del escenario «Página rechazada por el modelo» (1 punto, tester) | El escenario de #85 entró en la spec sin prueba; `extraer-requisitos` no se archiva hasta tenerla |
| [EBI-147](https://linear.app/ebis-lab/issue/EBI-147) | Unificar el flujo de subida de licitación y repositorio, antes de S2-02 | Decisión de MJ en #67; bloquea EBI-46 |
| [EBI-148](https://linear.app/ebis-lab/issue/EBI-148) | Hallazgos 21 a 26: `SECOPILOT_MODELO` sin efecto, cifras por documento, versión del prompt, fragmento citado y `</pagina>` | Sin issue tras Gate 2 de #69 y #71. HITL-4: mejor junto al prompt v2 (EBI-136) |
| [EBI-149](https://linear.app/ebis-lab/issue/EBI-149) | Hallazgos 24, 29, 30 y 34: pruebas que faltan o tardan | Sin issue tras Gate 2 |
| [EBI-150](https://linear.app/ebis-lab/issue/EBI-150) | Hallazgos S0-boot EBI-123, 124, 126 y 129 en una historia de 1 punto | Llevan dos sprints abiertos fuera del plan |
| [EBI-151](https://linear.app/ebis-lab/issue/EBI-151) | Precios de Haiku 5.5 en `prompts/precios.yaml` (HITL-4) | Sin ellos `make eval` no calcula el coste. En [#117](https://github.com/hatrickmario/secopilot/pull/117) con los precios que dio MJ |
| [EBI-152](https://linear.app/ebis-lab/issue/EBI-152) | Decidir si la grabación de SECOP II quita los nombres de personas | MJ, 18-dic: no se quitan, la información de SECOP II es pública. Proponer cancelar |

**Cambios de estado propuestos:**

- Pasar a *Done*: Features EBI-12 a EBI-15 (todas sus historias hechas); EBI-125 y EBI-127 (los resolvió S1-02, #55);
  EBI-128 y EBI-144 (los resuelve este PR); EBI-11 y EBI-115 al fusionar el cierre.
- Cancelar EBI-130: su revisor propuso no hacer nada.
- Sacar de Triage al Sprint 2: EBI-135, EBI-140, EBI-141, EBI-142 y EBI-145. Al Sprint 3: EBI-136 y EBI-139 (ya
  asignados así).
- EBI-84 (S2-08): añadir el reintento de un fallo pasajero del modelo (hallazgo 17), el recuento por trabajo
  (hallazgo 28) y la reconciliación del documento «En cola» sin trabajo (revisión de #66), si no entra en EBI-147.

**Descartados con motivo:** hallazgos 18 y 27 (documentos y requisitos anteriores a S1-06 y S1-07: se recrea la
licitación en local, y desde EBI-84 basta «Reextraer»); 15 (aceptado como límite); 20 (queda escrito en `design.md` de
`extraer-requisitos`).


## 4. Sprint siguiente

El Sprint 2 ya está desglosado en issues (S2-01 a S2-12). Lo que cambia con lo aprendido:

- EBI-147 va primero, antes de S2-02 (EBI-46).
- S2-03 (EBI-47) y S2-04 (EBI-48) deben recoger la normalización de tablas con texto nativo (EBI-135), que comparte
  código con el OCR de tablas.
- S2-11 (EBI-103), el primer proceso de desarrollo anotado, es lo que permite la evaluación `dev` del close de S2.
- **Replanificar S2 a S8 antes del planning de S2.** Las horas reales de S1 (15 h) superan en un 67 % las estimadas
  (9 h), por encima del 30 % del criterio de EBI-115. Lo que no quepa sale de la línea de corte con la aprobación del
  autor. Los sprints duran de 2 a 3 días (MJ, 18-dic).

## 5. Documentos vivos (en este PR)

- `design.md` de 14 changes y la spec de `extraer-requisitos`, con las decisiones de «Pendiente para el close».
- ADR-003 §2.2 (índice implementado frente a lo congelado), ADR-005 (transitivas de pdfplumber y licencias), ADR-007
  §8.4 (pruebas fuera del Contact set, EBI-128) y ADR-008 §3.2, §3.5, §3.7 y §3.17.
- `README.md`: estado actual, C4 nivel 3 y estado de las Features del Sprint 1. `CLAUDE.md`: el frontend ya existe.

Fuera de este PR, para el planning de S2: PRD §5.1 y §5.2 (categorías, desempate y obligaciones del contratista)
llegan con EBI-136.

## 6. Retro del proceso

Las lecciones y su verificación están en `S1-lessons.md` (L1 a L9). Entran en este PR: L4 (herramientas del tester y
hook, EBI-144). Las demás (L1, L3, L5 a L8) son cambios de `dor-dod.md` y de las skills `implement-story`, `gate-review`
y `sprint-planning`: se proponen para que MJ elija cuáles entran en este PR y cuáles en un `factory/` aparte.

## 7. Especialización y revisores diferidos

Sin cambios. Gate 2 encontró fallos reales en #69, #71, #79 y #95 que se corrigieron en el mismo PR, así que los tres
revisores siguen en todo PR de historia que les corresponda. No hay datos de coste en tokens por agente para justificar
otro reparto de modelos (ADR-007 §13: «no medido»).

## 8. OpenSpec

Archivados 17 de 18 changes (`openspec/changes/archive/2026-12-18-*`) con sus specs en `openspec/specs/`.
`extraer-requisitos` queda abierto hasta EBI-146. Las tareas de evaluación local se marcaron con la evidencia de cada
PR.
