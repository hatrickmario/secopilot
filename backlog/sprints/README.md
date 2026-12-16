Plan, estado, hallazgos, lecciones e informes de cada sprint, y `current` (ADR-007 §8.3 y Anexo A).

## Estado del sprint en curso

`current` dice el número del sprint en curso y `S<n>-status.md` en qué punto está: historias y su estado, PR
abiertos, qué necesita a una persona, decisiones de los ingenieros y pendientes para el close. Es lo primero que lee
cualquiera de los dos ingenieros al empezar (el hook `inject-sprint-state` lo carga en la sesión de Claude Code
después de `git pull` en `master`).

| Archivo | Lo escribe | Llega a `master` |
|---|---|---|
| `current`, `S<n>-plan.md`, status inicial | Planning | En el PR de planning |
| `S<n>-status.md`, `-findings.md`, `-lessons.md` | Orquestador durante el run; cualquier ingeniero que decida algo del sprint | En **PR de estado** durante el run |
| `S<n>-review.md`, `-traceability.md`, `-report.md` y status final | Close | En el PR de cierre |

**PR de estado:** rama `factory/estado-s<n>-<desc>` desde el `master` más reciente, solo archivos de esta carpeta,
commits `docs(S<n>): …` con `Linear: <issue «Ciclo del sprint»>` y `Role: main`. No toca rutas protegidas: lo
fusiona quien lo abre con la CI en verde. Se abre al arrancar el run, cuando una historia cambia de estado, cuando
se toma una decisión y, como mínimo, antes de terminar cada sesión de trabajo. Los PR de historia no tocan estos
archivos.

Linear y GitHub son la fuente de verdad: si el status no coincide con ellos, se corrige el status.
