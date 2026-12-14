# Plan del gold set (S0-11)

Versión 1 · 2026-12-14 · EBI-97. Recoge PRD 1.6 §7.1 («Composición inicial», decisiones de MJ del 12-dic) y `eval/piloto/resultado.md` (minutos estimados, 14-dic). Si este plan y el PRD discrepan, manda el PRD.

## 1. Tres conjuntos

| Conjunto | Qué es | Dónde vive | Cuándo se ejecuta | Quién lo ve |
|---|---|---|---|---|
| Pruebas automáticas | pytest con documentos `SINT-` | `backend/tests/` | En cada commit y en la CI; guían el TDD | Todos, agentes incluidos |
| Gold set, partición `dev` | Procesos y perfiles de desarrollo, con sus anotaciones | `$SECOPILOT_GOLD_DIR/dev/` | En cada historia de IA (HITL-4), en los closes de los sprints 1 a 7 y en el ensayo general del Sprint 7. Se usa para ajustar prompts, umbrales y reglas | Lo lanza una persona en local; los agentes solo reciben métricas agregadas |
| Gold set, partición `test` | Procesos y perfiles de prueba | `$SECOPILOT_GOLD_DIR/test/` | **Una sola vez**, en S8-02 (4 de enero de 2027). Solo se repite si la ejecución falla por una causa técnica, y queda registrado en `eval/corridas/` | Igual que `dev` |

Los agentes de la factory no leen `$SECOPILOT_GOLD_DIR` ni el gold set público. Las comprobaciones sobre procesos reales las ejecuta una persona.

## 2. Carpeta local

```
$SECOPILOT_GOLD_DIR/
  CO1.NTC.<código>/        documentos de cada proceso, tal como se descargaron (1-Pliegos/, …)
  empresas/<perfil>/       documentos de cada perfil base y sus variantes (real y SINT-)
  personas/                documentos de personas: solo sintéticos
  dev/anotaciones/         extracción (<código>.json) y pares (<código>__<perfil>.json) de desarrollo
  test/anotaciones/        lo mismo para prueba
  piloto/                  anotaciones del piloto (S0-08)
  manifiesto.sha256        SHA-256 de cada archivo; lo genera un ingeniero y no entra al repositorio
```

- **Misma copia en los dos equipos.** Un ingeniero genera `manifiesto.sha256` con `find . -type f ! -name manifiesto.sha256 -print0 | sort -z | xargs -0 shasum -a 256` desde la raíz, y el otro lo compara con el suyo. Se regenera tras cada cambio de anotaciones.
- **Nada real en el repositorio:** `git ls-files` no devuelve ningún documento real (lo vigila `data-guard`).

## 3. Gold set público (`eval/gold-publico/`)

Subconjunto del completo, sin anotar nada aparte: los pliegos públicos de los seis procesos (se citan por su identificador y se descargan de SECOP II; el repositorio guarda solo sus huellas), los perfiles `SINT-` y sus anotaciones, con las mismas particiones y la misma fecha de congelación. No incluye el perfil real ni sus pares. Su primera entrada es la extracción del piloto (S0-08) cuando haya una anotación real; mientras el piloto siga estimado (ver §6), la primera entrada es la extracción de 10633812 en S2-11.

## 4. Procesos y perfiles

| Partición | Procesos | Perfiles base |
|---|---|---|
| `dev` | CO1.NTC.10633812 (demo) y 10203660 | SINT-B, con RUP sintético en PDF y su versión escaneada (`backend/tests/fabricas/rup.py`) |
| `test` | CO1.NTC.7850126, 8064830, 9085292 y 8647934 (escaneado al 98 %) | El perfil real (con RUP en PDF, solo en local) y SINT-A (sin RUP) |

- **Regla 5:** perfiles base distintos en cada partición. El único perfil real va a `test`; `dev` desarrolla la lectura del RUP con el RUP sintético de SINT-B.
- **Reemplazos** si un proceso no sirve al anotar: en `test`, 9004246; en `dev`, 9137344 o 9148478 (este trae adenda y avisos, y se declara). Descargar procesos nuevos es el último recurso y lo hace una persona.
- **Crecimiento** después del Sprint 5 con SODA3, antes de la congelación (PRD §7.1).

### Variantes por perfil base (lista cerrada, regla 2)

| Perfil | Partición | Variantes |
|---|---|---|
| SINT-B | `dev` | Cumple todo; indicador bajo el umbral; RUP vencido o sin firmeza; RUP que no coincide con los estados financieros |
| SINT-A | `test` | Cumple todo; certificado vencido; evidencia de otro titular; contratos sin los códigos UNSPSC exigidos; estados financieros de un año distinto |
| Real | `test` | Tal cual; falta un certificado; experiencia parcial (se quitan contratos); sin el RUP (vía sin RUP) |

Al perfil real solo se le quitan documentos: no se fabrican documentos reales. Los valores concretos de cada variante los fija S4-07, cuando ya se conocen los umbrales de los procesos. S6-07 comprueba que cada estado llega a 30 casos entre `dev` y `test`; si alguno no llega, S4-07 añade una variante de la lista de la regla 2.

## 5. Regla de composición

