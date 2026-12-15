---
name: backlog-to-change
description: Convierte una historia de Linear en un change de OpenSpec con las convenciones de la factory (Contact set, Contracts changed, Public interface, lista de pruebas). Úsala en el paso 6 del planning.
argument-hint: "<LINEAR-ID>"
---
<!-- ADR-007 §7.1 (paso 6) y §8.4. -->
1. Lee el issue `$ARGUMENTS` de Linear y sus comentarios. Si no tiene criterios observables (dado, cuando,
   entonces) o le falta el FR, detente y pregunta.
2. Elige un `change-id` corto en kebab-case y en inglés o español sin tildes (`[a-z0-9-]`). La rama de la
   historia será `$ARGUMENTS/<change-id>`.
3. Crea el change con OpenSpec (`/openspec-propose`) y completa:
   - `proposal.md`: por qué, qué cambia y qué queda fuera; enlace al issue.
     Si la historia implementa un paso del flujo de administración o de empresa, enlaza también su sección de
     `docs/workflows/tender-management.md`; si el issue no la cita, añádela y dilo en el PR de planning.
   - `specs/<capacidad>/spec.md`: `## ADDED|MODIFIED Requirements`, con un `#### Scenario:` por criterio de
     aceptación, en formato WHEN/THEN. El título del escenario será su slug en las pruebas.
   - `design.md` con una sección `## Public interface`: firmas, endpoints o esquemas que usarán las pruebas de
     aceptación. Nada de detalles internos.
   - `tasks.md` con las tareas, la **lista de pruebas por escenario** y dos bloques obligatorios:
     ```
     ## Contact set
     backend/src/secopilot/<paquete>/<módulo>/**
     ## Contracts changed
     none
     ```
     El Contact set usa un glob por línea, con las rutas de ADR-008 §3.15 (los bounded contexts del perfil).
     Si cambia la API, `Contracts changed` nombra los endpoints o esquemas y el dev regenerará
     `backend/openapi.json`.
4. Indica en el issue si la historia toca `ai_sensitive_paths` o `ai_sensitive_packages` del perfil: entonces
   necesita HITL-4 y va en un lote de IA separado.
5. Valida: `npx --yes @fission-ai/openspec@2.3.0 validate <change-id> --strict`.
