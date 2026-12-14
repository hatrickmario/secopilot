# Spike S0-05 · Tiempo y fidelidad del OCR

Generado por `make spike-ocr` (2026-12-11 13:53). Equipo: Apple M5 Pro, **48 GB**, macOS 27.2.1. **No es el Mac de 32 GB del encargo**: los tiempos deberían ser parecidos (mismo chip), la memoria no. 10 páginas escaneadas de CO1.NTC.10633812: las 4 de `FIJACION DE INDICADORES.pdf` y las páginas 1, 3, 7, 18, 20 y 27 de `ESTUDIOS PREVIOS.pdf`.

PaddleOCR-VL 1.6 corre como en ADR-006 (pesos GGUF oficiales, detector PP-DocLayoutV3, 300 DPI), pero sobre llama.cpp con Metal (GPU integrada), no en CPU: por eso los tiempos no se parecen a los ~4 minutos por página del ADR-006.

## Puerta

- Mejor media por página: **9.4 s** (2 OCR a la vez, contando la carga de la pipeline). Umbral ≤ 75 s: **se cumple**.
- Las 98 páginas escaneadas de CO1.NTC.10633812 tardarían unos 15 minutos con esa configuración (extrapolación).
- `OCR_CONCURRENCIA_MAX` propuesto: **1**. Regla: 2 si con 2 a la vez las páginas por minuto suben al menos un 30 % y la memoria máxima no crece más de 4 GB; si no, 1. Ganancia medida +15 %, memoria 5.52 → 9.17 GB.

## Tiempos y memoria

| Configuración | Media s/página (con carga) | s/página sin carga: mediana / máx. | Páginas/min | Memoria máxima (GB) |
|---|---|---|---|---|
| PaddleOCR-VL, 1 a la vez | 10.9 | 10.1 / 15.7 | 5.5 | 5.52 |
| PaddleOCR-VL + OCR de bloques de imagen, 1 a la vez | 12.7 | 11.7 / 19.1 | 4.7 | 5.59 |
| PaddleOCR-VL, 2 a la vez | 9.4 | — | 6.4 | 9.17 |
| Tesseract `spa`, 450 DPI (referencia) | 3.2 | 3.3 / 4.6 | 18.9 | — |

Carga de la pipeline de PaddleOCR (detector y cliente): 1.7 s, una vez por proceso. Media por página sin contarla: 10.4 s. Memoria = huella física de llama-server más los procesos de OCR.

## Segundo plano

Lectura con pdfplumber del pliego definitivo (PDF con texto): 3.5 s sola (mediana de 3) y 5.0 s con el OCR de las 10 páginas en marcha (mediana de 3): +44 %. El OCR puede correr en segundo plano mientras el resto del flujo sigue.

## Aciertos sobre las 15 comprobaciones

Comprobaciones de `docs/spikes/ocr-comprobaciones.md`, escritas antes de ejecutar. Acierto: el texto aparece tras normalizar espacios, mayúsculas y etiquetas HTML; en las de asociación, además, a menos de 300 caracteres de su ancla.

| Motor | Aciertos | Aciertos sin contar espacios |
|---|---|---|
| PaddleOCR-VL 1.6 | 10/15 | 10/15 |
| PaddleOCR-VL 1.6 + OCR de bloques de imagen | 15/15 | 15/15 |
| Tesseract spa 450 DPI | 8/15 | 11/15 |

«Sin contar espacios» compara quitando todos los espacios (por ejemplo `15,3%` frente a `15,3 %`); los signos siguen contando. Es una lectura secundaria: la puntuación oficial es la primera columna.

| # | Archivo | Página | Tipo | PaddleOCR-VL | PaddleOCR-VL + bloques de imagen | Tesseract |
|---|---|---|---|---|---|---|
| 1 | FIJACION DE INDICADORES.pdf | 1 | norma | sí | sí | sí |
| 2 | FIJACION DE INDICADORES.pdf | 2 | umbral | no | sí | no |
| 3 | FIJACION DE INDICADORES.pdf | 2 | umbral | no | sí | no |
| 4 | FIJACION DE INDICADORES.pdf | 2 | umbral | no | sí | no |
| 5 | FIJACION DE INDICADORES.pdf | 2 | umbral | no | sí | no |
| 6 | FIJACION DE INDICADORES.pdf | 2 | umbral | no | sí | no |
| 7 | FIJACION DE INDICADORES.pdf | 2 | asociación en tabla | sí | sí | no |
| 8 | FIJACION DE INDICADORES.pdf | 3 | asociación en tabla | sí | sí | no |
| 9 | FIJACION DE INDICADORES.pdf | 4 | cifra | sí | sí | sí |
| 10 | ESTUDIOS PREVIOS.pdf | 1 | fecha | sí | sí | sí |
| 11 | ESTUDIOS PREVIOS.pdf | 7 | asociación en tabla | sí | sí | sí |
| 12 | ESTUDIOS PREVIOS.pdf | 7 | cifra | sí | sí | sí |
| 13 | ESTUDIOS PREVIOS.pdf | 18 | plazo | sí | sí | sí |
| 14 | ESTUDIOS PREVIOS.pdf | 20 | identificador | sí | sí | sí |
| 15 | ESTUDIOS PREVIOS.pdf | 20 | umbral | sí | sí | sí |

