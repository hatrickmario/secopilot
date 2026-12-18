# ADR-007 · Agentic Software Factory

| Campo | Valor |
|---|---|
| Estado | **Aceptado** |
| Versión | 1.8 (2026-12-15). El estado del sprint se versiona durante el run, no solo en el close, para que los dos ingenieros lo vean igual al empezar a trabajar (§8.3). v1.7 (2026-12-12). Resultado de las validaciones de S0-boot y alternativas adoptadas (§15.4): plan B de orquestación, un worker nuevo por historia, `safe-bash` por tipo de agente y sandbox de Bash para el gold set. Desviaciones del Sprint 0 decididas por el autor (§15.1 y §7.3). v1.6 (2026-12-11): Excepción de aprobación en solitario para cuando solo trabaja un ingeniero (§5.3.1). v1.5 (2026-12-11): Definición de listo (DoR) en el sprint planning (§7.1). v1.4 (2026-12-11): Reparto de modelos y effort revisado y reglas de operación por ventana de 5 h (§6.4, §10.3, §10.4). v1.3 (2026-12-11): concilia la factory con ADR-008 (§8.5). v1.2 (2026-12-11): Se alinea con ADR-008 y el PRD 1.6: sin modelo real en la CI, gold set solo en local y equipo de dos ingenieros. La v1.1 (2026-12-10) incorporó la revisión adversarial y una segunda verificación. |
| Decisores | Los dos ingenieros del equipo del TFM. Comparten los papeles de Product Owner y Tech Lead |
| Alcance | Factory genérica y reutilizable. El MVP «gap analysis de pliegos» es su primera instancia (§14). |
| Implementación | Construida en el **Sprint 0** (§15): perfil, agentes, skills, hooks y CI en `master`. Validaciones de arranque en §15.4. |
| Evolución | Es una v1 mínima. Cambia sprint a sprint mediante `/sprint-close` (§7.3), y cada cambio relevante se registra como versión nueva de este ADR o como ADR nuevo. |

---

## 1. Contexto

Queremos desarrollar software de calidad con agentes de IA coordinados, a partir de un backlog que ya existe. La intervención humana se concentra donde más valor aporta: **requisitos, lógica y diseño**.

Punto de partida:

- **Backlog en Linear.** Cada *milestone* es un sprint, cortado con *vertical slicing* para que cada uno entregue valor. Hay *Features* (padre) con *issues* hijos (historias). Existen un PRD y ADRs de referencia.
- **Detalle progresivo.** Solo los sprints 0 y 1 están detallados. Los siguientes se refinan con lo aprendido en los anteriores.
- **Stack de los productos objetivo:** Python. El primero es un RAG con agentes en LangChain/LangGraph que apoyan el gap analysis.
- **Gold set** para medir la calidad del comportamiento de IA del producto. Contiene documentos reales con datos personales y **solo existe en local**, en las máquinas del equipo (PRD §7.1).
- **Reglas del producto que la factory respeta (ADR-008):** las pruebas y la CI no usan la clave de la API ni red; el modelo real solo se usa en producción y en corridas de evaluación que lanza una persona; en las pruebas el modelo se sustituye por `ClienteReproductor` (grabaciones) o `ClienteSimulado`, y las grabaciones las genera una persona con `make grabar`.
- **Herramientas:** Claude Code (subagentes, skills, hooks), OpenSpec, Superpowers, grill-me, `/code-review` de Claude Code, Linear (MCP), GitHub (`gh` y Actions).
- **Dos ingenieros**, con pocas horas semanales cada uno (PRD §1). Los agentes trabajan con la identidad de GitHub y Linear del ingeniero que los lanza (§5.3).
- **«El humano»**, en este ADR, es cualquiera de los dos ingenieros. Cuando importa quién, se distingue entre el **lanzador** (quien lanza la fase y cuyos agentes actúan con su identidad) y el **aprobador** (el otro ingeniero).

**Problema:** ¿cómo organizar agentes, skills, compuertas y puntos de control humano para que el loop produzca código correcto y trazable sin sobredimensionar un MVP?

## 2. Criterios de decisión

| ID | Criterio |
|---|---|
| D1 | **Calidad demostrable.** Nada se da por hecho sin evidencia: pruebas en verde, CI y revisión. |
| D2 | **Atención humana donde importa:** requisitos, diseño y umbrales. No en cada PR. |
| D3 | **Poco código propio.** La factory no debe convertirse en un segundo producto (lo que sí hay que construir se lista en §15). |
| D4 | **Reutilizable.** El proceso es independiente del producto; lo específico va en el perfil de proyecto. |
| D5 | **Seguro ante bucles y atajos.** Un agente no puede «ponerse en verde» debilitando pruebas o compuertas. |
| D6 | **Coste proporcional.** Cada agente usa el modelo más barato que hace bien su trabajo. |
| D7 | **Aprende sprint a sprint.** Las lecciones cambian el proceso, el backlog y la documentación viva. |

## 3. Opciones consideradas

| Opción | Descripción | A favor | En contra |
|---|---|---|---|
| **A. Nativa en Claude Code** ✅ | Skills `SKILL.md` y subagentes `.claude/agents/*.md`. Hooks y CI como compuertas. | Poco código propio (D3). HITL natural: cualquier fase la lanza una persona. Usa directamente Superpowers, grill-me, `/code-review` y OpenSpec. | La orquestación depende de que el modelo siga la skill. Se mitiga poniendo las garantías en CI (§9) y no en el prompt. |
| B. Orquestador programado | LangGraph o Agent SDK con la máquina de estados en código, invocando Claude Code headless. | Reproducible y auditable. | Construir un segundo producto antes del producto (viola D3). Mezcla el LangGraph de la factory con el del producto. |
| C. Híbrida | A para planning y close; un *workflow script* determinista para el fan-out del run. | Más determinismo en la fase más paralela. | Prematuro sin datos. Queda como evolución (§16). |

**Decisión: opción A.**

---

## 4. Visión general

```mermaid
flowchart LR
  LN[(Linear<br/>Milestone = Sprint)] --> SP["/sprint-planning<br/>(humano + sesión principal)"]
  SP --> PPR[PR de planning<br/>changes + plan de lotes]
  PPR --> H1{{HITL-1<br/>el otro ingeniero etiqueta hitl-approved + merge}}
  H1 --> SR["/sprint-run"]
  SR --> ORC[Orquestador]
  ORC --> L1[Lote 1 · worktree]
  ORC --> L2[Lote 2 · worktree]
  subgraph L1S[" por cada historia del lote "]
    T[tester<br/>pruebas en rojo] --> D[worker-dev<br/>TDD hasta verde] --> G[Gate 1 CI<br/>+ Gate 2 revisores]
  end
  L1 --> T
  G -->|verde| M[Merge autónomo<br/>historia siguiente]
  G -->|rojo, quedan reintentos| T
  G -->|rojo, quedan reintentos| D
  G -->|reintentos agotados| B[[Bloqueada → humano]]
  M --> ORC
  ORC -->|lotes terminados| SC["/sprint-close"]
  SC --> H2{{HITL-2<br/>issues nuevos o cambiados}}
  SC --> CPR[PR de cierre<br/>archive · docs vivos · trazabilidad]
  H2 --> LN
```

Tres reglas sostienen el diseño:

1. **Las fases las arranca una persona** (o la sesión principal con su autorización explícita). Ningún agente inicia un sprint por su cuenta.
2. **Las garantías están en CI.** Los hooks detienen pronto los errores más comunes, pero son una primera línea, no la garantía (§10). Los revisores agénticos añaden criterio y no sustituyen a ninguna de las dos capas.
3. **La verdad está en Linear y GitHub.** El estado de los issues y los PRs fusionados mandan. Los archivos del sprint son una caché que se reconstruye desde ellos (§8.3).

---

## 5. Puntos de control humano (HITL)

### 5.1 Decisiones humanas obligatorias

| ID | Decisión | Cuándo | Qué se aprueba |
|---|---|---|---|
| **HITL-1** | Aprobar el sprint antes del run | Fin de `/sprint-planning` | Changes de OpenSpec (`proposal.md`, deltas de `specs/`, `design.md`, `tasks.md`) y el plan de lotes |
| **HITL-2** | Aceptar issues nuevos o modificados | `/sprint-close` | Issues `agent-proposed`, cambios de alcance, divisiones y replanificaciones |
| **HITL-3** | Cambiar cualquier ruta protegida | Cuando se proponga | Umbrales, CI, configuración de calidad, agentes, skills, hooks, perfil y specs vigentes (lista en `protected_paths`, §14) |
| **HITL-4** | Evaluar con el modelo real | Historia que toca `ai_sensitive_paths` (§7.2) y cierre del sprint (§7.3) | La persona genera las grabaciones (`make grabar`), ejecuta en su máquina la evaluación sobre el gold set local y acepta o rechaza el resultado frente a la línea base |

**Sin humano:** el merge a `master` de un PR de historia. Es autónomo si se cumplen Gate 1 y Gate 2 (§9) y el PR no toca rutas protegidas. Las historias que tocan `ai_sensitive_paths` nunca se fusionan solas: pasan por HITL-4.

**Por qué agentes, skills, hooks y perfil son rutas protegidas:** si no lo fueran, un agente podría ponerse en verde rebajando sus propias compuertas o ampliando sus propios permisos (D5).

### 5.2 Cómo queda registrado cada HITL

| HITL | Registro | Lo comprueba |
|---|---|---|
| HITL-1 | El **aprobador** pone la etiqueta **`hitl-approved`** en el **PR de planning** y lo fusiona. Un change presente en `master` es un change aprobado. | Check `protected-diff` (§9.1): un PR que toca rutas protegidas, incluidas `openspec/specs/**` y los `proposal.md`/`design.md` de los changes, solo pasa con la etiqueta. Por eso un PR de historia no puede colar un change. |
| HITL-2 | El humano mueve el issue de *Triage* a *Backlog* (o al milestone) en Linear. | `traceability-auditor` (§7.4) |
| HITL-4 | La persona hace commit de las grabaciones en la rama de la historia, añade al PR la sección `## Evaluación local` con métricas agregadas (sin texto de documentos ni datos personales), actualiza `eval/linea-base.json` si acepta un cambio de nivel. El **aprobador** revisa la evidencia y pone `hitl-approved`. | Checks `ai-evidence` y `protected-diff` (§9.1) |
| HITL-3 | PR con la etiqueta `hitl-approved`, puesta por el **aprobador**. Los cambios en rutas protegidas se escriben **en el checkout principal**: los hace un ingeniero, desde su editor o con la sesión principal bajo su supervisión (planning y close incluidos). Los agentes del run solo escriben en `.worktrees/`, donde esas rutas están bloqueadas (§10.2). | Check `protected-diff` |

### 5.3 Dos ingenieros y una identidad por agente

Los agentes no tienen cuenta propia: actúan con la de GitHub y Linear del **lanzador**. Por eso un PR de los agentes figura como del lanzador, y GitHub no le deja aprobarlo con una revisión. El registro de aprobación es la etiqueta `hitl-approved`, con esta regla:

- **La etiqueta solo vale si la pone alguien distinto del autor del PR**, es decir, el **aprobador**. El check `protected-diff` consulta en la API de GitHub quién puso la etiqueta (eventos `labeled` del PR) y la ignora si fue el autor. Así, aunque un agente consiguiera poner la etiqueta, actuaría con la identidad del lanzador y no contaría.
- Lo mismo vale cuando el lanzador escribe a mano un cambio protegido: el otro ingeniero lo aprueba. Ningún ingeniero se aprueba a sí mismo.

