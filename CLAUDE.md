# CLAUDE.md — SECOPilot

Asistente para preparar y revisar licitaciones de SECOP II: extrae los requisitos de los pliegos y los contrasta con
los documentos de cada empresa (`docs/PRD_SECOPilot.md`). Monolito modular en Python 3.12 (API FastAPI, worker y
harness) en `backend/` y frontend React con Vite (ADR-004) en `frontend/`. Se construye con una factory de agentes
(ADR-007). Este archivo dice cómo trabajar aquí; el detalle vive en los ADRs.

Quién lo lee: la sesión principal, que trabaja con un ingeniero en el checkout principal, y los agentes del run
(`.claude/agents/`), que trabajan solo en `.worktrees/<lote>`. Si la definición de un agente es más estricta que
este archivo, manda la del agente.

## Al empezar: estado del sprint

El estado del sprint vive en el repo para que los dos ingenieros, cada uno con su Claude Code, vean lo mismo
(ADR-007 §8.3). Al empezar a trabajar:

1. `git switch master && git pull`. El hook `inject-sprint-state` carga en la sesión `backlog/sprints/current` y
   `backlog/sprints/S<n>-status.md`: historias, PR abiertos, qué necesita a una persona, decisiones y pendientes.
2. Empieza por su `Próxima acción`. Si no coincide con Linear o GitHub, mandan ellos: corrige el status.
3. Si cambias el estado del sprint (abres o fusionas un PR, bloqueas una historia, decides algo que afecta al sprint),
   actualiza el status antes de terminar la sesión con un **PR de estado**: rama `factory/estado-s<n>-<desc>`, solo
   archivos de `backlog/sprints/`, `Role: main`, sin `hitl-approved` (no son rutas protegidas). Las decisiones que no
   quedan ahí, ni en un PR ni en Linear, el otro ingeniero no las ve.

## Comandos

Los objetivos de `make` se lanzan desde la raíz. Los comandos de `uv` apuntan a `backend/` con `--directory`.

| Comando | Para qué |
|---|---|
| `make setup` | Instalar dependencias con el lockfile (uv 0.13.12) y los hooks de pre-commit |
| `make test` | G0 + G1 + G4 + pruebas de `tools/`. Sin red ni servicios. Obligatorio antes de dar algo por terminado |
| `make estatico` | G0: ruff, formato, mypy estricto, import-linter y `uv lock --check` |
| `make unitarias` | G1: `tests/aceptacion` y `tests/unitarias` sin red; 100 % de ramas en `dominio/` |
| `make contrato` | G4: documentación, marcadores y trazabilidad FR ↔ prueba |
| `uv run --directory backend pytest <ruta> -k <nombre>` | Una prueba suelta |
| `uv add --directory backend <paquete>` | Añadir una dependencia (ver «Pregunta antes»). Nunca edites `uv.lock` a mano |
| `uv run --directory backend python -m secopilot.api.exportar_openapi` | Regenerar `backend/openapi.json` tras cambiar `secopilot.contrato` |

`make gate` (G0 a G5), `make integracion`, `make e2e`, `make up`, `make humo` y cualquier otro comando de Docker
los lanza el ingeniero o la CI, nunca un agente (el sandbox deja Docker fuera a propósito).

## Límites

**Siempre**
- Ejecuta `make test` y arregla lo que falle antes de dar el trabajo por terminado.
- En código, TDD: prueba en rojo, código mínimo, verde, refactor.
- Para el modelo, los embeddings y el OCR usa `ClienteSimulado` o las grabaciones existentes. Ninguna prueba ni la
  CI llaman al modelo real. Si falta una grabación, no la fabriques: la genera una persona en HITL-4.

**Pregunta antes** (en el run no se pregunta: si hace falta, el agente para y lo anota como hallazgo)
- Tocar una ruta protegida (HITL-3). La lista que manda es `protected_paths` de `.factory/profile.yaml`: `.claude/**`,
  `.github/**`, `.factory/**`, `tools/**`, `eval/**`, `Makefile`, `backend/ruff.toml`, `mypy.ini`, `pytest.ini`,
  `.coveragerc`, `.importlinter`, `backend/tests/conftest.py`, `backend/tests/grabaciones/**`,
  `backend/tests/aceptacion/requisitos.yaml`, `openspec/specs/**` y los `proposal.md`, `design.md` y `specs/` de
  cada change. El PR solo pasa `protected-diff` con la etiqueta `hitl-approved`.
- Tocar `prompts/**`, `backend/src/secopilot/ia/**` o `backend/src/secopilot/lectores/**`, o cambiar en `uv.lock`
  `anthropic`, `langchain*`, `langgraph*` o `pdfplumber` (HITL-4). El PR necesita la sección `## Evaluación local`
  con métricas agregadas y `hitl-approved`.
