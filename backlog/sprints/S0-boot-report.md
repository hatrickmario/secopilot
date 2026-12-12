# S0-boot · Informe (borrador)

> **Borrador.** Lo completan el run y el close abreviado de `S0-boot` (historia EBI-122, PR de planning #31). Faltan
> esas dos filas de la tabla de controles y las horas reales.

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
| Sandbox de Bash con `denyRead` (V8, S0-14) | Sí, en el Mac. Rompía make, uv y pytest; arreglado en #29 (daf046c), pendiente de repetir | Tercera pasada, #29 |
| Orquestación en segundo plano (V1) y reanudar workers (V4) | **No.** Se pasa al plan B y a un worker por historia | ADR-007 §15.4 (#30) |
| Uso de la ventana de 5 h (V10) | **No.** Lo decide el ingeniero | ADR-007 §15.4 |
| Run de la historia de salud (tester en rojo, dev en verde, Gate 1 y Gate 2, merge) | Pendiente | — |
| Close abreviado (archivo de OpenSpec, trazabilidad, PR de cierre) | Pendiente | — |

## Horas-persona reales

| Fase | Horas | Nota |
|---|---|---|
| Planning de `S0-boot` | Pendiente de MJ | Lo preparó Claude; cuenta el tiempo de MJ al revisar #31 |
| Run | Pendiente | |
| Close abreviado | Pendiente | |

## Issues abiertos por controles que fallan

Ninguno. Los fallos de V1, V4, V5, V8 y V10 tienen su alternativa en ADR-007 v1.7 (S0-14, #29 y #30). La puerta de
salida (S0-12) decide si alguno bloquea el Sprint 1.