Mitigaciones que se mantienen como primera línea:

- El hook `safe-bash` bloquea los comandos que añaden la etiqueta `hitl-approved` o que fusionan PRs con rutas protegidas.
- El hook `protect-linear` bloquea que un agente mueva issues fuera de *Triage* (HITL-2 lo hace cualquiera de los dos ingenieros).
- El `traceability-auditor` lista en cada close los PRs con `hitl-approved` y quién puso la etiqueta, para revisarlos en el cierre.

**Coste:** cada HITL-1, HITL-3 y HITL-4 necesita al segundo ingeniero. Con pocas horas por semana, el planning y el close se hacen juntos, y las historias de IA se agrupan para que una sesión de HITL-4 cubra varias.

**Riesgo residual:** en Linear no se distingue al agente del lanzador. Se acepta y lo cubre la auditoría de trazabilidad.

**Evolución prevista:** dar a los agentes una identidad propia (GitHub App o usuario bot). Así cualquiera de los dos ingenieros podría aprobar con una revisión real de GitHub (§16).

#### 5.3.1 Excepción: aprobación en solitario

Cuando solo trabaja un ingeniero, exigir al segundo bloquea los PR con rutas protegidas. Para ese caso, el autor puede aprobar su propio PR si se cumplen las tres condiciones:

1. El perfil de la **rama base** la habilita: `hitl_solo.habilitado: true` en `.factory/profile.yaml`, y el login del autor está en `hitl_solo.ingenieros`. Activarla o desactivarla es un cambio protegido.
2. El autor pone él mismo la etiqueta `hitl-approved`.
3. El cuerpo del PR, o un comentario del propio autor, empieza un bloque con «Aprobación en solitario» (con o sin `## `) seguido del motivo, de al menos 20 caracteres. Da igual el orden entre la etiqueta y el comentario. Un comentario del autor que contiene «solitario» dispara el flujo `reevaluar-aprobacion`, que relanza los trabajos fallidos del último `ci` del PR. Los checks releen la descripción, las etiquetas y los comentarios en la API, no en la foto del evento.

Con eso, `protected-diff`, `ai-evidence` y `trace` aceptan la etiqueta, dejan un aviso en la CI y el motivo queda en el PR.

Por qué es trazable: la etiqueta, quién la puso y el motivo quedan en el PR. El `traceability-auditor` lista en el close los PR aprobados en solitario, y el otro ingeniero los revisa después.

Riesgo: los agentes actúan con la identidad del autor, así que la CI no puede distinguirlos. Lo cubre el hook `safe-bash`, que bloquea que un agente añada la etiqueta o escriba la sección. Es una primera línea, como en el resto de §5.3. Por eso la excepción es para el trabajo del ingeniero en el checkout principal, no para el run.

Alternativas descartadas:
- Quitar `protected-diff` mientras trabaja uno solo: pierde el registro de quién aprobó qué.
- Una etiqueta distinta (`hitl-solo`): duplica la regla en todos los checks, y el motivo escrito ya distingue el caso.
- Una revisión de GitHub: GitHub no deja que el autor apruebe su propio PR.

### 5.4 Escalado

El loop **escala al humano** cuando se agotan los reintentos (§10.3), aparece una ambigüedad que cambia el resultado, Linear y OpenSpec se contradicen, o hace falta tocar una ruta protegida.

---

## 6. Agentes

### 6.1 Jerarquía y modo de orquestación

Hay dos modos. **El Sprint 0 decide cuál se usa** (§15, validación V1). **Decidido en v1.7: plan B** (`orchestration_mode: B`). Un subagente no tiene las herramientas `Agent` ni `SendMessage`, así que no puede lanzar ni reanudar subagentes (§15.4). El plan A queda como referencia por si una versión futura de Claude Code lo permite.

**Plan A: orquestador en segundo plano** (referencia de diseño)

```text
Sesión principal (humano)                                     nivel 0
 └─ sprint-orchestrator (background, memory: project)         nivel 1
     ├─ worker<k>-dev, tester         (escritura, worktree del lote)   nivel 2
     └─ revisores de Gate 2           (solo lectura)                   nivel 2
```

`/sprint-run` lanza el orquestador con la herramienta `Agent`. El orquestador avanza hasta que tiene que esperar (a sus agentes o a la CI) y termina su turno. La sesión principal lo reanuda con `SendMessage` cada vez que recibe una notificación. Requiere `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=3` (también es el valor por defecto documentado), y la sesión del humano debe permanecer abierta durante el run.

**Plan B: la sesión principal orquesta** (respaldo)

```text
Sesión principal (humano) ejecuta la skill sprint-run          nivel 0
 ├─ worker<k>-dev, tester                                     nivel 1
 └─ revisores de Gate 2                                       nivel 1
```

Hace lo mismo con un nivel menos. Se usa si el Sprint 0 demuestra que en el plan A un subagente en segundo plano no puede lanzar ni reanudar subagentes, o que sus permisos no se resuelven bien.

**En ambos modos:**

- El **`traceability-auditor`** lo lanza la sesión principal en `/sprint-close`.
- Los permisos se resuelven con allowlists declaradas de antemano (`settings.json` y el campo `tools` de cada agente, §6.4), no con confirmaciones interactivas a mitad del run.
- **«Orquestador»** significa el agente `sprint-orchestrator` en el plan A y la sesión principal en el plan B. Es el único que escribe `S<n>-status.md`, `-findings.md` y `-lessons.md`.

### 6.2 Lotes de trabajo y workers

- En `/sprint-planning` las historias se agrupan en **lotes**: conjuntos ordenados de historias que conviene hacer juntas porque dependen unas de otras, tocan los mismos archivos o contratos, o comparten contexto.
- **Cada lote tiene su propio `worker<k>-dev`**, que recorre las historias en orden. *v1.7 (V4):* como un worker no se puede reanudar, cada historia lleva un agente `dev` **nuevo**, y el contexto del lote pasa en un **resumen del lote** que el orquestador guarda en `S<n>-status.md`: por cada historia, sus commits, las decisiones que tomó y los hallazgos que afectan a las siguientes.
- Los lotes corren en paralelo, hasta `max_parallel_devs`. Si hay más lotes que ese máximo, los demás esperan.
- **Un lote nuevo siempre lleva un worker nuevo**, para no mezclar contextos.
- En la v1 los workers son **genéricos**: una sola definición `dev.md`. Lo que limita dónde escribe cada uno es el *Contact set* de cada historia (§8.4). La especialización se decide en `/sprint-close` (§6.5).

### 6.3 Separación entre implementar y probar

Quien implementa no define qué significa «correcto».

| Agente | Escribe | No puede |
|---|---|---|
| `tester` | `backend/tests/aceptacion/**` (salvo `requisitos.yaml`): pruebas de caja negra por escenario, marcadas con `fr` y `scenario` (§8.4), contra la **interfaz pública que fija `design.md`**, escritas **antes** de implementar. Commits con el trailer `Role: tester`. | Tocar nada fuera de `backend/tests/aceptacion/**` |
| `worker<k>-dev` | Archivos de su *Contact set* y `backend/tests/unitarias/**`, con TDD. Commits con el trailer `Role: dev`. | Tocar `backend/tests/aceptacion/**` ni marcar pruebas como `skip`/`xfail` |
| `test-reviewer` | Nada (solo lectura) | Corregir código |

Lo garantiza el check `protected-diff` (§9.1) en los dos sentidos: los cambios en `backend/tests/aceptacion/**` solo pueden venir de commits `Role: tester`, y los commits `Role: tester` solo pueden tocar `backend/tests/aceptacion/**`. En las historias de interfaz (desde S1-13a), la carpeta del tester es también `frontend/src/aceptacion/**`: pruebas de Vitest y sus respuestas fijas, con el id del escenario al principio del nombre. El hook es solo un aviso temprano.

**Regla de bugs:** si se encuentra un bug, el `tester` escribe primero una prueba de regresión que lo reproduce (rojo) y después la historia vuelve al dev.

**Si el fallo está en las pruebas** (pruebas débiles o erróneas según `test-reviewer`), la historia vuelve al `tester`. Las vueltas al tester y al dev cuentan contra los mismos reintentos (§10.3).

### 6.4 Catálogo de agentes y modelos

Criterio (D6): **Opus** para juicio, coordinación de largo alcance y revisión de lo que escribe Sonnet (un modelo distinto al que escribe tiene menos puntos ciegos en común); **Sonnet** para escribir código y pruebas; **Haiku** para tareas mecánicas con salida verificable (ningún agente de la v1 lo usa). El **effort** pesa casi tanto como el modelo: por defecto `medium`, y solo sube cuando una historia falla (§10.3). Fable no se asigna por defecto: requiere autorización del humano en un bloqueo concreto.

**Agentes de la v1** (se construyen en el Sprint 0):

| Agente | Modelo · effort | Herramientas / permisos | Por qué este modelo |
|---|---|---|---|
| Sesión principal: planning y close | Opus · medium | La del humano | Planning y close con los ingenieros: arquitectura, grilling, decisiones. Puede subirse a `high` puntualmente (`/effort`) en un paso de diseño difícil o un spike, nunca por defecto |
| Sesión principal durante el run | Opus · medium | La del humano | En el plan A solo lanza el orquestador y le pasa las notificaciones; en el plan B orquesta. Se usa **una sesión nueva** para el run, no la del planning, para no volver a procesar ese contexto en cada notificación (§10.4) |
| `sprint-orchestrator` (solo plan A) | `opus` · medium | `Agent`, `SendMessage`, Linear MCP, Bash limitado (`git worktree`, `git fetch/push` de ramas de historia, `gh pr create/checks/update-branch/merge`, `gh workflow run`). Escribe solo en `backlog/sprints/**`. `memory: project` | Coordina el plan aprobado durante horas: sus errores son caros. Mantiene el contexto corto (§10.4) |
| `worker<k>-dev` | `sonnet` · medium (reintento: `high`, §10.3) | Edit/Write; Bash restringido a: `make estatico\|unitarias\|contrato\|test`, `uv run pytest`, `uv add`, `uv run python -m secopilot.api.exportar_openapi`, `git add\|commit` (sin push). `permissionMode: acceptEdits`, `maxTurns` acotado | Escribir código con TDD, con buena relación coste/calidad |
| `tester` | `sonnet` · medium | Edit/Write; Bash restringido a: `uv run pytest tests/aceptacion` (desde `backend/`), `git add\|commit` (sin push). `permissionMode: acceptEdits` | Traducir escenarios WHEN/THEN a pruebas es una tarea acotada |
| `test-reviewer` | `opus` · medium | Solo lectura + `make unitarias` y `uv run pytest`. **Entrada acotada:** diff de pruebas, escenarios del change y resultado de G1; no lee el código de producto entero | Las pruebas definen «correcto». Un modelo distinto al del tester (Sonnet) detecta mejor las pruebas débiles |
| `design-principles-reviewer` | `opus` · medium | Solo lectura | Juzga el diseño frente a `design.md`, los ADRs y el C4. Solo se lanza cuando hace falta (§9.2) |
| `traceability-auditor` | `sonnet` · medium | Linear MCP, `gh` (lectura), lectura del repo y `openspec`. Escribe en Linear (estados y enlaces) y en `S<n>-traceability.md` | Cruzar varias fuentes y distinguir lo mecánico de lo que cambia el alcance |
| `/code-review` (integrada en Claude Code) | effort `medium`; `low` en PRs pequeños (umbral de líneas cambiadas en el perfil, fijado en S0) | Lo invoca `gate-review` con el número de PR como objetivo | Bugs de corrección en el diff |