`python eval/gold/composicion.py` la comprueba sobre la lista del §4:

1. Todos los procesos son de licitación o selección abreviada.
2. Al menos 1 mayoritariamente escaneado (decisión del autor del 11-dic).
3. Al menos 2 con proyecto y definitivo.
4. Ninguno de telecomunicaciones (regla 8). **Pendiente:** solo 10633812 está comprobado (software, `docs/spikes/secop-ficha.md`). El script avisa por los otros cinco hasta que un ingeniero revise su objeto en SECOP II.
5. Particiones sin procesos ni perfiles base compartidos; un solo perfil real; perfiles con y sin RUP.
6. Adendas: ninguno de los seis las trae. Si entra un reemplazo con adendas, se declara.

## 6. Tamaño y fecha de congelación

Horas de anotación que quedan en el backlog (sin S0-08): S2-11 6 h, S3-09 7 h, S4-08 3 h, S5-09 3 h, S5-10 4 h y S6-07 5 h, en total **28 h**, más 5 h de doble anotación en S7-06.

Proyección con los minutos **estimados** de `eval/piloto/resultado.md` (4 min por requisito y 3 por par):

| Tamaño | Requisitos | Pares | Horas | Con doble anotación | ¿Cabe en 28 + 5 h? |
|---|---|---|---|---|---|
| Ampliado | 350 | 600 | 53,3 | 63,8 | No |
| **Mínimo del PRD (elegido)** | 300 | 500 | 45,0 | 53,8 | No: faltan unas 20 h |
| Reducido | 200 | 300 | 28,3 | 33,6 | Sí, justo |
| Piloto | 120 | 180 | 17,0 | 20,1 | Sí |

**Decisión del autor (14-dic): Mínimo del PRD**, unos 300 requisitos y 500 pares. Es más de lo que cabe con los minutos estimados: faltan unas 17 h de anotación, más 3 h de doble anotación. El riesgo es explícito y se gestiona así:

- **Preanotación.** La salida del producto debería bajar los minutos por requisito, pero no está medido.
- **Punto de control en el close del Sprint 2**, con el cycle time real de S2-11. Si la proyección sigue sin caber, el close decide de dónde salen las horas o propone bajar a Reducido; nada se recorta en silencio.
- **Orden de recorte si faltan horas:** primero las especificaciones técnicas muestreadas (regla 7), después los pares de las variantes con más casos por estado. Nunca los habilitantes de los procesos de prueba.

- **Anotación por tramos.** Ningún proceso se anota completo: de cada uno se anotan todos los habilitantes, documentos obligatorios y ponderables, y las especificaciones técnicas por muestreo (hasta 30 por proceso, regla 7). Las especificaciones se recortan primero si faltan horas (ver arriba).
- **Congelación de `test`:** 3 de enero de 2027, al cerrar S7-07.

## 7. Preanotación y doble anotación

- **Preanotación:** la salida del propio producto, que una persona lanza por la API con el modelo real, en local. Nunca los agentes de la factory. Queda registrado qué se preanotó, y el informe final lo declara.
- **Doble extracción a ciegas, sin preanotación,** de al menos un proceso de prueba en S3-09 (regla 4). Ahí se mide por primera vez el acuerdo entre anotadores (F1 de extracción); el piloto quedó estimado y no lo midió.
- **Doble anotación del 15 % de los pares** en S7-06: un script con semilla fija los elige, estratificados por estado, al empezar el issue. Kappa sobre los estados; por debajo de 0,7 se revisa la guía y se reanota.

## 8. Formato de un par requisito–perfil

```json
{"requisito": "R017", "perfil": "SINT-A/certificado-vencido", "estado": "Insuficiente", "documento": "SINT-A-camara-comercio-2025.pdf"}
```

Estado esperado y documento del perfil que lo sustenta, sin localizador. La fundamentación de las citas (H3) se juzga a mano sobre una muestra en el análisis de errores (S8-03).

## 9. Cómo evalúa el harness una postulación

1. Una cuenta de administración publica el proceso y cada perfil es una cuenta de empresa con su postulación (S5-08).
2. A cada requisito se le asocian **todos** los documentos del perfil, y la recuperación elige los fragmentos (FR-32).
3. El harness confirma en bloque los datos que el sistema extrajo del perfil y valora con ellos (FR-04). La exactitud de esos datos se informa aparte.
4. Las métricas se calculan por requisito y por par (PRD §7.2) y solo salen agregadas.

## 10. Informes de evaluación de las entidades

No se usan hasta que un sprint planning lo habilite. Entonces son referencia al anotar, no verdad: traen errores de plantilla y veredictos contradictorios. Hay informes para 10633812, 7850126, 8064830 y 9085292.

## 11. Lo que el informe final declara

- La pérdida esperada de 9085292: un `.xls` dentro de un ZIP que FR-02 rechaza.
- Que el MVP no se mide con adendas.
- El tamaño alcanzado frente al mínimo del PRD que fijó el autor.
- Que los minutos del piloto fueron estimados.
- Las limitaciones del PRD §7.1: perfiles sintéticos más limpios que los reales, pocos procesos de desarrollo y solo dos anotadores.