- Cambiar `backend/openapi.json` o tocar un bounded context, si el change de la historia no lo declara en
  `## Contracts changed` o en su Contact set.
- Añadir una dependencia que el change no prevé.

**Nunca**
- Leer `.env`, la carpeta de `SECOPILOT_GOLD_DIR` ni `eval/gold-publico/`, ni construir rutas para llegar a ellos.
  Los hooks y el sandbox lo bloquean; no busques cómo esquivarlos.
- Poner la etiqueta `hitl-approved` ni escribir «Aprobación en solitario». La pone un ingeniero distinto del autor, o
  el autor con la excepción en solitario (ADR-007 §5.3.1).
- Meter documentos reales en el repo. Los sintéticos empiezan por `SINT-` y solo van en `backend/tests/fabricas/`.
- `git push --force`, `git rebase`, `git reset --hard` ni `--no-verify`.
- Añadir `skip` o `xfail` a una prueba, o modificar las de `backend/tests/aceptacion/` si no eres el tester.
- Mover issues de Linear fuera de *Triage* (HITL-2 es de los ingenieros).

## Código

- Capas de ADR-008 §3.15: `api` | `trabajos` | `harness` → `servicios` → `contrato` | `persistencia` | `ia` |
  `lectores` → `dominio`. Una capa solo importa de las inferiores; `dominio` no importa E/S; `api` no importa
  `persistencia`, `ia`, `lectores` ni `trabajos`; `harness` solo importa `contrato`. Lo comprueba import-linter.
- Nombres de dominio, rutas, campos y columnas en español, sin tildes ni eñes (ADR-008 §3.6).
- Cada prueba de aceptación lleva `@pytest.mark.fr("FR-NN")` y `@pytest.mark.scenario("<change-id>:<slug>")`.
  Los únicos marcadores propios son `fr`, `scenario` y `usa_modelo` (`--strict-markers`).

## Flujo de una historia (ADR-007 §7)

0. Antes de empezar cualquier issue, en el run o fuera de él, consulta `backlog/sprints/S<n>-status.md` en
   `origin/master` (skill `implement-story`, paso 0). Si el issue está en curso, bloqueado, fusionado o no le toca
   por el orden del lote, no empieces y avisa. Las decisiones y pendientes que le afecten van al tester y al dev.
1. Entra al run si cumple la DoR (ADR-007 §7.1 y `docs/proceso/dor-dod.md`). Se estima en puntos Fibonacci; una
   historia de 13 se divide en el planning.
2. Tiene un change aprobado en `openspec/changes/<change-id>/` con Contact set, Contracts changed y lista de pruebas.
   Dentro de `openspec/`, el PR de la historia solo edita el `tasks.md` de su change.
3. Primero el tester escribe las pruebas de aceptación en rojo (commits `Role: tester`, el primero con
   `Red-Evidence:`). Después el dev implementa con TDD (commits `Role: dev`).
4. Gate 1 es la CI: G0 a G6, `openspec` y los checks `pr-metadata`, `protected-diff`, `ai-evidence`, `data-guard` y
   `trace`. Gate 2 son los revisores de solo lectura que lanza `gate-review`.
5. Está hecha según la DoD de su tipo en `docs/proceso/dor-dod.md`.

## Commits y PRs

- Rama según el tipo de PR: historia `<LINEAR-ID>/<change-id>`, `planning/S<n>`, `close/S<n>` o `factory/<desc>`
  (minúsculas y guiones). Otro nombre hace fallar `pr-metadata`.
- Trailers en cada commit: `Linear: <ID>` y `Role:`. En una historia, `Role: tester` o `Role: dev` y además
  `OpenSpec-Change: <change-id>`. En planning, close y factory, `Role: main`.
- `backend/tests/aceptacion/**` y, en la interfaz, `frontend/src/aceptacion/**` solo cambian en commits `Role: tester`,
  y esos commits solo tocan esas carpetas.
- Mensaje en español: `<tipo>(<alcance>): …`, con tipo `feat`, `fix`, `docs`, `test` o `chore` y alcance el área o el
  issue (`feat(api): …`, `docs(S0-11): …`).
- Actualiza en el mismo PR los documentos vivos que cambien (ADR, PRD, `dor-dod.md`, READMEs).

## Dónde mirar

- Producto y requisitos (FR-NN): `docs/PRD_SECOPilot.md` y `docs/workflows/tender-management.md`
- Decisiones: `docs/adr/` (ADR-007 factory, ADR-008 backend) y `docs/adr/decisiones-sprint-0.md`
- Estado del sprint: `backlog/sprints/current` y `S<n>-status.md` (más `-plan`, `-findings` y `-lessons`)
- Factory, hooks y puesta en marcha: `.claude/README.md`