**Revisores diferidos** (no se construyen en la v1; se activan en un `/sprint-close` cuando las métricas de §13 lo justifican):

| Agente | Qué cubriría | Qué lo cubre mientras tanto |
|---|---|---|
| `contract-keeper` | Impacto de un cambio de contrato en otros consumidores | G4 `contrato` de Gate 1 (`openapi.json`) |
| `auditor` | Seguridad y alcance no declarado | G5 `auditoria`, ruff `S` (G0), `/code-review` y *Contact set* |
| `ai-eval-runner` | Interpretar regresiones del gold set a partir de las métricas agregadas | La persona que ejecuta la evaluación local (HITL-4) |

**Restricción de Bash por agente:** se declara en el campo `tools` de cada agente con patrones de permiso (p. ej. `Bash(uv run pytest:*)`). Si el Sprint 0 demuestra que no se puede (validación V5), la restricción pasa al hook `safe-bash` según el tipo de agente (V2). En cualquier caso, la garantía final es la CI (`protected-diff`).

**Los modelos se fijan por alias** (`opus`, `sonnet`, `haiku`) y se revisan en cada close. Los IDs de referencia a fecha de este ADR son `claude-opus-5-5`, `claude-sonnet-5-5` y `claude-haiku-5-5`.

**Prohibido:** `permissionMode: bypassPermissions` en cualquier agente.

### 6.5 Especialización de agentes

En la v1 los workers son genéricos. En cada `/sprint-close` (paso 7) se revisa, con las métricas de §13, si conviene especializarlos:

- **por rol:** backend, full-stack;
- **por tecnología o dominio:** `ai-service` (LangGraph, prompts), `rag` (ingesta, índice, retrieval);
- **transversal:** `security`, `observability`.

**Cuándo especializar:** cuando los reintentos o los hallazgos de Gate 2 se concentran en un área, o cuando un worker repite el mismo contexto de dominio en cada lote.

**Cómo se hace:** se crea una definición propia (por ejemplo `rag-dev.md`) con sus skills, instrucciones y, si se justifica, otro modelo. El planning asigna los lotes según la especialidad.

**Cómo se valida:** se prueba un sprint y se compara con el anterior; si no mejora, se revierte. Es un cambio protegido (HITL-3).

---

## 7. Ciclo de sprint

### 7.1 `/sprint-planning <n>`

**Ejecuta:** la sesión principal con el humano.
**Entrada:** milestone `S<n>` de Linear, PRD, ADRs, C4 y `S<n-1>-lessons.md`.
**Salida:** PR de planning fusionado con la etiqueta `hitl-approved` (HITL-1).

| Paso | Acción | Skills / comandos |
|---|---|---|
| 1 | Leer el milestone: Features, historias y comentarios (paginando hasta el final). Leer las lecciones del sprint anterior. | Linear MCP |
| 2 | Para cada historia: ¿criterio de aceptación observable? ¿dependencias? ¿qué bounded contexts y contratos toca? ¿afecta al comportamiento de IA? | Lista de verificación en `S<n>-plan.md` |
| 3 | **Eliminar ambigüedad** con el humano, pregunta a pregunta, hasta que no quede nada que cambie el resultado | `grill-me` (`mattpocock-skills:grilling`) |
| 4 | Si hay **alta incertidumbre técnica**: *spike* acotado en el tiempo, con una sola pregunta y un criterio de salida. Su código vive en `spikes/` y nunca se importa desde `backend/src/`. | `/opsx:explore`, `mattpocock-skills:prototype` |
| 5 | **Diseño**: límites de módulos, contratos e **interfaz pública** de cada historia | `architecture`, `mattpocock-skills:domain-modeling` |
| 6 | Convertir cada historia en un change de OpenSpec con los bloques de §8.4 (`Contact set`, `Contracts changed`). Validar. | `backlog-to-change` → `/opsx:propose`; `openspec validate --strict` |
| 7 | Derivar la **lista de pruebas** por escenario e incluirla en `tasks.md` | `superpowers:test-driven-development` |
| 8 | **Plan de lotes:** agrupar por dependencias, issues en común, archivos o contratos compartidos y sinergias; ordenar cada lote; comprobar que los lotes son independientes entre sí (§8.2). Las dependencias entre lotes que no se puedan evitar se declaran. | `superpowers:writing-plans` |
| 9 | **Comprobar el DoR** de cada issue (lista de abajo), incluida la **lectura en frío**: un subagente nuevo, sin el contexto del planning, lee el issue y su change y devuelve sus preguntas; las respuestas se escriben en el issue. El resultado por issue queda en `S<n>-plan.md` | `Agent` (subagente nuevo), lista en `S<n>-plan.md` |
| 10 | **HITL-1:** la sesión principal abre el PR de planning (changes + `S<n>-plan.md`). El **aprobador** lo revisa, pone `hitl-approved` y lo fusiona. | `gh` |

**Compuerta de salida:** no entra al run ningún issue que no cumpla el DoR. Las historias que lo cumplen y no dependen de una que no lo cumple sí pueden arrancar.

**Definición de listo (DoR).** Un issue puede entrar al sprint run cuando:

1. Todo issue hijo tiene Feature padre, y lo justifica un FR, una hipótesis o un riesgo escrito.
2. Sus criterios de aceptación son observables (dado, cuando, entonces) y nombra cómo se verifica: una orden o una prueba.
3. Sus dependencias están cerradas, o están en el mismo sprint y ordenadas. No queda ninguna duda que cambie el resultado.
4. Si es de código, tiene su change de OpenSpec validado, con la lista de pruebas por escenario, aprobado por el otro ingeniero en el PR de planning.
5. Sus datos de prueba están identificados: sintéticos `SINT-` para las pruebas automáticas y, si pide una comprobación sobre un proceso real, dice qué archivo, qué valor esperado y quién la ejecuta. No usa `3-Evaluacion*/` salvo que el planning lo haya habilitado.
6. Si tenía incertidumbre técnica alta, su spike está hecho y su pregunta respondida.
7. Tiene tipo, estimación de esfuerzo (complejidad) y lo que deja al terminar. Si la estimación no cabe en menos de un tercio de la ventana de uso, se divide (§10.4).
8. Se sabe si puede ir en paralelo con otros issues: no comparte archivos ni contratos con los que corren a la vez (§8.2).
9. Un agente sin contexto lo ha leído en frío, y lo que preguntó está corregido en el issue.

### 7.2 `/sprint-run <n>`

**Ejecuta:** el humano la lanza; orquesta el agente del plan A o la sesión principal en el plan B (§6.1).
**Entrada:** plan de lotes aprobado (en `master`).
**Salida:** historias fusionadas con evidencia; hallazgos y lecciones registrados.

**El orquestador ejecuta el plan aprobado y no lo modifica.** Si hace falta cambiar un lote, lo escala al humano. Al arrancar crea (o reconstruye) `S<n>-status.md`, lo publica con `current` en un PR de estado (§8.3) y crea un worktree por lote (`.worktrees/lote-<k>`). Después lanza un worker por lote. Dentro de cada lote, las historias van **en orden y de una en una** (skill `implement-story`):

0. **Consultar el status** (v1.8). Leer `S<n>-status.md` en `origin/master` antes de empezar: si la historia ya está en curso, bloqueada, fusionada o no le toca, no se empieza. Las decisiones y pendientes que le afecten pasan al `tester` y al `dev`.
1. **Preparar.** Actualizar el worktree con el `master` más reciente, crear la rama `<LINEAR-ID>/<change-id>` y mover el issue a *In Progress*.
2. **Rojo.** El `tester` escribe las pruebas de aceptación y las ejecuta. Al menos una prueba nueva debe fallar por una **aserción**, no por un error de importación. Las que ya pasan (escenarios MODIFIED) se justifican. Hace commit con `Role: tester` y `Red-Evidence:` (salida resumida de pytest).
3. **Verde.** Un agente `dev` nuevo, con el resumen del lote en el prompt (§6.2, v1.7), implementa tarea a tarea de `tasks.md` con TDD hasta que pasan las pruebas de aceptación y las unitarias (`/opsx:apply`). Ante fallos inesperados usa `superpowers:systematic-debugging`.
4. **Compuertas locales.** `make test` (G0 + G1 + G4), más `superpowers:verification-before-completion`. El worker termina con un mensaje final que incluye sus **hallazgos y lecciones** en formato fijo (Anexo B).
5. **PR.** El orquestador hace push, abre el PR (copia el `Red-Evidence` en la descripción) y registra los hallazgos: los escribe en `S<n>-findings.md` y `S<n>-lessons.md` y crea los issues `agent-proposed` en *Triage*.
6. **Compuertas.** `gate-review`: Gate 1 y, si está en verde, Gate 2 (§9).
7. **Merge.** Si todo está en verde y la rama no está al día con `master`: `gh pr update-branch` (incorpora `master` con un commit de merge, sin reescribir historia ni forzar push) y Gate 1 se repite. Gate 2 se repite solo si la actualización cambió archivos del *Contact set*. Después merge (squash), issue a *Done* con enlaces de evidencia y siguiente historia del lote.
8. **Rojo.** Si algo falla, la historia vuelve al `tester` (fallo en las pruebas) o al worker (fallo en el código) según §10.3.

**Historias de IA** (las que tocan `ai_sensitive_paths`): el worker trabaja con `ClienteSimulado` y con las grabaciones que ya existan. Si una prueba necesita una grabación que falta (un prompt, esquema o parámetro nuevo invalida las anteriores, ADR-008 §3.11), el worker termina con estado `needs-recording` y no intenta fabricarla: las grabaciones son ruta protegida. El orquestador marca la historia `awaiting-human` y **su lote espera**; los demás lotes siguen. La persona completa HITL-4 en el worktree del lote y avisa en la sesión principal; entonces la historia continúa en el paso 4.

Al terminar un lote, el orquestador elimina su worktree. Cuando todos los lotes acaban (historias fusionadas o bloqueadas), publica el status final en un PR de estado y propone `/sprint-close`.

**Durante el run:**

- Un hallazgo fuera de alcance **no cambia el alcance del PR actual**: se registra y pasa a *Triage*.
- Las «skills candidatas» (patrones repetidos que una skill haría repetibles) se anotan en `S<n>-lessons.md`.

### 7.3 `/sprint-close <n>`

**Ejecuta:** el humano con la sesión principal.
**Entrada:** `S<n>-status.md`, findings, lessons (ya en `master` desde el run, v1.8), CI de `master`.
**Salida:** PR de cierre fusionado con `hitl-approved`, informe publicado y backlog actualizado.

