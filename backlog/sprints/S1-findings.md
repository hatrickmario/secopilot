# S1 · Hallazgos

Hallazgos del Sprint 1. Cada uno lleva una propuesta. Las que cambian el backlog, el PRD o un contrato son propuestas para
HITL-2: las aceptan los ingenieros.

## Evaluación local de S1-06 (16-dic)

`make comprobar-local` sobre el pliego de la demo (68 páginas), con revisión humana de MJ. Las métricas están en
«Evaluación local» de #69. Conclusiones:

- La cadena funciona con un pliego real: 381 de 394 citas verificadas (96,7 %), 605 s y ninguna omisión en las cuatro
  páginas sin requisitos que se revisaron. El recall del resto no se ha medido.
- Que la cita exista no dice que la propuesta sea correcta. En la muestra de 20, 16 eran requisitos para el proponente
  (80 %). De esos 16, 12 tenían bien el tipo (75 %) y 15 la categoría (94 %). De extremo a extremo, donde lo que no es
  requisito falla también en tipo y categoría, son 12 y 15 de 20. El punto débil es el tipo. Es una muestra pequeña, pero
  los errores se repiten por pocas causas.
- Las causas están en la definición que recibe el modelo (hallazgos 3 a 6) y en la lectura de tablas (1, 2 y 7). No hay
  datos que pidan cambiar de modelo.
