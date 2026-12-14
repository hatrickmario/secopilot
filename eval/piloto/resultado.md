# Piloto de anotación · resultado (S0-08)

> **Estimación, no medida (2026-12-14).** MJ aprobó partir de minutos por requisito estimados y ajustarlos con el cycle time real de los issues de anotación (S2-11, S3-09, S4-08 y S5-09). Cuando haya una anotación real, `python eval/piloto/acuerdo.py --salida eval/piloto/resultado.md` reemplaza este archivo con cifras medidas.

## Minutos estimados

| Paso | Minutos | De dónde sale |
|---|---|---|
| Extracción por requisito (texto literal, localizador, tipo, categoría, subsanable) | 4 | Reparto de las 40 a 50 h que el PRD estima para el gold set mínimo (§10, advertencia de viabilidad), sin medir |
| Estado por par requisito-perfil | 3 | Ídem |

Comprobación: 300 requisitos × 4 min + 500 pares × 3 min = 2.700 min = 45 h, en el centro del rango del PRD.

## Proyección de horas

La doble anotación a ciegas suma el 15 % de los pares (mínimo del PRD).

| Tamaño | Requisitos | Pares | Horas | Con doble anotación |
|---|---|---|---|---|
| Ampliado | 350 | 600 | 53,3 | 63,8 |
| Mínimo del PRD | 300 | 500 | 45,0 | 53,8 |
| Reducido | 200 | 300 | 28,3 | 33,6 |
| Piloto | 120 | 180 | 17,0 | 20,1 |

Lo usa S0-11 para dimensionar el gold set (`eval/gold/plan.md`).

## Acuerdo entre anotadores

**Sin medir.** La kappa de Cohen sobre los estados y el F1 de extracción necesitan dos personas que anoten el mismo tramo a ciegas; una estimación no los sustituye. Se miden en la primera doble anotación real: la doble extracción a ciegas de S3-09 (PRD §7.1 regla 4). Hasta entonces, la guía v0 se usa sin la validación de la kappa ≥ 0,7.

## Reglas del §5 que resultaron ambiguas

Ninguna registrada todavía: salen de anotar.

## Cómo se ajusta

En cada close con issues de anotación, el cycle time de esos issues dividido entre los requisitos y los pares anotados da los minutos reales. Si difieren más de un 25 % de la estimación, se actualiza esta tabla y se recalcula la proyección de S0-11.