| Paso | Acción | Skills / comandos |
|---|---|---|
| 1 | **Review:** ¿se cumple el objetivo del milestone? Se demuestra con E2E y con el gold set completo, no contando issues. La persona ejecuta en local la evaluación (HITL-4); al repositorio solo llegan métricas agregadas. *v1.7, decisión del autor:* cada close evalúa con la partición `dev`; la partición `test` se usa solo en la ejecución final, para no ajustar el sistema a ella. | `run-ai-eval --split dev` (prepara la corrida y lee el informe agregado; `--split test` solo en la ejecución final), E2E |
| 2 | **Feedback** del humano sobre el incremento real | `S<n>-review.md` |
| 3 | **Backlog:** proponer issues nuevos o modificados, divisiones y replanificaciones, cada uno con su razón → **HITL-2** | Linear MCP |
| 4 | **Detallar el sprint siguiente** con lo aprendido, si estaba sin detallar | `grill-me` |
| 5 | **Documentos vivos:** proponer cambios a PRD, C4, README y ADRs (uno nuevo por cada decisión transversal) y al slicing del backlog | — |
| 6 | **Retro del proceso:** convertir las lecciones en cambios de skills, agentes, hooks o modelos, cada uno con su forma de verificarlo el sprint siguiente. Crear las skills candidatas aprobadas. | `superpowers:writing-skills` |
| 7 | **Especialización de agentes** (§6.5) y **revisores diferidos** (§6.4): ¿conviene activarlos? | Métricas de §13 |
| 8 | **Archivar en OpenSpec** los changes con código fusionado, escenarios en verde y sin excepciones abiertas. Los demás siguen activos, con su justificación. | `/opsx:verify` → `/opsx:archive` |
| 9 | **Auditoría de trazabilidad** (§7.4) | `traceability-audit` |
| 10 | **PR de cierre:** archivos del sprint, docs vivos, archivo de OpenSpec y cambios de proceso aprobados. Lo revisa y fusiona el **aprobador** con `hitl-approved` (toca rutas protegidas). Informe `S<n>-report.md` publicado en el milestone de Linear. | `gh`, Linear MCP |

Los cambios de los pasos 5 a 8 solo se **proponen**: todos entran en el PR de cierre, que el humano aprueba.

### 7.4 Auditoría de trazabilidad

Objetivo: que **Linear, GitHub, OpenSpec y la documentación cuenten la misma historia** al cerrar el sprint. Se centra en lo que la CI no ve; el cruce escenario ↔ prueba ya lo garantiza el check `trace`.

| Cruce | Ejemplos de discrepancia |
|---|---|
| Linear ↔ GitHub | Issue *Done* sin PR fusionado; PR fusionado con el issue abierto |
| Linear ↔ OpenSpec | Historia sin change; change sin issue; change archivado con el issue abierto |
| Milestone ↔ sprint | Issues del milestone que no figuran en el status, o al revés |
| Docs vivos ↔ código | README, C4 o ADRs que mencionan componentes, contratos o comandos que cambiaron o ya no existen |
| Findings ↔ Triage | Hallazgos sin issue `agent-proposed`, o issues `agent-proposed` sin hallazgo de origen |
| Aprobaciones | PRs con `hitl-approved` en el sprint y quién puso la etiqueta; marca los que la recibieron del propio autor y su motivo de aprobación en solitario (§5.3.1) |

**Corrige por su cuenta** solo estados y enlaces de Linear que contradicen un PR fusionado. Nunca saca issues de *Triage*.

**Propone** todo lo demás (alcance, criterios, contenido de docs) dentro del PR de cierre.

**Salida:** `S<n>-traceability.md` con las discrepancias encontradas, las corregidas y las pendientes.

---

## 8. Coordinación y convenciones

### 8.1 Worktrees, ramas y PRs

- **Un lote = un worktree** en `.worktrees/lote-<k>` (en `.gitignore`, fuera de `.claude/`). Lo crea y lo elimina el orquestador. No se usa `isolation: worktree` en los agentes, porque daría a cada agente un worktree propio y el lote necesita uno compartido.
- **Una historia = una rama y un PR.** Cada rama sale del `master` más reciente, así que una historia solo arranca cuando sus predecesoras están fusionadas. Esto mantiene la trazabilidad uno a uno con Linear.
- En una historia, tester y worker trabajan **uno detrás de otro**, nunca a la vez. Si una historia se escala de modelo, **el lote espera** (§10.3).
- Los agentes trabajan en el worktree pasando su ruta a cada comando (`git -C .worktrees/lote-<k> …`, `uv run --directory .worktrees/lote-<k> …`) o con un `cd` previo. Cómo se expresa eso en la allowlist se valida en el Sprint 0 (V6).

### 8.2 Reglas de paralelismo

Dos historias solo pueden ir en **lotes distintos** (y correr en paralelo) si no comparten:

- archivos o módulos (*Contact set*);
- contratos públicos (esquemas Pydantic, estado de LangGraph, firmas de tools, API);
- migraciones de datos;
- rutas de IA (`ai_sensitive_paths`): un cambio ahí altera la evaluación del gold set, y en paralelo no se podría saber cuál de los dos causó una regresión;
- dependencias (`uv.lock`).

Las que comparten algo van **en el mismo lote**, donde se serializan de forma natural. Branch protection exige que la rama esté al día con `master` antes del merge (§7.2, paso 7).

### 8.3 Estado del sprint

| Archivo | Lo crea | Se commitea |
|---|---|---|
| `S<n>-plan.md` | Planning | En el PR de planning |
| `current` | Planning (apunta al sprint que se planifica); el close no lo toca | En el PR de planning (v1.8) |
| `S<n>-status.md`, `-findings.md`, `-lessons.md` | El planning crea el status inicial (historias en `todo`); el orquestador (agente en el plan A, sesión principal en el plan B) lo mantiene durante el run; el close lo cierra; cualquiera de los dos ingenieros cuando decide algo fuera del run | **Durante el run**, en PR de estado (v1.8). El PR de cierre lleva su versión final |
| `S<n>-review.md`, `-traceability.md`, `-report.md` | Close | En el PR de cierre |

**Fuente de verdad:** el estado de los issues en Linear y los PRs en GitHub. `S<n>-status.md` es su **resumen compartido**, en `master`: lo que un ingeniero (o su sesión de Claude Code) necesita para saber en qué punto está el sprint al empezar a trabajar, más lo que Linear y GitHub no guardan en un sitio (el orden de aprobación, las decisiones de los ingenieros y lo pendiente para el close). Si no coincide con Linear o GitHub, mandan ellos y se corrige el status. Si se pierde, el orquestador lo reconstruye desde Linear, GitHub y `S<n>-plan.md`.

*v1.8:* hasta v1.7 el status era una caché local que solo llegaba al repo en el PR de cierre. Con dos ingenieros, cada uno con su cuenta de Claude Code, el otro no veía el estado ni las decisiones hasta el close. Desde v1.8:

- **Qué lo dispara.** Se actualiza al arrancar el run, cuando una historia cambia de estado (PR abierto, fusionado, `blocked`, `awaiting-human`), cuando un ingeniero toma una decisión que afecta al sprint y, como mínimo, **antes de terminar cada sesión de trabajo**. Varias actualizaciones de una sesión pueden ir en un solo PR.
- **Cómo llega a `master`.** En un **PR de estado**: rama `factory/estado-s<n>-<desc>` desde el `master` más reciente, commits `docs(S<n>): …` con `Linear: <ID del issue «Ciclo del sprint» del milestone>` y `Role: main`, y solo archivos de `backlog/sprints/` (`current`, `S<n>-status.md`, `-findings.md`, `-lessons.md`). No toca rutas protegidas, así que no necesita `hitl-approved`: lo fusiona quien lo abre cuando la CI está en verde. Los PR de historia no tocan estos archivos, para no chocar entre lotes.
- **Quién lo lee.** Cada ingeniero, al empezar: `git switch master && git pull`, y el hook `inject-sprint-state` carga `current` y el status en la sesión. Antes de escribir en él, se parte del `master` más reciente; si otro PR de estado se fusionó entretanto, se integra (`git merge origin/master`) y se conservan las dos versiones.
- **Cabecera obligatoria:** objetivo, fechas, `Actualizado: <fecha>, por <ingeniero>` y `Próxima acción`, para que quien llega sepa qué hacer primero.

El hook `inject-sprint-state` lo carga al iniciar sesión. Formato mínimo (se pueden añadir secciones de decisiones y pendientes):

```markdown
# S3 — status
Objetivo: <una frase>
Actualizado: 2026-12-20, por <ingeniero>
| Lote | Worker | Orden | Historia | Change | Estado | Intentos | Modelo | PR | Bloqueo |
|---|---|---|---|---|---|---|---|---|---|
| 1 | worker1-dev | 1 | ENG-41 | add-gap-classifier | merged | 1 | sonnet | #52 | — |
| 1 | worker1-dev | 2 | ENG-42 | add-citation-check | in-review | 2 | sonnet | #55 | — |
| 2 | worker2-dev | 1 | ENG-47 | add-xlsx-export | in-progress | 1 | sonnet | — | — |
Próxima acción: esperar Gate 2 de ENG-42
```

### 8.4 Convenciones verificables por máquina

Los hooks y los checks de CI se construyen sobre estas convenciones; la skill `backlog-to-change` las aplica al generar cada change.

| Elemento | Convención |
|---|---|
| Ramas y tipos de PR | **Historia:** `<LINEAR-ID>/<change-id>` (p. ej. `ENG-42/add-citation-check`). **Planning:** `planning/S<n>`. **Cierre:** `close/S<n>`. **Factory** (cambios de proceso fuera de un close, y arranque del Sprint 0): `factory/<descripción>`. La CI deduce el tipo de PR del prefijo de la rama. |
| Trailers de commit | `Linear: <ID>`, `OpenSpec-Change: <change-id>`, `Role: tester\|dev`. El primer commit del tester añade `Red-Evidence: <resumen>`. |
| *Contact set* | En `tasks.md` de cada change, un bloque `## Contact set` con un glob por línea (p. ej. `backend/src/secopilot/dominio/vigencias/**`). Las pruebas quedan fuera: el hook `enforce-contact-set` permite siempre `backend/tests/unitarias/**`, `backend/tests/aceptacion/**` (salvo `requisitos.yaml`), `frontend/src/aceptacion/**`, `backend/openapi.json` si `## Contracts changed` no es `none` y el `tasks.md` del propio change (EBI-128, close del Sprint 1) |
| Cambios de contrato | En `tasks.md`, un bloque `## Contracts changed` con los contratos afectados, o `none` |
| Interfaz pública | Sección `## Public interface` en `design.md`: firmas, endpoints o esquemas que usan las pruebas de aceptación |
| Prueba ↔ escenario y FR | Cada prueba de aceptación lleva **dos marcadores**: `@pytest.mark.fr("FR-NN")` (ADR-008, trazabilidad con el PRD en G4) y `@pytest.mark.scenario("<change-id>:<slug-del-escenario>")` (trazabilidad con OpenSpec en `trace`). El slug es el título del `#### Scenario:` en minúsculas y con guiones. `scenario` se registra en `pytest.ini`, que usa `--strict-markers`. |
| Contrato de la API | `backend/openapi.json`, generado desde los esquemas de `secopilot.contrato` y regenerado con `sync-contracts` (ADR-008, G4) |
| Líneas base | Cobertura: no hay línea base; es bloqueante el 100 % de ramas en `dominio/` (ADR-008 §5.3). Gold set: `eval/linea-base.json`, versionado, solo con métricas agregadas. Lo actualiza la persona en HITL-4 cuando acepta un cambio de nivel. |
| Aprobación humana | Etiqueta de GitHub `hitl-approved`, válida si la pone alguien distinto del autor del PR, o el autor con la excepción en solitario (§5.3 y §5.3.1) |

**Mapeo de estados con Linear** (se configura en el Sprint 0):

| Status del sprint | Linear |
|---|---|
| `todo` | *Todo* |
| `in-progress` | *In Progress* |
| `in-review` | *In Review* (PR abierto) |
| `merged` | *Done* |
| `blocked` | Estado actual + etiqueta `blocked` |
| `awaiting-human` (HITL-4 pendiente) | *In Progress* + etiqueta `needs-eval` |
| Hallazgo nuevo | *Triage* + etiqueta `agent-proposed` |

