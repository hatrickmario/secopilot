# S0-boot · Informe

> El run de `S0-boot` corrió (EBI-122, #37) y el close abreviado está en #40. Las horas son una estimación a posteriori (14-dic).

Criterio de S0-03 (EBI-40): qué controles detuvieron lo que dicen detener y cuáles no, y las horas-persona reales
del ciclo de sprint. Las validaciones V1 a V10 están en `S0-boot-validaciones.md` y su resultado, en ADR-007 §15.4.

## PR de ejemplo que la CI debe bloquear

| Ejemplo | PR | Resultado | Evidencia |
|---|---|---|---|
| Una prueba que falla | #32 (cerrado sin fusionar) | **Bloqueado.** `G1 unitarias` y `trace` en rojo | [job de G1](https://github.com/hatrickmario/secopilot/actions/runs/48935833755/job/150508804043): `FAILED tests/unitarias/test_ejemplo_rojo.py::test_ejemplo_que_falla` |
| Ruta protegida con `hitl-approved` puesta por el propio autor | #21 (V9) | **Bloqueado.** `protected-diff` en rojo («la puso el propio autor»). Después se añadió la excepción de aprobación en solitario (ADR-007 §5.3.1), que exige «Aprobación en solitario» con su motivo | [comentario en #21](https://github.com/hatrickmario/secopilot/pull/21#issuecomment-7629928023) |
| Un PDF sin el prefijo `SINT-` | #33 (cerrado sin fusionar) | **Bloqueado.** `data-guard` en rojo | [job de data-guard](https://github.com/hatrickmario/secopilot/actions/runs/48935835704/job/150508810535): «documento .pdf fuera de lo permitido» |

## Controles de la factory

| Control | ¿Detiene lo que dice? | Evidencia |
|---|---|---|
| `protected-diff` (rutas protegidas sin aprobación) | Sí | #21, y los PR de factory #29 a #31 en rojo hasta la aprobación de MJ |
| `data-guard` | Sí | #33 |
| G1 y `trace` | Sí | #32 |
| Campo `tools` de los agentes (V5) | **No.** No restringe Bash | `S0-boot-validaciones.md`, primera y segunda pasada |
| `safe-bash` por `agent_type` (V5, S0-14) | Sí, en el Mac | Tercera pasada, #29 |
| `protect-gold` y reglas `deny` (V8) | En parte: no ven rutas construidas en Bash | Primera y segunda pasada |
| Sandbox de Bash con `denyRead` (V8, S0-14) | Sí, en el Mac. Rompía make, uv y pytest; arreglado y repetido en #29 (51206db) | Tercera pasada, #29 |
| Orquestación en segundo plano (V1) y reanudar workers (V4) | **No.** Se pasa al plan B y a un worker por historia | ADR-007 §15.4 (#30) |
| Uso de la ventana de 5 h (V10) | **No.** Lo decide el ingeniero | ADR-007 §15.4 |
| Run de la historia de salud: tester en rojo y dev en verde | Sí. El tester dejó el rojo en 93c226d y el dev lo puso en verde en 3 commits; `make test` y `make estatico` pasan | #37 |
| Run de la historia de salud: Gate 1 | Sí. Toda la CI en verde | #37 |
| Run de la historia de salud: Gate 2 | Sí, pero **a posteriori**: aprobado tras el merge, con 8 hallazgos no bloqueantes | `S0-boot-findings.md` |
| Run de la historia de salud: merge | Sí, por MJ | #37 |
| G6 (`make humo`) | Sí. 5 de 5 en el Mac sobre master b8f2402 | Close abreviado |
| Permisos `Bash(… .worktrees/:*)` (V6) | **No.** Exigían un espacio tras la barra y no casaban con `.worktrees/lote-1` | Run de #37; corregido en #38 |
| `enforce-contact-set` frente a `tasks.md` | **De más.** Impedía al dev marcar sus tareas, como pide `dev.md` | Run de #37; corregido en #38 |
| `filterwarnings = error` de pytest | **De más.** Convertía en error un aviso de obsolescencia que provoca FastAPI; el dev repitió el filtro en cuatro pruebas | Run de #37; corregido en #38 |
| Agentes de la factory en una sesión de Remote Control | **No cargaban.** Se lanzaron con `claude -p --agent` | Run de #37; queda como paso documentado |
| Close abreviado (archivo de OpenSpec, trazabilidad, PR de cierre) | Sí | #40 |

## Horas-persona (estimación a posteriori)

No se midieron durante el arranque. MJ aprobó el 14 de diciembre registrar una estimación por fase, que se ajusta con el cycle time real de los issues de los sprints siguientes (la DoR/DoD v1 mide las horas en cada close).

| Fase | Horas | Nota |
|---|---|---|
| Planning de `S0-boot` | 2 | Lo preparó Claude; cuenta el tiempo de MJ al revisar y aprobar #31 (ventana en GitHub: 9 h 21 min de reloj) |
| Run | 8 | El run en sí duró unos 7 minutos de reloj (9:40 a 9:47, hora de Colombia, 12-dic). Las horas cuentan el trabajo de MJ alrededor del run: lanzarlo, Gate 1, las aprobaciones de rutas protegidas y los arreglos de la factory que destapó (#29, #30 y #38) |
| Close abreviado | 1 | Lo preparó Claude a mano (#40); cuenta el tiempo de MJ al revisarlo, Gate 2 a posteriori y `make humo` |
| **Total** | **11** | Estimación, no medida |

## Issues abiertos por controles que fallan

Ninguno. Los fallos de V1, V4, V5, V8 y V10 tienen su alternativa en ADR-007 v1.7 (S0-14, #29 y #30), y los tres
del run de `S0-boot` se corrigen en #38. Que los agentes no carguen en Remote Control no depende del repositorio:
mientras tanto, el run se lanza con `claude -p --agent <nombre>`. La puerta de salida (S0-12) decide si alguno
bloquea el Sprint 1.