## Instalación en arm64

Python 3.12.14 (arm64): paddlepaddle 3.3.1, paddleocr 3.8.0, paddlex 3.8.0, pypdfium2 5.15.2. llama.cpp: version: 1.1.1 (build 12977, commit 1579b0254). tesseract 5.5.5. PaddlePaddle instala desde PyPI en Python 3.12 sobre arm64 (la ficha del modelo recomienda Docker en macOS; no hizo falta).
## Notas de la revisión (2026-12-11)

- **Hallazgo principal.** Con la configuración por defecto, PP-DocLayoutV3 clasifica como imagen la tabla sombreada de indicadores financieros de `FIJACION DE INDICADORES.pdf` (página 2) y su texto no se reconoce: se pierden los cinco umbrales (comprobaciones 2 a 6). Con `use_ocr_for_image_block=True` la pipeline los lee todos, con los signos `≥`, `<` y `>`, a cambio de 1 o 2 s más por página. Propuesta para S2-04: activar esa opción. No cambia el motor del ADR-006.
- **Paralelismo inestable.** Se hicieron tres corridas. Con 2 OCR a la vez, las páginas por minuto cambiaron +80 %, −3 % y +15 % frente a 1 a la vez: llama.cpp comparte una sola GPU y la ganancia depende de lo que esté caliente. La memoria sí es estable: unos 5,5 GB con 1 y unos 9,2 GB con 2. Por eso se propone `OCR_CONCURRENCIA_MAX` = 1 y repetir la medida en el Mac de 32 GB.
- Entre la segunda y la tercera corrida se corrigió un fallo de la puntuación (un `<` de umbral seguido de un `>` se tomaba por etiqueta HTML). Las comprobaciones no cambiaron; las cifras de este informe son las de la tercera corrida.
- Tesseract pierde `≥` (lo lee como `>`) y confunde `GI` con `G1`; tampoco conserva las filas de las tablas de la página 2 y 3.

## Revisión del autor contra el PDF (2026-12-13)

- **Comprobación 1** (FIJACION DE INDICADORES.pdf, página 1): confirmada. El texto está en `paddle-bloques-imagen-FIJACION_DE_INDICADORES-p01.md`. La primera comparación se hizo, por error, con la página 1 de ESTUDIOS PREVIOS.
- **Comprobación 7** (asociación en tabla, página 2): PaddleOCR-VL devuelve la tabla en HTML, con 3 filas de 8 celdas, con y sin OCR de bloques de imagen. Los cinco indicadores de la fila del proceso quedan bajo el encabezado de su columna: liquidez, endeudamiento, cobertura de intereses, rentabilidad sobre patrimonio y rentabilidad sobre el activo. Único error: una tilde de más en «INTERESÉS». Tesseract no devuelve estructura de tabla y pierde valores.
- **Lo débil es la comprobación, no el OCR.** El tipo «asociación» solo exige que el valor esté a menos de 300 caracteres del ancla y no mira la columna. Un valor de otra columna también pasaría.
- **Comprobación 14** (identificador, ESTUDIOS PREVIOS.pdf, página 20): el NIT aparece justo después del nombre de la entidad que identifica («Asegurado / Beneficiario: EL MUNICIPIO DE CHÍA NIT …») en los tres motores. Pero la comprobación solo pedía el número. **Regla del autor:** un identificador se comprueba y se extrae junto con el nombre que identifica, cuando el documento lo trae.
- **Tildes de más.** PaddleOCR-VL añadió una tilde que no está en el PDF en dos de las comprobaciones revisadas: «INTERESÉS» y «MUNICÍPIO». Tesseract no lo hizo. Las comparaciones de texto deben normalizar las tildes, y el error se cuenta aparte.
- **Decisión del autor.** Las mejoras de tablas se estandarizan en el Sprint 2, donde se implementa el OCR, y no se resuelven caso a caso en el Sprint 0:
  - comprobaciones de tipo celda (valor, fila y encabezado) para todas las celdas de las filas elegidas;
  - comprobaciones de tipo identificador (número y nombre de lo que identifica);
  - cada fila pasa a la extracción como pares «encabezado: valor»;
  - una tabla que sigue en otra página hereda el encabezado;
  - si la estructura no se recupera, la página lleva la marca «lectura deficiente».

  Quedan como criterios de aceptación de S2-04 y como métrica de S2-10.