### 8.5 Conciliación con ADR-008

ADR-008 decide la estructura del código, las pruebas y las barreras de calidad del producto. Donde los dos ADR se solapaban, esta tabla fija qué se usa. Lo que no aparece aquí no se solapa.

| Tema | ADR-007 (hasta v1.2) | ADR-008 | Decisión |
|---|---|---|---|
| Rama principal | `main` | — (el repositorio usa `master`) | `master` |
| Rutas del código | `src/<contexto>/**` | `backend/src/secopilot/<paquete>/**` | Las de ADR-008 (§3.15). Los *bounded contexts* del perfil son sus paquetes (§14) |
| Carpeta de aceptación | `tests/acceptance/` | `backend/tests/aceptacion/` | La de ADR-008 |
| Marcador de aceptación | `scenario` | `fr` y `requisitos.yaml` | **Los dos** en cada prueba: `fr` para la trazabilidad con el PRD (G4) y `scenario` para la de OpenSpec (`trace`). `requisitos.yaml` es ruta protegida |
| Pruebas unitarias del worker | `tests/unit/` | `backend/tests/unitarias/` | La de ADR-008 |
| Configuración de calidad y pruebas | `ruff.toml`, `mypy.ini`, `pytest.ini`, `.coveragerc` en la raíz | Secciones `[tool.*]` de `backend/pyproject.toml` | Archivos propios **dentro de `backend/`**, con el contenido de ADR-008 §5.3 (ADR-008 se ajusta). Así se protegen con un glob y un worker puede hacer `uv add` sin tocar una ruta protegida |
| Comprobaciones obligatorias | `lint`, `types`, `test`, `coverage` (diff-cover), `contracts`, `security`, `e2e` | G0 a G6 (`make`) | **Gate 1 = G0–G6 de ADR-008** más los checks propios de la factory (`openspec`, `trace`, `pr-metadata`, `protected-diff`, `ai-evidence`, `data-guard`). Desaparecen diff-cover y los snapshots `contracts/` |
| Cobertura | Mínimo sobre líneas cambiadas | 100 % de ramas en `dominio/`; global informativa | La de ADR-008 |
| Contratos | `contracts/*.schema.json` | `openapi.json` versionado (G4) | El de ADR-008; `sync-contracts` lo regenera |
| E2E | Condicional por `e2e_paths` | G3 en todo PR | El de ADR-008 |
| Mutación | Informativa en el close | Descartada por lenta; se reconsidera si la cobertura de ramas deja escapar defectos | La de ADR-008; queda como evolución (§16) |
| Aprobación de PR | Historias sin aprobación humana; rutas protegidas con `hitl-approved` del otro ingeniero | «PR obligatorio, una aprobación» | La de ADR-007 §5 (ADR-008 §8 se ajusta). Una revisión obligatoria en cada PR de historia pararía la factory |
| Harness de evaluación | `eval/run.py` | `secopilot.harness` | El de ADR-008; `eval/` solo guarda umbrales y línea base |

---

## 9. Compuertas de calidad

Esta sección es la **fuente de verdad** de qué se ejecuta, cuándo y qué bloquea. Qué comprueba cada nivel G0–G6 lo define ADR-008 §5.2. §12 explica la estrategia y remite aquí.

### 9.1 Gate 1 — CI determinista (GitHub Actions; bloquea el merge)

| Check | Qué verifica | Cuándo |
|---|---|---|
| `G0 estatico` | ruff (lint y formato), mypy estricto, fronteras con import-linter y lockfile coherente (`make estatico`) | Todo PR |
| `G1 unitarias` | Aceptación y unitarias sin servicios ni red, con `ClienteReproductor` o `ClienteSimulado`; 100 % de ramas en `dominio/` (`make unitarias`). Una grabación que falta hace fallar la prueba | Todo PR |
| `G2 integracion` | Repositorios, migraciones, cola y aislamiento contra servicios reales en local (`make integracion`) | Todo PR |
| `G3 e2e` | API y worker reales con implementaciones deterministas (`make e2e`) | Todo PR |
| `G4 contrato` | `openapi.json` igual al generado, documentación y trazabilidad FR ↔ `@pytest.mark.fr` (`make contrato`) | Todo PR |
| `G5 auditoria` | `pip-audit` y `gitleaks` (`make auditoria`) | Todo PR |
| `G6 humo` | Instalación limpia, arranque y harness sobre un proceso `SINT-` (`make humo`) | Todo PR |
| `openspec` | `openspec validate --strict` | Todo PR |
| `trace` | Cada escenario ADDED/MODIFIED del change tiene ≥1 prueba con `@pytest.mark.scenario` que pasa. Cualquier `skip`/`xfail` nuevo hace fallar el check salvo que el PR tenga `hitl-approved`. | PRs de historia |
| `pr-metadata` | Rama y trailers según el tipo de PR (§8.4). Un PR de historia solo toca `tasks.md` de su propio change dentro de `openspec/`. Si cambia `backend/openapi.json`, `## Contracts changed` debe declararlo. | Todo PR (reglas según el tipo) |
| `protected-diff` | Un PR que toca `protected_paths` requiere la etiqueta `hitl-approved` puesta por alguien distinto del autor del PR, o por el autor con la excepción en solitario (§5.3 y §5.3.1). Los cambios en `backend/tests/aceptacion/**` y `frontend/src/aceptacion/**` solo pueden venir de commits `Role: tester`, y esos commits solo pueden tocar esas carpetas. | Todo PR |
| `ai-evidence` | El PR tiene la sección `## Evaluación local` con las métricas agregadas de la partición `dev` frente a `eval/linea-base.json`, y la etiqueta `hitl-approved` (HITL-4). No ejecuta nada: solo comprueba la evidencia. | PRs que tocan `ai_sensitive_paths`, o que cambian en `uv.lock` algún paquete de `ai_sensitive_packages` |
| `data-guard` | Ningún documento (`pdf`, `docx`, `xlsx`, `zip`, imágenes) entra en el repositorio salvo sintéticos con prefijo `SINT-` en las rutas de fábricas de pruebas, y pliegos públicos y perfiles `SINT-` en `eval/gold-publico/`; ningún archivo bajo patrones del gold set completo. Los manifiestos de `eval/corridas/` no pueden contener texto de documentos. Complementa a `gitleaks`. | Todo PR |

**Integridad de la propia CI:**

- `ci.yml` se dispara también con `pull_request: labeled/unlabeled`, para que `protected-diff` se reevalúe cuando el aprobador pone la etiqueta. Necesita permiso de lectura de los eventos del PR (`pull-requests: read`).
- Los scripts de las compuertas (`tools/**`, `eval/**`) se ejecutan **desde la rama base (`master`)**, no desde la rama del PR. Así un PR no puede debilitar el check que lo evalúa. Además, esos scripts son rutas protegidas.

**Sin modelo real en la CI.** Ningún check usa la clave de la API ni llama al modelo, y el repositorio no guarda ningún secreto de la API (ADR-008 §5). Los niveles G0 a G6 son los de ADR-008 y la factory añade el resto de la tabla. La calidad del análisis con el modelo real la mide una persona en su máquina (HITL-4, §12.3), y la CI solo comprueba que esa evidencia está en el PR.

### 9.2 Gate 2 — revisión agéntica (solo lectura)

Se ejecuta si Gate 1 está en verde. Cada revisor clasifica sus hallazgos como **bloqueante**, **mejora** o **nota**.

| Revisor | Pregunta | Cuándo |
|---|---|---|
| `test-reviewer` | ¿Las pruebas fallarían si el código estuviera mal? | Todo PR de historia |
| `/code-review` | ¿Hay bugs de corrección en el diff? | Todo PR de historia |
| `design-principles-reviewer` | ¿Respeta `design.md`, los ADRs y los límites entre bounded contexts? | El PR declara contratos cambiados, o su *Contact set* abarca más de un bounded context |

**Regla de merge:** Gate 1 en verde y Gate 2 sin hallazgos bloqueantes. Las «mejoras» van a findings y no bloquean.

### 9.3 Definition of Done de una historia

- [ ] Change aprobado (en `master` por el PR de planning) y `validate --strict` en verde.
- [ ] Commit del tester con `Red-Evidence`.
- [ ] Gate 1 en verde sobre la rama al día con `master`.
- [ ] Gate 2 sin hallazgos bloqueantes.
- [ ] Issue en *Done* con enlaces al PR y al run de CI.
- [ ] Si toca `ai_sensitive_paths`: grabaciones hechas por la persona y sección `## Evaluación local` en el PR (HITL-4).
- [ ] Hallazgos fuera de alcance registrados (o «ninguno»).

---

## 10. Harness engineering y guardrails

### 10.1 Defensa en capas

| Capa | Qué aporta | ¿Garantía? |
|---|---|---|
| **CI + branch protection** en `master`: checks obligatorios de §9.1, sin push directo, rama al día | Nada roto, sin trazar o protegido sin aprobar llega a `master` | **Sí**, es la garantía |
| **Permisos**: `tools`/`disallowedTools` por agente, allowlist de Bash en `settings.json`, sin `bypassPermissions` | Cada rol solo puede hacer lo suyo | Parcial (Bash permite rodeos) |
| **Hooks** de Claude Code (§10.2) | Detienen pronto los errores comunes, antes de gastar un ciclo de CI | No: primera línea |
| **Revisores** de Gate 2 | Lo que la CI no ve: pruebas débiles, diseño, bugs | No |
| **Límites anti-bucle** (§10.3) | Gasto y tiempo acotados | Sí |
| **HITL** (§5) | Requisitos, alcance y umbrales | Humano |

### 10.2 Hooks de la v1 (`.claude/hooks/` + `settings.json`)

Todos los hooks normalizan cada ruta **relativa a la raíz del worktree que la contiene** antes de comparar globs. Leen `protected_paths` del perfil, nunca una lista propia.

`enforce-contact-set` añade al *Contact set* `backend/openapi.json` cuando `## Contracts changed` no es `none`.

| Hook | Evento | Comportamiento |
|---|---|---|
| `protect-paths` | `PreToolUse` (Edit/Write) | Bloquea (exit 2) las escrituras en `protected_paths` **dentro de `.worktrees/`**, que es donde escriben todos los agentes del run. No bloquea el checkout principal, donde la sesión principal trabaja con el humano en planning y close: esos cambios llegan a `master` solo por un PR con `hitl-approved`. |
| `enforce-contact-set` | `PreToolUse` (Edit/Write) | Para rutas dentro de `.worktrees/`: ruta → worktree → rama → change → `## Contact set`. Bloquea si la rama no corresponde a un change presente en `master` o si la ruta está fuera del *Contact set* (más `backend/tests/unitarias/**` y `backend/tests/aceptacion/**`). Si el hook recibe el tipo de agente (validar en S0), también restringe al tester a `backend/tests/aceptacion/**`. |
| `safe-bash` | `PreToolUse` (Bash) | Bloquea cualquier push forzado (`--force`, `--force-with-lease`, `+refspec`; no hace falta porque se usa `gh pr update-branch`), `--no-verify`, push a `master`, añadir la etiqueta `hitl-approved`, y escrituras por redirección o `sed -i` sobre `protected_paths` dentro de `.worktrees/`. *v1.7 (V5):* en un subagente de la factory (`agent_type` con definición en `.claude/agents/`), bloquea todo comando que no empiece por un prefijo `Bash(<prefijo>:*)` de su campo `tools`, porque ese campo no restringe Bash por sí solo. Comprueba cada comando de una cadena y rechaza sustituciones, subshells y `..`. |
| `protect-gold` | `PreToolUse` (todas las herramientas) | Bloquea cualquier llamada cuya entrada mencione la carpeta del gold set (la lee de la variable `golden_set.path_env` del perfil) o sus patrones de nombre. Se completa con reglas `deny` de `Read`/`Grep`/`Glob`/`Edit`/`Write` sobre esa carpeta en `.claude/settings.local.json`, que no se versiona. *v1.7 (V8):* el hook no ve rutas construidas en tiempo de ejecución; la garantía para Bash es el **sandbox de Bash** de Claude Code con `filesystem.denyRead` sobre la carpeta, `failIfUnavailable` y `allowUnsandboxedCommands: false`, que escribe `make proteger-gold`. Ningún agente lee el gold set: solo reciben métricas agregadas. |
| `protect-linear` | `PreToolUse` (herramientas MCP de Linear) | Bloquea sacar issues de *Triage*, borrar issues y modificar criterios de aceptación. |
| `wait-for-ci` | `PostToolUse` (Bash con `git push`) | Recuerda esperar a la CI (`gh pr checks --watch`) antes de declarar nada. |
| `inject-sprint-state` | `SessionStart` | Inyecta el status del sprint en curso (lo localiza `backlog/sprints/current`) y los bloqueos abiertos. |

