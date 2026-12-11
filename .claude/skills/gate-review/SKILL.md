---
name: gate-review
description: Espera Gate 1 de un PR de historia y, si está en verde, ejecuta Gate 2 (revisores de solo lectura) y consolida el veredicto. La usa el orquestador.
argument-hint: "<número de PR>"
---
<!-- ADR-007 §9.1, §9.2 y §6.4. -->
PR `#$ARGUMENTS`.

1. **Gate 1.** `gh pr checks $ARGUMENTS --watch` en segundo plano. Si algún check falla, devuelve `rojo` con el
   nombre del check y las últimas líneas de su log: no lances Gate 2.
2. **Gate 2**, solo con Gate 1 en verde:
   - `test-reviewer` con el diff de pruebas, los escenarios del change y el resultado de G1. Siempre.
   - `/code-review` con el número del PR: effort `low` si el PR cambia menos de `code_review_low_max_lines`
     líneas (perfil), `medium` en otro caso.
   - `design-principles-reviewer` solo si `## Contracts changed` no es `none` o el Contact set abarca más de un
     bounded context del perfil.
3. **Veredicto.** `verde` si ningún revisor deja hallazgos **bloqueantes**. Las mejoras y notas van a
   `S<n>-findings.md` y no bloquean. Devuelve:

```
## Gate 1
estado: verde | rojo | <check que falla>
## Gate 2
test-reviewer: aprobado | bloqueado
code-review: <n bloqueantes>
design-principles-reviewer: aprobado | bloqueado | no aplica
## Veredicto
merge: sí | no
vuelve a: — | tester | dev
motivos: <bloqueantes, uno por línea>
```
