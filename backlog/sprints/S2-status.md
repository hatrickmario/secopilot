# S2 · Estado del sprint

Objetivo: cualquier proceso del dataset entra completo en el borrador: ZIP, todos los formatos, páginas escaneadas,
proyecto y definitivo, adendas cargadas al crear y la ficha completa de SECOP II (`S2-plan.md`).
Fechas: 19 a 26 de diciembre; close (S2-12, EBI-104) previsto el 26-dic y sin fecha nueva.
Estado: run en marcha desde el 23-dic (planning fusionado en #122, HITL-1 de MJ).
Actualizado: 2026-12-31, por MJ con la sesión del run (Claude Code). Fuente de verdad: Linear y GitHub; si
este archivo no coincide con ellos, mandan ellos y se corrige aquí.
Próxima acción: **pausa por año nuevo; se retoma el 1 de enero.** Todo está subido y no queda nada corriendo. Para retomar:
1. Un ingeniero revisa a mano la lectura del pliego de #170 (EBI-159): páginas 4, 12, 14 a 17, 19, 25, 29, 32, 35, 44 y 49. El
   HTML está en el Mac de MJ, en `evaluacion-2026-12-30-ebi-159-lectura-corregida/`. Si está bien, pone `hitl-approved` y lo
   fusiona con commit de merge (`36f93f1`).
2. La sesión del run pasa #172 (EBI-160, `0a89fd4`) a `master` y repite la CI.
3. Un ingeniero revisa #172, empezando por las páginas 19, 26, 37 y 43 (`evaluacion-2026-12-30-ebi-160-lectura-f2eca0a/`), pone
   `hitl-approved` y lo fusiona igual.
4. Acaba el run: quedan S2-11 (Fabián) y `/sprint-close 2`.

No queda ninguna autorización abierta para lanzar evaluaciones con el modelo.

## Historias

Run: lo lanzó MJ el 23-dic en un hilo de la nube (P8 de `S2-plan.md`); revisa y aprueba los PR con `hitl-approved`
Fabián. `make grabar` lo lanza la sesión del run en el Mac de MJ (Remote Control), con su autorización en cada caso y
solo para EBI-145, EBI-135 y S2-05 (P7, `S2-plan.md` §4.11).

| Lote | Orden | Historia | Change | Pts | Estado | PR | Bloqueo o paso humano |
|---|---|---|---|---|---|---|---|
| 1 | 1 | EBI-147 · Unificar la subida | `unificar-subida` | 3 | merged | [#128](https://github.com/hatrickmario/secopilot/pull/128) | — |
| 1 | 2 | EBI-141 · Publicación atómica | `publicacion-atomica` | 5 | merged | [#130](https://github.com/hatrickmario/secopilot/pull/130) | — |
| 1 | 3 | EBI-145 · Valoración con la extracción real | `valoracion-extraccion-real` | 2 | merged | [#133](https://github.com/hatrickmario/secopilot/pull/133) | HITL-3 de Fabián (23-dic) |
| 1 | 4 | EBI-142 · Quitar una evidencia ilegible | `quitar-evidencia` | 3 | merged | [#134](https://github.com/hatrickmario/secopilot/pull/134) | — |
| 1 | 5 | EBI-146 · Prueba «página rechazada» | `extraer-requisitos` | 1 | merged | [#136](https://github.com/hatrickmario/secopilot/pull/136) | — |
| 1 | 6 | EBI-149 · Pruebas pendientes de S1 | `pruebas-pendientes-s1` | 3 | merged | [#138](https://github.com/hatrickmario/secopilot/pull/138) | — |
| 1 | 7 | EBI-150 · Limpieza de salud | `limpieza-salud` | 1 | merged | [#139](https://github.com/hatrickmario/secopilot/pull/139) | — |
| 1 | 8 | S2-07 · EBI-81 · Corregir la ficha | `corregir-ficha` | 3 | merged | [#137](https://github.com/hatrickmario/secopilot/pull/137) | — |
| 1 | 9 | S2-02 · EBI-46 · Descomprimir ZIP | `descomprimir-zip` | 8 | merged | [#140](https://github.com/hatrickmario/secopilot/pull/140) | Fila `S2-02-zip` correcta (Fabián, 24-dic) |
| 1 | 10 | EBI-140 · Marcas de agua | `marcas-de-agua` | 5 | merged | [#141](https://github.com/hatrickmario/secopilot/pull/141) | HITL-4 de Fabián (23-dic), sin regresión |
| 1 | 11 | S2-04c · EBI-155 · Calidad de lectura | `calidad-lectura` | 5 | merged | [#142](https://github.com/hatrickmario/secopilot/pull/142) | HITL-4 de Fabián (23-dic), sin regresión; falta medir `FIJACION DE INDICADORES.pdf` desde S2-04 |
| 1 | 12 | S2-03 · EBI-47 · DOCX, XLSX y HTML | `leer-docx-xlsx-html` | 8 | merged | [#145](https://github.com/hatrickmario/secopilot/pull/145) | HITL-4 de Fabián (24-dic), sin regresión; formatos 3 de 3 |
| 1 | 13 | S2-04 · EBI-48 · OCR en segundo plano | `ocr-segundo-plano` | 8 | merged | [#148](https://github.com/hatrickmario/secopilot/pull/148) | HITL-4 de Fabián (28-dic), 9 de 9 y sin regresión; medido en CPU, no en el Mac de referencia |
| 1 | 14 | EBI-135 · Normalizar tablas | `normalizar-tablas` | 8 | merged | [#151](https://github.com/hatrickmario/secopilot/pull/151) | HITL-4 de Fabián (29-dic): 95,0 % de citas verificadas; celda 14 de 16. La especificación cambió en [#154](https://github.com/hatrickmario/secopilot/pull/154) |
| 1 | 15 | S2-05 · EBI-78 · Clasificar documentos | `clasificar-documentos` | 8 | merged | [#156](https://github.com/hatrickmario/secopilot/pull/156) | HITL-3 y HITL-4: 3 de 3. Aprobación en solitario de MJ (30-dic), por confirmar en el close |
| 1 | 16 | S2-06 · EBI-79 · Precedencia y avisos | `precedencia-documentos` | 5 | merged | [#161](https://github.com/hatrickmario/secopilot/pull/161) | Se fusionó con squash; [#169](https://github.com/hatrickmario/secopilot/pull/169) llevó sus commits a `master`, sin cambiar contenido |
| 1 | 17 | S2-08 · EBI-84 · Agregar, retirar, reemplazar y reintentar | `operar-documentos` | 8 | merged | [#163](https://github.com/hatrickmario/secopilot/pull/163) | — |
| 1 | 18 | S2-08b · EBI-156 · Reextraer | `reextraer-documento` | 5 | merged | [#164](https://github.com/hatrickmario/secopilot/pull/164) | — |
| 2 | 1 | EBI-153 · Formulario de «Descartar» | `formulario-descartar` | 2 | merged | [#129](https://github.com/hatrickmario/secopilot/pull/129) | `make e2e-navegador`: 4 de 4 en el Mac de MJ (30-dic) |
| 2 | 2 | EBI-154 · Tabla con más de 200 requisitos | `tabla-requisitos-completa` | 3 | merged | [#131](https://github.com/hatrickmario/secopilot/pull/131) | `make e2e-navegador`: 4 de 4 en el Mac de MJ (30-dic) |
| 2 | 3 | S2-09 · EBI-101 · Detalle de la licitación | `detalle-licitacion` | 8 | merged | [#166](https://github.com/hatrickmario/secopilot/pull/166) | `make e2e-navegador`: 4 de 4 en el Mac de MJ (30-dic) |
| 3 | 1 | S2-10 · EBI-102 · Harness: precedencia y OCR | `harness-precedencia` | 5 | merged | [#165](https://github.com/hatrickmario/secopilot/pull/165) | `make eval CONJUNTO=dev` espera a S2-11 |
| 4 | 1 | EBI-159 · Texto con fondo y texto superpuesto | `fondos-y-texto-superpuesto` | 5 | awaiting-human | [#170](https://github.com/hatrickmario/secopilot/pull/170) | Gate 1 y Gate 2 en verde. Evaluación local hecha (30-dic): 98,4 % de citas verificadas y sin pérdida de texto. Falta la revisión a mano y `hitl-approved` |
| 4 | 2 | EBI-160 · Encabezados y filas entre páginas | `encabezados-entre-paginas` | 5 | awaiting-human | [#172](https://github.com/hatrickmario/secopilot/pull/172) | Gate 1 y Gate 2 en verde. Evaluación local hecha (30-dic): 99,7 % de citas verificadas. La p. 38 dio 0 requisitos una vez y 11 al repetir: es el modelo. Falta la revisión a mano y `hitl-approved` |

Fuera del run:

| Issue | Qué es | Estado | Quién |
|---|---|---|---|
| S2-11 · EBI-103 | Guía de anotación v1 y CO1.NTC.10633812 anotado (6 h) | todo | Fabián, en paralelo con el run |
| S2-12 · EBI-104 | Close del sprint, el 26-dic | todo | Los dos ingenieros |
| EBI-148 | Hallazgos de extracción y validación (HITL-4) | Pasa al Sprint 3 (P1), con EBI-136 | — |
| EBI-157 | G5 ignora GHSA-rr9w-vmjp-9cg9 de `pillow` 13.0.0, sin versión corregida (bloqueaba todo PR) | fusionada (#125, 23-dic) | — |
| EBI-158 | Subir `pillow` a la versión que corrige el GHSA y quitar la excepción de G5 | espera a que salga la versión corregida | Fabián, en un PR `factory/` |

## Decisiones de los ingenieros

Las del planning están en `S2-plan.md` §3 (P0 a P18, Fabián, 19-dic).

- 23-dic, MJ: autoriza `make grabar` para EBI-145, una vez y solo lo que falta. Lanzada en su Mac; la grabación de
  experiencia no se repite.
- 28-dic, Fabián (#148): el límite de hilos con OCR (hallazgo 29) se acepta por ahora y va en una historia nueva que limite
  cuántas lecturas con OCR se reclaman a la vez; la caché del OCR (30) se resuelve en S2-08; las cajas desplazadas (34) se
  corrigen antes de que la interfaz resalte zonas.
- 29-dic, MJ (#154, aprobada por Fabián): la cita que copia los pares `encabezado: valor` se acepta y el requisito guarda el
  texto literal de la fila entera. Sin esto, `S1-06-extraccion` bajaba al 87,5 % de citas verificadas.
- 29-dic, MJ: EBI-159 y EBI-160 (hallazgos 36 y 43 a 47) entran en el Sprint 2 (P26 de `S2-plan.md`).
- 30-dic, MJ: si al reextraer el modelo rechaza una página, los requisitos que ya tenía y cuyo texto sigue ahí se conservan y
  cuentan (hallazgo 57, #164).
- 30-dic, MJ: autoriza la fila `S2-05-clasificacion` en su Mac, con el modelo real.
- 30-dic, MJ: EBI-161 (copias escaneadas) y EBI-162 (cartas de cotización) quedan para el Sprint 3. Salen de Triage en su planning.
- 29-dic, MJ: adelantar las historias que dependen de #156 sin esperar a su fusión. Van en ramas apiladas y no se fusionan antes
  que su base.
- 29-dic, MJ: autoriza `make grabar` para EBI-78, una vez. Lanzada en su Mac: 10 grabaciones.
- 29-dic, Fabián (#151): se aceptan los hallazgos 35 y 36, sin efecto visible en el pliego real; las celdas 18 y 26 (`OBJETO`
  largo) no bloquean.
- 30-dic, MJ: aprueba en solitario y fusiona #156 y #162.
- 30-dic, MJ: autoriza `S1-06-extraccion` en su Mac para EBI-159, una vez.
- 30-dic, MJ: autoriza repetir `S1-06-extraccion` para EBI-159 con el lector corregido, y avanzar todo lo posible para cerrar el
  sprint hoy. Con esa autorización se lanzó también la corrida de EBI-160.
- 31-dic, MJ: autoriza repetir una vez `S1-06-extraccion` para EBI-160 (hecha) y pausa el sprint hasta el 1 de enero.

## Pendiente de decidir

- Replanificar los Sprints 3 a 8 con las horas reales de S1 y S2: en el close de S2 (P0).
- R6 (gold set de 4 procesos): se puede decidir en el close de S2 (P5).
- Encabezado al final de página (EBI-160): una fila de datos sola al pie, toda de texto, puede tomarse por encabezado de la página
  siguiente. En el pliego de la demo acierta las tres veces. Aceptar la regla o exigir negrita o fondo.
- **Calendario:** el close era el 26-dic. El 30-dic solo quedan EBI-159, EBI-160 y S2-11 (Fabián). Falta poner fecha al close.

- Lista de palabras legibles de EBI-155 (hallazgo 17): el pliego real da 0,934 de mínima, así que no urge. Decidir en el
  close si se amplía.
- Texto en diagonal legítimo (hallazgo 16): aceptar la regla del ángulo o afinarla.

- Qué historia lleva el localizador a `Cita` (hallazgo 22): S2-09 o una nueva, porque cambia el contrato.


## Pendiente para el close

- Confirmar entre los dos ingenieros las aprobaciones en solitario de #156 y #162. ADR-007 §5.3.1 no prevé esa excepción para el
  run: decidir si se acepta para casos así.
- Llevar al design de `fondos-y-texto-superpuesto` sus Desviaciones y límites: en especial el sombreado de lado a lado, el ancho
  de 5 pt para los rellenos de color y las tintas planas.
- Lo mismo con `encabezados-entre-paginas`: «más ancho en común» quedó más estrecha que en el design.
- Llevar a los design de `precedencia-documentos`, `operar-documentos`, `reextraer-documento` y `harness-precedencia` sus
  Desviaciones; en especial, que `encolar_pendientes` no reabre una extracción `fallido` (EBI-79).
- Corregir `S2-plan.md` §4.2: `publicar` lee `version_cambios` antes de comprobar las condiciones, no después (EBI-141).
- Actualizar ADR-009 §3.2 con el cierre descartado y el evento `secopilot.escritura_descartada` (EBI-141).
- Antes de aplicar la migración `0015` en una base con datos, comprobar que no hay vínculos huérfanos: se para y dice
  cómo localizarlos.
- Aplicar las `## Desviaciones` de cada `tasks.md` a su `design.md` y specs (L3).
- Recalibrar `calidad_lectura_umbral` con la fila `S2-04c-calidad` (P3): el 23-dic, 68 páginas, mínima 0,934 y mediana
  0,991, ninguna bajo 0,80.
- Archivar `extraer-requisitos` (EBI-146 ya está fusionada).
- Corregir `S2-plan.md` §4.2 y §4.11 y el design de `corregir-ficha`: el patrón es escribir con el borrador bloqueado y
  subir `version_cambios` en la misma transacción, sin `deshacer` (EBI-81). Vale para S2-05 y S2-08.
- Matizar la spec `leer-pdf`: una página sin texto puede tener bloques `marca_agua` (EBI-140), y la descripción de la ruta
  de bloques en `api/documentos.py`.
- Llevar al design de `descomprimir-zip` las decisiones de sus Desviaciones: entradas cifradas, evidencias sin `.zip` y
  tope previo de registros.
- Corregir la fila `S2-04-ocr` de `eval/comprobaciones-locales.md`: las comprobaciones de celda e identificador son de
  EBI-135 (ruta protegida). Añadir el servidor de OCR al diagrama de ADR-008 §2.
- Llevar al design y a la spec de `normalizar-tablas` las reglas de encabezado de sus Desviaciones (EBI-135).
- Corregir la lista de pruebas del design de `clasificar-documentos`: el escenario de publicar lleva el id del change, que es
  el que busca `trace`, y no `publicar-licitacion:` (EBI-78).
- ADR-009: falta `secopilot.pagina_propuesta` en la lista de atributos (EBI-149).

## Lecciones del run

Se vuelcan en `S2-lessons.md` al cerrar cada lote (L7).

- Resumidas en `S2-lessons.md`.