### 10.3 Reintentos y escalado

Los valores están en el perfil (`retries_per_story`, por defecto 2).

**Qué cuenta como intento:** un ciclo completo hasta pasar por Gate 1 y Gate 2. Si el fallo está en las pruebas, la corrección del tester y la nueva pasada del worker forman **un solo** reintento.

| Intento | Quién | Modelo |
|---|---|---|
| Intento inicial | Worker del lote | `sonnet` · medium |
| Reintentos salvo el último | Worker del lote (y el tester, si el fallo está en las pruebas) | `sonnet` · high (el tester, con su modelo y effort) |
| **Último reintento** | Fallo de código: un agente `dev-escalated` (misma definición que `dev`, con `opus` y effort `high`) toma **solo esa historia**. Fallo de pruebas: el tester, con su modelo. | `opus` · high / `sonnet` |
| Agotados | La historia pasa a `blocked` con un informe: qué se intentó, evidencia y una pregunta concreta | Humano |

**Después de una escalada:** la historia siguiente la toma un `dev` nuevo en `sonnet`, y lo que hizo `dev-escalated` (commits y decisiones) entra en el resumen del lote (§6.2, v1.7). El agente escalado no continúa con el resto del lote.

Reglas adicionales:

- **Mientras una historia está en reintento, su lote espera.**
- Si una historia queda bloqueada, se bloquean las historias del lote que dependen de ella; las independientes continúan.
- **`maxTurns`** acotado en cada agente.
- **Una prueba intermitente (*flaky*) cuenta como fallo.** Nunca se reintenta hasta que salga verde.
- **Prohibido** que un agente borre, debilite o marque `skip`/`xfail` pruebas para pasar una compuerta. Lo garantizan `trace` y `protected-diff`. La única excepción es un PR con `hitl-approved`, es decir, una decisión del aprobador.

### 10.4 Operación por ventana de uso de 5 horas

El plan de Claude limita el uso por ventanas de 5 horas. Trabajar en paralelo no ahorra tokens: solo agota la ventana antes. Lo que más gasta no es el modelo sino **el contexto de los agentes que viven horas**. Reglas:

1. **Ventanas separadas por tipo de trabajo.** Planning y close (con los ingenieros) en una ventana; el run en otras, con **una sesión nueva** que no arrastre el contexto del planning.
2. **Hasta tres workers en paralelo** (`max_parallel_devs: 3`). Más paralelismo agota antes la ventana, así que las reglas 3 a 6 son las que evitan historias cortadas a medias. Si las métricas de §13 muestran historias interrumpidas por el límite de la ventana, se baja a 2.
3. **No empezar una historia por encima del ~80 % de la ventana** (`window_stop_ratio` del perfil). *v1.7 (V10):* ninguna herramienta expone el uso de la ventana, así que lo decide el ingeniero que lanzó el run. Una historia cortada a medias obliga a releer su contexto en la ventana siguiente.
4. **Historias del tamaño de la ventana.** El DoR (§7.1, punto 7) exige que una historia quepa en menos de un tercio de la ventana; si no, se divide en el planning.
5. **Orquestador con el contexto corto:** no lee diffs ni logs de CI (los leen el worker o `gate-review`), espera a la CI en segundo plano (`gh pr checks --watch` con notificación) y se apoya en `S<n>-status.md`, no en su memoria. Si su contexto crece demasiado, se relanza y reconstruye su estado desde el status.
6. **Worker con el contexto acotado:** *v1.7 (V4):* cada historia lleva un worker nuevo con el resumen del lote, así que el contexto no se acumula entre historias. `worker_context_reset_stories` queda sin efecto.
7. **`make test` en local antes de cada push**, para no gastar una vuelta por la CI en lo que se ve en local.
8. **Gate 2 solo con Gate 1 en verde**, y no se repite si `gh pr update-branch` no cambió el *Contact set* (§7.2).

---

## 11. Skills

### 11.1 Skills propias de la factory (`.claude/skills/`)

| Skill | Invocación | Qué hace |
|---|---|---|
| `sprint-planning` | Solo humano (`disable-model-invocation: true`) | §7.1 |
| `sprint-run` | Solo humano | §7.2; contiene la lógica del orquestador para el plan B |
| `sprint-close` | Solo humano | §7.3 |
| `backlog-to-change` | Agente | Historia de Linear → change de OpenSpec con las convenciones de §8.4 |
| `implement-story` | Orquestador | Pasos 1 a 8 de §7.2 para una historia |
| `gate-review` | Orquestador | Espera Gate 1, lanza Gate 2 según §9.2 y consolida el veredicto |
| `sync-contracts` | `worker<k>-dev` | Regenera `backend/openapi.json` (`exportar_openapi`, ADR-008) cuando la historia declara un cambio de contrato |
| `run-ai-eval` | Orquestador / close | Prepara la petición a la persona (partición, qué cambió, comandos `make grabar` y de evaluación) y, cuando la persona deja el informe agregado, lo compara con `eval/linea-base.json` y lo resume. **No** llama al modelo real ni lee el gold set |
| `traceability-audit` | `traceability-auditor` | §7.4 |

### 11.2 Skills externas que se reutilizan

| Skill | Dónde |
|---|---|
| OpenSpec: `/opsx:explore`, `propose`, `apply`, `verify`, `archive` (en OpenSpec 2.x: `/openspec-*`; la versión se fija en el perfil) | Planning, run y close |
| `grill-me` (`mattpocock-skills:grilling`) | Planning y close |
| `architecture`, `mattpocock-skills:domain-modeling` | Planning (diseño) |
| `mattpocock-skills:prototype` | Spikes |
| `superpowers:test-driven-development` | Planning (lista de pruebas), tester y worker |
| `superpowers:systematic-debugging` | worker |
| `superpowers:verification-before-completion` | worker y orquestador |
| `superpowers:writing-plans` | Plan de lotes |
| `superpowers:writing-skills` | Skills nuevas aprobadas en el close |
| `/code-review` (integrada) | Gate 2 |

### 11.3 Cómo nace una skill nueva

1. Durante el run se detecta un patrón repetido y se anota como «skill candidata» en `S<n>-lessons.md`, con evidencia.
2. En el close el humano la aprueba o la descarta.
3. Si se aprueba, se crea con `superpowers:writing-skills` dentro del PR de cierre, se usa en el sprint siguiente y se evalúa en su close.

---

## 12. Estrategia de QA para el MVP

**Principio:** probar lo que puede romperse y lo que es caro que se rompa. Separar dos preguntas que nunca se mezclan:

- *¿El código hace lo que dice la spec?* → pruebas deterministas, con el LLM falso.
- *¿El análisis de IA es bueno?* → gold set, con el modelo real, en local y ejecutado por una persona (HITL-4).

Qué bloquea y cuándo está en §9.1. Aquí se explica qué cubre cada nivel y por qué.

### 12.1 Qué se hace

| Nivel | Qué cubre | Herramienta |
|---|---|---|
| **Unitarias** (TDD del worker) | Lógica pura: normalización, chunking, reglas, parseo de salidas del LLM, nodos del grafo aislados | pytest (+ hypothesis solo donde haya invariantes claros) |
| **Aceptación** (tester) | Cada escenario de OpenSpec y cada FR, como caja negra contra la interfaz pública | pytest + marcadores `fr` y `scenario` (G1, G4) |
| **Integración** | Piezas reales acopladas: ingesta → índice → retrieval → grafo LangGraph, con el modelo sustituido y almacenamiento local real | pytest + `ClienteReproductor` / `ClienteSimulado` (ADR-008 §3.11) |
| **Contratos** | Esquemas de la API | `openapi.json` versionado (G4) |
| **E2E** | Flujo completo de la API con implementaciones deterministas | G3 de ADR-008. El e2e de la interfaz en navegador lo decide el frontend |
| **Evaluación de IA** | Calidad del gap analysis: recuperación, clasificación, citas, abstención | Harness del producto (ADR-008), ejecutado en local por una persona sobre el gold set |
| **Regresión** | Que lo que funcionaba siga funcionando | Suite completa en cada PR + comparación del gold set con la línea base en HITL-4 + **todo bug empieza con una prueba que lo reproduce** |
| **Estático y seguridad** | Estilo, tipos, fronteras, vulnerabilidades, secretos | G0 y G5 de ADR-008 |

### 12.2 Qué NO se hace en el MVP

| Excluido | Motivo |
|---|---|
| Pruebas de carga y rendimiento | No hay requisito de escala en el MVP |
| Pruebas de mutación | ADR-008 las descarta por lentas. Se reconsideran si la cobertura de ramas deja escapar defectos (§16) |
| Contract testing de API generado (schemathesis o similar) | `openapi.json` versionado (G4) cubre el riesgo real con menos coste |
| Regresión visual de UI | La UI no es la hipótesis del MVP |
| Modelo real en las pruebas o en la CI | Es lento, caro y no determinista, y exigiría la clave en la CI (ADR-008). El modelo real solo se usa en las corridas locales de evaluación (HITL-4). |
| Cobertura global como objetivo | Solo bloquea el 100 % de ramas en `dominio/` (ADR-008 §5.3) |

### 12.3 Reglas del gold set

- **Solo en local.** Contiene documentos reales con datos personales (PRD §7.1). Vive en una carpeta **fuera del repositorio**, cuya ruta indica cada persona en su `.env` (variable `golden_set.path_env` del perfil). Nunca entra en el repositorio, en la CI ni en servicios compartidos.
- **Los agentes no lo leen.** El hook `protect-gold` y las reglas `deny` lo impiden (§10.2). Los agentes solo ven las métricas agregadas que la persona deja en el PR o en el informe del cierre. Tampoco anotan, editan ni amplían el gold set.
- **Quién lo ejecuta:** una persona, en su máquina, con el harness del producto y la clave en su `.env`. Partición `dev` en las historias de IA; partición `test` solo en el cierre.
- **Qué llega al repositorio:** métricas agregadas (`## Evaluación local` del PR, `eval/linea-base.json` e informe del cierre), sin texto de documentos ni datos personales. El check `data-guard` impide subir documentos que no sean sintéticos `SINT-`.
- Umbrales, tolerancias, repeticiones `r` y cobertura mínima están en `eval/thresholds.yaml` (ruta protegida, HITL-3).
- Para no sobreajustar, los prompts se ajustan solo con `dev`. La partición `test` está congelada (PRD §7.1).
- **Regresión** = la media de las `r` repeticiones empeora más allá de la tolerancia aprobada. Nunca se declara por una única ejecución.
- **Reproducibilidad en tres niveles (PRD §7.1):** el **gold set público** (pliegos públicos, perfiles `SINT-` y anotaciones) se versiona en `eval/gold-publico/` y cualquiera lo evalúa desde un clon limpio; del **gold set completo** se versiona solo el manifiesto de cada corrida en `eval/corridas/` (commit, hash de `prompts/`, modelo, SHA-256 de cada archivo y resultados por par con identificadores opacos); el **gold set anonimizado** se publicaría si la anonimización de PII funciona.
- **Los agentes tampoco leen el gold set público**: `protect-gold` incluye `eval/gold-publico/**`, para que no se sobreajusten a sus anotaciones.