- Esta corrida es la línea base para medir el prompt v2.

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 1 | S1-05, S1-06 | El lector guardaba al revés el texto girado, y el modelo rechazó la página 55 (`modelo:rechazo`). Con el lector corregido no hubo rechazo | Páginas 54 y 55 (matriz de riesgos); #79 | Corregido en #79, fusionado el 16-dic |
| 2 | S1-05 | La extracción recibe las filas de una tabla sin saber qué encabezado toca a cada celda. La tabla que sigue en otra página pierde el encabezado, y las tablas del PDF traen columnas vacías y encabezados partidos. S2-04 lo resuelve solo para las tablas leídas por OCR | Páginas 54 y 55 | Historia nueva en el Sprint 2: normalizar también las tablas con texto nativo. Quitar columnas vacías, unir encabezados, buscarlos en los cuatro bordes, heredarlos en la página siguiente y entregar pares «encabezado: valor». Si no se reconocen, «Lectura deficiente». [EBI-135](https://linear.app/ebis-lab/issue/EBI-135), en Triage |
| 3 | S1-06 | Los criterios de desempate salen como `criterio_ponderable`, pero no dan puntos y ninguno de los cuatro tipos les encaja. El PRD (§2) ya los deja sin valorar, con sus documentos en la lista de tareas de la oferta | 13 de los 31 «ponderable» y «jurídica» (páginas 30, 32, 34 y 35) | Separar el desempate con un tipo o una marca propia (nota de MJ). Cambia PRD §5.1 y el contrato de `Requisito`. [EBI-136](https://linear.app/ebis-lab/issue/EBI-136), en Triage |
| 4 | S1-06 | Las obligaciones del contratista (cobrar, firmar actas) salen como requisitos del proponente. El prompt pide solo lo exigido «al proponente»; el PRD §5.2 las contempla como «No valorable», por compromiso de ejecución | 4 de 20 en la muestra (páginas 37, 38 y 53) | Decidir antes de anotar el gold si se descartan o se extraen como «No valorable». Excluir las minutas informativas. [EBI-136](https://linear.app/ebis-lab/issue/EBI-136), en Triage |
| 5 | S1-06 | El prompt solo da el nombre de las seis categorías, y el PRD §5.1 solo define `equipo_de_trabajo` | `prompts/extraccion/v1/sistema.md` | Definir las seis en el PRD y en el prompt v2, con ejemplos de los límites: el documento de constitución de un consorcio es habilitante y jurídico, y el certificado que da puntaje es ponderable. [EBI-136](https://linear.app/ebis-lab/issue/EBI-136), en Triage |
| 6 | S1-06, S1-07 | Cuando hay duda entre dos categorías, el modelo elige una y no lo dice | Revisión de MJ | Que sugiera una y marque la duda, y que el requisito quede `pendiente_revision` (nota de MJ). Ese estado ya existe en S1-07. [EBI-136](https://linear.app/ebis-lab/issue/EBI-136), en Triage |
| 7 | S1-05 | Una cita puede verificarse y no ser fiel al pliego: se compara con el texto del lector, que en una tabla mezcló el número de fila con la celda | Página 35 («Sociedad de 11.- Beneficio») | Añadir el caso a la historia del hallazgo 2 y comprobar la fidelidad con una muestra humana en cada evaluación. [EBI-135](https://linear.app/ebis-lab/issue/EBI-135), en Triage |
| 8 | PRD §5.4 | La regla por defecto da por no subsanables los documentos de desempate, y este pliego dice que sí lo son | Página 36, según MJ | Manda el pliego, como ya dice §5.4: la regla solo vale cuando el pliego calla. Al extraer «subsanable», leerlo del texto y usar este caso como prueba. [EBI-136](https://linear.app/ebis-lab/issue/EBI-136), en Triage |
| 9 | S1-03 | La consulta a SECOP II se corta a los 10 s por fase. Con 30 s contestó en 29,4 s. La evaluación usó la respuesta grabada | `FASE_MAXIMA_S` | Subir el límite en un PR aparte. [EBI-137](https://linear.app/ebis-lab/issue/EBI-137), en el Sprint 1 (#107) |
| 10 | S1-06 | La extracción es todo o nada: un rechazo del modelo en una página descarta las que ya habían respondido | Primera corrida: rechazo en la 55, se perdieron las 54 anteriores | Guardar las páginas extraídas y marcar las rechazadas como «sin extraer». Cambia el diseño aprobado de S1-06. [EBI-138](https://linear.app/ebis-lab/issue/EBI-138), en Triage; implementado en el [PR 85](https://github.com/hatrickmario/secopilot/pull/85) a petición de MJ |
| 11 | S1-06 | Si Haiku rechaza una página, no hay otro modelo que la intente, y repetir no sirve | Rechazo en 5 de 5 intentos; Sonnet respondió 3 de 3, pero sobre texto ilegible | Pedir a Sonnet solo las páginas rechazadas, después de EBI-138. Exige revisar ADR-008 y evaluar a Sonnet. En espera: MJ decide hacerlo solo si aparecen más rechazos. [EBI-139](https://linear.app/ebis-lab/issue/EBI-139), en Triage |

## Gate 2 del PR 79 (16-dic)

Las revisiones encontraron fallos en la primera versión del lector, ya corregidos en el mismo PR. Estas mejoras no bloquean.
El análisis está en un [comentario del PR](https://github.com/hatrickmario/secopilot/pull/79#issuecomment-7789044867), y MJ aceptó
sus recomendaciones el 16-dic.

MJ midió los límites en el pliego de la demo (68 páginas): texto girado en la 54 y la 55, y ninguna página con texto en
diagonal, en espejo o con una tabla entera girada. Falta medir los demás pliegos.


| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 12 | S1-05 | El lector ya trata el texto girado, pero ni la spec ni la respuesta 2 de `design.md` lo dicen. Solo lo protegen pruebas unitarias | Tareas 1.8 y 1.9 de `leer-pdf` | Añadir el escenario y ajustar el diseño al cerrar el change |
| 13 | S1-05 | Una tabla entera girada en una hoja sin `/Rotate` se lee por columnas. Ya pasaba antes | Revisión de código | Resolverlo en [EBI-135](https://linear.app/ebis-lab/issue/EBI-135), después de medir los demás pliegos. En la demo no aparece |
| 14 | S1-05 | Una marca de agua en diagonal mete letras sueltas en las líneas y celdas que cruza, y una cita literal puede no verificarse. Ya pasaba antes | Revisión de código, con PDF sintéticos | En la demo no aparece. Poner el texto oblicuo en sus propios bloques, antes de S2-11. [EBI-140](https://linear.app/ebis-lab/issue/EBI-140), en Triage |
| 15 | S1-05 | Dos sellos girados de varias líneas, alineados en un mismo margen, se mezclan línea a línea | Revisión de pruebas | Aceptado como límite: separarlos rompería las listas giradas de etiqueta y valor |
| 16 | S1-05, S2-08 | Un documento ya leído no se puede volver a leer: subir el mismo archivo da `duplicado`, y S2-08 solo repite la extracción | Revisión del PR 79, punto 3 | «Reextraer» también relee el documento. Aceptado por MJ y anotado en [EBI-84](https://linear.app/ebis-lab/issue/EBI-84) y, para los documentos de empresa, en [EBI-24](https://linear.app/ebis-lab/issue/EBI-24) |

## Gate 2 del PR 69 (16-dic)

Las revisiones encontraron un fallo, ya corregido en el mismo PR: la cita se buscaba en la página que decía el modelo, no en la
que se le envió, y un requisito podía guardarse con una página equivocada. Estas mejoras no bloquean.

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 17 | S1-06 | Un corte pasajero del modelo deja el documento en `extraccion_fallida`, y todavía no hay una acción para reintentarlo | Revisión de código; `design.md`, respuesta 6 | Igual que el hallazgo 10, con la causa `modelo:api`. Decidir si un fallo pasajero vuelve a la cola o basta con «Reextraer» ([EBI-84](https://linear.app/ebis-lab/issue/EBI-84)) |
| 18 | S1-06 | Los documentos leídos antes de S1-06 no se extraen solos: siguen en `procesado`, sin requisitos | Revisión de código | Todavía no hay ruta para retirar un documento. En local, borrar esa licitación de la base y crearla de nuevo. Desde EBI-84, «Reextraer» |
| 19 | S1-06 | `design.md` no recoge las barras sueltas de las tablas, la tabla `extracciones`, los requisitos repetidos ni que la página citada debe ser la enviada | Revisión de diseño | Llevarlo a `design.md` o a la spec al cerrar el change |
| 20 | S1-06, S1-08 | `normalizar` alimenta también la huella del requisito. Cuando S1-08 guarde decisiones por huella, cambiarla dejaría huérfanas las decisiones ya tomadas | Revisión de diseño | Dejar escrito que, desde S1-08, tocar `normalizar` exige migrar las huellas |
| 21 | S1-16, S1-06 | `SECOPILOT_MODELO` no tiene efecto: la extracción usa siempre el modelo por defecto | Revisión de código. Ya pasaba antes | Usar el valor configurado o quitar la variable |
| 22 | S1-06 | `S1-06-extraccion` divide el tiempo y los tokens de toda la licitación entre las páginas de un solo documento | Revisión de código | Con más de un documento, rotular esas cifras como totales. La medida del 16-dic debe leerse con esta salvedad si el borrador tenía más de uno |
| 23 | S1-06, S1-07 | `registrar_etapa` no deja indicar la versión del prompt | Revisión de diseño | Añadir el parámetro, como tarde cuando otra etapa con modelo se registre por ahí |
| 24 | S1-06 | Ninguna prueba distingue, en el evento de descarte, la página enviada de la que dijo el modelo. La prueba de aceptación tampoco cubre la cita de otra página, que sí está en las unitarias | Revisión de pruebas | Añadir los dos casos y decir en ADR-009 que el evento lleva la página enviada. El de aceptación es del rol tester |

## Gate 2 del PR 71 (16-dic)

Las revisiones encontraron tres fallos, ya corregidos en el mismo PR: el texto del pliego podía cerrar las etiquetas del prompt de
validación, un motivo vacío del agente se guardaba tal cual y la comprobación local no esperaba a la validación. También faltaba
una prueba del recuento con un estado a cero. Estas mejoras no bloquean.

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 25 | S1-07 | El fragmento citado son tres bloques, así que una cita larga queda cortada. El agente juzga el final solo por el texto literal | `design.md`, respuesta 2; revisión de diseño | Decidir con la evaluación local si el fragmento llega hasta el bloque siguiente al final de la cita. Cambia `design.md` y quizá las grabaciones. Conviene antes de S1-11b, que usa la misma regla |
| 26 | S1-06 | La petición de extracción tiene el mismo hueco: un `</pagina>` escrito en el documento cierra su bloque de datos | Revisión de código | Aplicarle el mismo arreglo. El riesgo es menor, porque la cita se verifica contra la página |
| 27 | S1-07 | Los requisitos extraídos antes de S1-07 quedan sin estado y no salen al filtrar por `pendiente_revision` | Revisión de código | Como en el hallazgo 18: en local, borrar esa licitación de la base y crearla de nuevo |
| 28 | S1-07, S2-08 | El recuento por estado se lee de los requisitos actuales. Si se retira o se reextrae un documento, la ejecución anterior pierde su recuento | Revisiones de código y de diseño | Guardar el recuento, o contarlo por trabajo, en la historia que añada la reextracción ([EBI-84](https://linear.app/ebis-lab/issue/EBI-84)) |
| 29 | S1-07 | Si un documento se retira entre dos lecturas, la lista sale más corta que su `total` | Revisión de código | Traer el nombre del documento en la misma consulta |
| 30 | S1-07 | Si una ejecución dejara de terminar, una prueba de la comprobación local tardaría hasta una hora en fallar | Revisión de pruebas | Acortar la espera en esa prueba |
| 31 | ADR-008 | §3.5 no recoge la ruta `GET …/ejecuciones/{e}` | Revisión de diseño | Añadirla en el close |

## Gate 2 del PR 95 (17-dic)

Las revisiones encontraron dos pruebas débiles en `test_con_gold` y tres fallos (un estado terminal sin causa esperaba la hora
entera, la coincidencia con `--api` salía siempre 1,0 y `make eval` registraba el commit «desconocido»), ya corregidos en el
mismo PR. Estas mejoras no bloquean.

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 32 | S1-14 | `entorno_propio` (base, colección y bucket propios, API y worker) solo se prueba con dobles | Informe del dev | Una corrida de `make eval` y `make humo` en la máquina de un ingeniero antes del close |
| 33 | S1-14 | `design.md` pide un prefijo de almacenamiento propio; no hay variable de prefijo de S3 y el entorno usa un bucket por repetición | Informe del dev | Corregir `design.md` en el close |
| 34 | S1-14 | Ninguna prueba tiene propuestas `confirmado` ni en estados distintos de validado o pendiente; el desempate por `orden` no se prueba por la vía de la API | Revisión de pruebas | Unitaria de `informe.metricas_gold` con esos casos |
| 35 | S1-14 | Con más de dos repeticiones la coincidencia suma los pares consecutivos; con gold sin `--tramo` se mide todo el documento | Informe del dev | Confirmar la regla con los ingenieros |
| 36 | S1-14 | La interfaz pública del harness (`Elemento`, `Api`, `ejecutar`) no estaba en `design.md`; la fijó el run | Informe del tester | Incluir las firmas en `## Public interface` desde la DoR |

## Lote 2: revisión de los PR 94 y 96 (17-dic)

Las propuestas de las revisiones de #94 y #96 las aprobó MJ. Dos ya entraron: #99 (`make frontend-test` comprueba
tipos y build) y #100 (`make e2e-navegador` prepara los certificados de SINT-A). Los `design.md` que hay que corregir
están en «Pendiente para el close» de `S1-status.md`.

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 37 | S1-13b | `test_dos_workers_no_reclaman_el_mismo_trabajo` (G2) falló dos veces con `1213 Deadlock found`, en #96 y en #99, y pasó al relanzarlo | Logs de la CI | Reintentar `reclamar()` ante el 1213, con unitaria ([EBI-143](https://linear.app/ebis-lab/issue/EBI-143)) |
| 38 | S1-13a | El agente `tester` no puede ejecutar Vitest; las pruebas de la interfaz las escribió la sesión del hilo | `.claude/agents/tester.md` | Añadir `npx vitest run` a sus herramientas, HITL-3 ([EBI-144](https://linear.app/ebis-lab/issue/EBI-144)) |
| 39 | S1-13b | G3 de empresa admite `no_analizado` por grabación faltante: la valoración se grabó con la extracción simulada | `test_flujo_empresa.py`, `TODO(HITL-4)` | La aceptación de S1-11b valora con la extracción grabada y se graba en HITL-4 ([EBI-145](https://linear.app/ebis-lab/issue/EBI-145)) |