---

## 13. Métricas del proceso (se revisan en cada close)

| Métrica | Para qué sirve |
|---|---|
| Objetivo del milestone: alcanzado, parcial o no alcanzado | Es la única medida de progreso real |
| % de PRs en verde al primer intento | Calidad de las specs y del worker |
| Reintentos y escalados por causa y por área o tecnología | Dónde ajustar el proceso; si conviene especializar (§6.5) |
| Hallazgos bloqueantes de Gate 2 por revisor | Qué revisor aporta valor y cuál sobra; si activar revisores diferidos. Si el `test-reviewer` apenas bloquea en dos sprints, pasa a Sonnet · high |
| Discrepancias de trazabilidad por tipo | Qué parte del proceso deja de sincronizar Linear, GitHub y la documentación |
| Coste en tokens por historia fusionada y por agente (no por llamada) | Si la asignación de modelos y effort es la correcta: un modelo más barato que provoca más reintentos sale más caro |
| Historias fusionadas por ventana de 5 h, y porcentaje de la ventana por rol | Progreso real frente al consumo; compara cualquier cambio de reparto |
| Tokens del orquestador por historia fusionada | Si domina el gasto del run, el primer cambio a probar es pasarlo a Sonnet · medium |
| Hallazgos fuera de alcance registrados frente a implementados | Lo esperado es «implementados = 0» |

---

## 14. Perfil de proyecto

Todo lo que cambia entre productos vive en `.factory/profile.yaml`. Es la **fuente única** de parámetros y de rutas protegidas: lo leen los hooks y los checks de CI. Ejemplo para el MVP de pliegos:

```yaml
project: tender-gap-analysis
language: python@3.12
package_manager: uv
versions:
  claude_code: "<fijar en S0>"
  openspec: "<fijar en S0>"
orchestration_mode: A            # A | B, decidido en S0 (§6.1)
commands:                        # objetivos de make de ADR-008 §5.2
  test: make test                # G0 + G1 + G4, sin servicios ni red
  gate: make gate                # G0 a G5
  smoke: make humo               # G6
bounded_contexts:                # paquetes de ADR-008 §3.15; para Contact sets y lotes
  api: backend/src/secopilot/api/**
  contrato: backend/src/secopilot/contrato/**
  servicios: backend/src/secopilot/servicios/**
  dominio: backend/src/secopilot/dominio/**
  persistencia: backend/src/secopilot/persistencia/**
  ia: backend/src/secopilot/ia/**
  lectores: backend/src/secopilot/lectores/**
  trabajos: backend/src/secopilot/trabajos/**
  harness: backend/src/secopilot/harness/**
ai_sensitive_paths:              # exigen HITL-4 y se serializan; se confirman en S0-03
  - prompts/**
  - backend/src/secopilot/ia/**
  - backend/src/secopilot/lectores/**
ai_sensitive_packages:           # si cambian en uv.lock, también exigen HITL-4
  - anthropic
  - langchain*
  - langgraph*
golden_set:                      # solo en local, fuera del repositorio (§12.3)
  path_env: SECOPILOT_GOLD_DIR    # variable de .env con la ruta de la carpeta
  file_patterns: ["gold-*", "*.anotaciones.*"]   # para data-guard y protect-gold; se fijan en S0
  public_dir: eval/gold-publico  # gold set público versionado; tampoco lo leen los agentes
  runs_dir: eval/corridas        # manifiestos de cada corrida (solo métricas e identificadores)
protected_paths:                 # factory + proyecto (HITL-3)
  - .github/**
  - .claude/**
  - .factory/**
  - tools/**                     # scripts de las compuertas
  - eval/**                      # umbrales y línea base
  - backend/tests/grabaciones/** # las genera una persona (HITL-4)
  - backend/ruff.toml
  - backend/mypy.ini
  - backend/pytest.ini
  - backend/.coveragerc
  - backend/.importlinter
  - backend/tests/conftest.py
  - backend/tests/aceptacion/requisitos.yaml   # FR y prioridades del PRD
  - Makefile
  - openspec/specs/**
  - openspec/changes/*/proposal.md
  - openspec/changes/*/design.md
  - openspec/changes/*/specs/**
max_parallel_devs: 3             # §10.4
window_stop_ratio: 0.8           # no empezar historias por encima de este uso de la ventana
worker_context_reset_stories: 3  # relanzar el worker del lote tras N historias (V4)
code_review_low_max_lines: "<fijar en S0>"   # PRs más pequeños: /code-review en low
retries_per_story: 2
```

La configuración de calidad y de pruebas vive en archivos propios dentro de `backend/` (`ruff.toml`, `mypy.ini`, `pytest.ini`, `.coveragerc`, `.importlinter`) y no en `pyproject.toml` (§8.5). Así se protege sin impedir que un worker añada dependencias.

---

## 15. Sprint 0: construcción de la factory

**La factory se construye en el Sprint 0, no antes.** Como los hooks y la CI todavía no existen, el Sprint 0 sigue un orden de arranque propio.

### 15.1 Orden de arranque

1. **Manual, sin hooks.** El humano, con la sesión principal, crea lo de §15.2. Los cambios van a `master` mediante PR del humano.
2. **Activar** la CI, branch protection y los hooks.
3. **Validar** con una historia trivial (p. ej. un endpoint `health`) como sprint de arranque **`S0-boot`** (archivos `S0-boot-*.md`): planning → PR de planning con `hitl-approved` → run → Gate 1 y Gate 2 → merge → close abreviado (solo pasos 8 a 10: archive, trazabilidad y PR de cierre). Ejecutar además las validaciones de §15.3.
4. **Resto del Sprint 0** como sprint `S0` normal, con la factory ya operativa. Su planning y su close son los completos. *v1.7, desviación decidida por el autor:* en el Sprint 0 solo `S0-boot` pasa por la factory. El resto del Sprint 0 (spikes, mediciones y decisiones) sale de la sesión principal en PRs revisados por los ingenieros, porque no son historias con escenarios ni código de producto. El primer sprint completo por la factory es el Sprint 1.

### 15.2 Qué se construye

| Pieza | Contenido |
|---|---|
| Perfil | `.factory/profile.yaml` (§14) |
| Agentes | `sprint-orchestrator` (solo plan A), `dev`, `dev-escalated`, `tester`, `test-reviewer`, `design-principles-reviewer`, `traceability-auditor` |
| Skills | Las 9 de §11.1 |
| Hooks | Los 7 de §10.2 |
| Scripts de CI | `trace_check` (escenarios ↔ marcadores ↔ resultados JUnit), `protected_diff` (rutas protegidas, etiqueta y trailers `Role`), `pr_metadata` (incluye `ai-evidence`), `data_guard` |
| Workflows | `ci.yml` (Gate 1: un trabajo por nivel G0–G6 y los checks de la factory). Ningún workflow usa la clave de la API |
| GitHub | Branch protection (checks obligatorios, rama al día, sin push directo; sin revisiones obligatorias, porque los PRs de historia se fusionan solos; la aprobación humana es la etiqueta de §5.3), etiquetas `hitl-approved` y `needs-eval`. **Sin** secreto de la API |
| Linear | Estados y etiquetas de §8.4 (`blocked`, `agent-proposed`) |
| Gold set | Carpeta local fuera del repositorio en cada máquina del equipo, con particiones `dev`/`test`; `SECOPILOT_GOLD_DIR` en `.env.example` sin valor; reglas `deny` en `.claude/settings.local.json`; `eval/thresholds.yaml` y `eval/linea-base.json` iniciales (umbrales provisionales aprobados por la persona) |

### 15.3 Validaciones del Sprint 0

Son comportamientos de Claude Code que este ADR asume y que no se han comprobado en la práctica. Si alguno falla, se aplica la alternativa y se registra en una versión nueva del ADR.

| ID | Validación | Si falla |
|---|---|---|
| V1 | Un subagente en segundo plano puede lanzar subagentes, reanudarlos con `SendMessage` y resolver permisos con la allowlist | `orchestration_mode: B` (§6.1) |
| V2 | La entrada del hook `PreToolUse` identifica el tipo de agente | El tester se restringe solo en CI (`protected-diff`) |
| V3 | Se puede relanzar un worker con otro modelo o effort (parámetro o definición alternativa) | Definiciones alternativas: `dev-escalated.md` (opus · high) y `dev-retry.md` (sonnet · high) |
| V4 | Un worker reanudado con `SendMessage` conserva el contexto entre historias del lote | Lanzar un worker nuevo por historia, con un resumen del lote en el prompt |
| V5 | El campo `tools` de un agente acepta patrones de Bash (`Bash(uv run pytest:*)`) | Restringir por tipo de agente en `safe-bash` (si V2) y confiar en la CI |
| V6 | Un subagente puede trabajar en `.worktrees/lote-<k>` con comandos permitidos por la allowlist (`git -C`, `uv run --directory`, `cd`) | Usar wrappers en `tools/` (`tools/wt <lote> <comando>`) y permitir solo esos |
| V7 | `/code-review` se puede invocar desde un subagente (plan A) | `gate-review` lo lanza desde la sesión principal, o se usa el modo B |
| V8 | `protect-gold` y las reglas `deny` impiden que un agente lea la carpeta del gold set por cualquier vía (Read, Grep, Glob, Bash) | Ejecutar los agentes en una cuenta o contenedor sin acceso a esa carpeta |
| V9 | `protected-diff` puede leer quién puso una etiqueta (eventos `labeled` del PR) con el `GITHUB_TOKEN` del workflow | Exigir una revisión aprobada del otro ingeniero con `CODEOWNERS` sobre las rutas protegidas |
| V10 | El orquestador puede conocer el uso de la ventana de 5 h para aplicar `window_stop_ratio` | El ingeniero que lanzó el run decide cuándo dejar de empezar historias |

### 15.4 Resultado de las validaciones (S0-boot, v1.7)

Primera pasada el 2026-12-11 en una sesión de Claude Code en la nube. Segunda pasada el 2026-12-12 en el Mac del equipo, con Claude Code 2.1.345 (`versions.claude_code` del perfil). En V8 se usó una carpeta señuelo sintética, nunca el gold set. Evidencia: `backlog/sprints/S0-boot-validaciones.md`.

| ID | Resultado | Lo que se adopta |
|---|---|---|
| V1 | **Falla.** Un subagente no tiene `Agent` ni `SendMessage` | `orchestration_mode: B`: la sesión principal orquesta con `sprint-run` (§6.1). `sprint-orchestrator.md` queda sin uso |
| V2 | **Pasa** (Mac). Las llamadas de un subagente traen `agent_type` y `agent_id`; las de la sesión principal, no | `enforce-contact-set` restringe al tester y `safe-bash` filtra por tipo de agente |
| V3 | **Pasa.** `Agent` acepta `model` y `effort` en cada llamada | Se relanza con otro modelo o effort por parámetro. `dev-escalated.md` se mantiene por claridad; `dev-retry.md` no hace falta |
| V4 | **Falla.** Sin `SendMessage`, cada llamada a `Agent` empieza de cero | Un `dev` nuevo por historia, con el resumen del lote en el prompt (§6.2, §7.2 y §10.4) |
| V5 | **Falla** (nube y Mac). Los patrones `Bash(...:*)` del campo `tools` no restringen: el tester ejecutó `git log`, `ls /` y `curl` | `safe-bash` hace cumplir la lista de cada agente con `agent_type` (§10.2). Lo que va detrás de `git -C .worktrees/<lote>` y `uv run --directory .worktrees/<lote>` también debe estar en la lista |
| V6 | **Pasa, con matiz.** `git -C` y `uv run --directory` funcionan en el worktree; `uv run` crea un `.venv` por worktree | Sin wrappers en `tools/`. Con V5 resuelto, el matiz desaparece |
| V7 | **Pasa.** Un subagente tiene `Skill` y puede invocar `/code-review` | En el plan B lo lanza `gate-review` desde la sesión principal |
| V8 | **Falla en parte.** El hook y las reglas `deny` paran las rutas literales, pero no una ruta construida en Bash (`cat $(ls -d …)`, `find -exec`, un `glob` de Python): solo la pararon los permisos interactivos | El **sandbox de Bash** con `filesystem.denyRead` sobre la carpeta y `failIfUnavailable` bloqueó los tres casos con «Operation not permitted». Se añade `allowUnsandboxedCommands: false`, para que Claude no repita el comando fuera del sandbox; falta repetir la prueba en el Mac con ese ajuste. `make proteger-gold` lo escribe en `.claude/settings.local.json`. El hook queda como primera línea |
| V9 | **Pasa** en el PR #21: `protected-diff` distingue quién puso la etiqueta | Se mantiene. Con un solo ingeniero rige la excepción de §5.3.1 |
| V10 | **Falla.** Ninguna herramienta expone el uso de la ventana de 5 h | El ingeniero que lanzó el run decide cuándo dejar de empezar historias (§10.4, regla 3) |

**Alternativas descartadas en V8.** Una cuenta de usuario o un contenedor sin la carpeta montada: aíslan más, pero obligan a cada ingeniero a mantener un segundo entorno y no aportan nada frente al sandbox en este equipo. Bloquear `Bash` por completo para los agentes: los deja sin `make test`. Activar el sandbox en `.claude/settings.json`, que sí se versiona: la ruta del gold set cambia en cada máquina, y el sandbox afecta a `docker compose` y a `.env.example`. Se revisa en el close de S0-boot.

**Alternativas descartadas en V5.** Una lista estática dentro del hook, porque duplicaría el campo `tools`. Confiar solo en la CI, porque un agente podría ejecutar cualquier comando en la máquina del ingeniero antes de que la CI lo viera.

---

## 16. Consecuencias

**Positivas**

- La factory son, sobre todo, archivos Markdown (agentes y skills). El código propio se limita a 7 hooks y 4 scripts de CI en `tools/`. El harness de evaluación es del producto (ADR-008), no de la factory. Si hay que recortar, la prioridad es la CI: es la garantía. `wait-for-ci` es el hook más prescindible.
- El humano decide lo que importa (specs, alcance y umbrales) y no revisa cada PR.
- Trazabilidad mecánica: Linear → change → escenario → prueba → PR → CI.
- Reutilizable: cambiar de producto es cambiar el perfil.

**Negativas y riesgos**

| Riesgo | Mitigación |
|---|---|
| La orquestación depende del modelo y puede saltarse pasos | Las garantías están en CI; los hooks detienen pronto; el status y la auditoría de trazabilidad permiten detectarlo |
| Los agentes comparten identidad con el lanzador (§5.3) | La etiqueta solo vale si la pone el otro ingeniero; hooks que bloquean la etiqueta y los cambios en Linear; revisión de aprobaciones en cada close; identidad propia para agentes como evolución |
| Cuello de botella: cada aprobación necesita al otro ingeniero | Planning y close juntos; HITL-4 agrupado por lotes de IA; solo las historias que tocan rutas protegidas o de IA esperan |
| Merge autónomo de código que pasa las compuertas pero está mal diseñado | `design-principles-reviewer` cuando aplica, revisión del incremento en el close, historias pequeñas y reversibles |
| Pruebas triviales escritas por agentes | Tester separado del worker, `test-reviewer`, `Red-Evidence`, 100 % de ramas en `dominio/` |
| Conflictos entre lotes en paralelo | Reglas de §8.2, rama al día con `master` y repetición de Gate 1 tras `gh pr update-branch` |
| Coste de tokens y límite de la ventana de 5 h | Modelos y effort por rol, effort que solo sube al reintentar, Gate 2 reducido, revisores diferidos, reglas de operación de §10.4 y medición en §13 |
| Cambios en Claude Code u OpenSpec que rompen skills o hooks | Versiones fijadas en el perfil; actualizarlas es una historia dedicada |
| Comportamientos de Claude Code y GitHub no verificados | Validaciones V1 a V10 del Sprint 0, cada una con su alternativa |
| Las historias de IA esperan a una persona (grabaciones y evaluación local) | Lotes de IA separados de los demás (§8.2); la espera solo bloquea su lote. Es el precio de no tener la clave en la CI ni el gold set fuera de las máquinas del equipo |
| Fuga de datos personales del gold set | Carpeta fuera del repositorio, `protect-gold` + reglas `deny`, `data-guard` y `gitleaks` en la CI, solo métricas agregadas en el repositorio |

**Evolución prevista (fuera de la v1)**

- Identidad propia para los agentes (GitHub App o bot) y aprobación con revisiones reales de GitHub y `CODEOWNERS` con los dos ingenieros.
- Revisores diferidos (`contract-keeper`, `auditor`, `ai-eval-runner`) y especialización de workers, cuando lo justifiquen las métricas.
- Opción C (workflow determinista para el fan-out del run).
- Pruebas de mutación, si la cobertura de ramas deja escapar defectos (ADR-008 lo descarta por ahora).
- Ejecución en la nube o programada.

---

## Anexo A · Estructura de archivos

```text
.claude/
  settings.json              # allowlist de Bash, hooks, CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=3
  settings.local.json        # NO se versiona: reglas deny sobre la carpeta local del gold set
  agents/
    sprint-orchestrator.md   # solo plan A
    dev.md                   # genérico; una instancia por lote
    dev-escalated.md         # como dev, con opus/high; solo para el último reintento
    tester.md
    test-reviewer.md
    design-principles-reviewer.md
    traceability-auditor.md
  skills/
    sprint-planning/  sprint-run/  sprint-close/
    backlog-to-change/  implement-story/  gate-review/
    sync-contracts/  run-ai-eval/  traceability-audit/
  hooks/
    protect-paths.py  enforce-contact-set.py  safe-bash.py
    protect-gold.py  protect-linear.py  wait-for-ci.sh  inject-sprint-state.sh
.factory/
  profile.yaml
.github/workflows/
  ci.yml                     # sin clave de la API
tools/                       # scripts de CI (protegidos; la CI los ejecuta desde master)
  trace_check.py  protected_diff.py  pr_metadata.py  data_guard.py
eval/
  thresholds.yaml  linea-base.json   # solo métricas agregadas
  gold-publico/              # pliegos públicos + perfiles SINT- + anotaciones (PRD §7.1)
  corridas/                  # manifiestos de las corridas del gold set completo
# El gold set NO está en el repositorio: carpeta local indicada en SECOPILOT_GOLD_DIR
backlog/sprints/
  current                    # número del sprint en curso
  S<n>-plan.md  S<n>-status.md  S<n>-findings.md  S<n>-lessons.md
  S<n>-review.md  S<n>-traceability.md  S<n>-report.md
.worktrees/                  # en .gitignore; un worktree por lote
openspec/                    # specs/ vigentes y changes/ activos y archivados
docs/                        # PRD, ADRs, C4, README
Makefile  compose.yml  compose.test.yml   # ADR-008
prompts/                     # ADR-008
backend/                     # ADR-008 §3.15
  ruff.toml  mypy.ini  pytest.ini  .coveragerc  .importlinter
  openapi.json  src/secopilot/  tests/aceptacion/  tests/unitarias/  …
```

## Anexo B · Ejemplo de agente: `dev.md`

```markdown
---
name: dev
description: Implementa con TDD las historias de un lote hasta que pasan sus pruebas de aceptación. Úsalo desde implement-story.
model: sonnet
effort: medium                # el orquestador lo relanza en high en los reintentos (§10.3, V3)
permissionMode: acceptEdits
maxTurns: 80
tools: Read, Edit, Write, Grep, Glob, Bash(make estatico:*), Bash(make unitarias:*), Bash(make contrato:*), Bash(make test:*), Bash(uv run pytest:*), Bash(uv add:*), Bash(uv run python -m secopilot.api.exportar_openapi:*), Bash(git add:*), Bash(git commit:*)   # sintaxis a confirmar en V5
disallowedTools: Agent
skills:
  - superpowers:test-driven-development
  - superpowers:systematic-debugging
  - superpowers:verification-before-completion
---
Implementas las historias de UN lote, una a una y en el orden que te indica el orquestador,
dentro del worktree del lote. Trabaja solo ahí y solo en el Contact set del change.
Lee el change (proposal, specs, design, tasks). Las pruebas de backend/tests/aceptacion/ definen
"correcto": no las modifiques. Trabaja tarea a tarea de tasks.md con TDD.
Haz commits con los trailers Linear, OpenSpec-Change y "Role: dev".
Si algo exige salir del alcance, no lo implementes: anótalo como hallazgo.
Antes de terminar, ejecuta `make test`. Tu mensaje final DEBE terminar con:

## Resultado
estado: green | red | blocked
evidencia: <resumen de la salida de los comandos>
## Hallazgos
- <tipo> | <descripción> | <impacto> | <propuesta>   (o "ninguno")
## Lecciones
- <qué pasó> | <propuesta de mejora>               (o "ninguna")
```

## Anexo C · Ejemplo de skill: `sprint-run`

```markdown
---
name: sprint-run
description: Lanza la implementación del sprint indicado.
disable-model-invocation: true
argument-hint: "<n>"
---
1. Comprueba que el plan de lotes y los changes del sprint $ARGUMENTS están en master
   (PR de planning con hitl-approved). Si no, detente.
2. Comprueba que backlog/sprints/current dice $ARGUMENTS y que el status está en master (v1.8).
3. Según orchestration_mode del perfil:
   B) (en uso desde v1.7) Crea o reconstruye tú el status y ejecuta la orquestación de §7.2 del
      ADR-007 con la skill implement-story: un agente dev nuevo por historia, con el resumen del lote.
   A) Solo si un subagente puede lanzar subagentes (V1): lanza el agente sprint-orchestrator con el plan;
      él crea o reconstruye S$ARGUMENTS-status.md. Si ya no existe, lanza uno nuevo que reconstruya el
      status desde S$ARGUMENTS-plan.md, Linear y GitHub.
4. Publica el status en master con un PR de estado (§8.3): al arrancar, en cada cambio de estado o
   decisión y antes de terminar la sesión.
5. Cuando todos los lotes terminen (historias merged o blocked), resume el estado y propone /sprint-close.
```
