# Spike S0-05 · Comprobaciones del OCR

Quince comprobaciones de cifras, fechas y umbrales sobre las páginas que mide `make spike-ocr`, todas escaneadas, de CO1.NTC.10633812/1-Pliegos. Se escriben **antes** de ejecutar el OCR, leyendo la página renderizada, y no se cambian después de ver los resultados.

Propuestas el 2026-12-11 a partir de la imagen de cada página. **Pendiente: un ingeniero las revisa contra el PDF antes de dar por bueno el informe.**

Cómo se puntúan: el texto de «Debe aparecer» tiene que estar en la salida del motor tras normalizar espacios, mayúsculas y etiquetas HTML. Si la fila tiene «Junto a», además el texto debe estar a menos de 300 caracteres de esa ancla (asociación de una celda con su fila o de una cifra con su concepto). Los signos (`≥`, `<`, `>`, `%`, `$`) y la puntuación de las cifras cuentan.

| # | Archivo | Página | Tipo | Debe aparecer | Junto a |
|---|---|---|---|---|---|
| 1 | FIJACION DE INDICADORES.pdf | 1 | norma | `numeral 15 del artículo 25 de la Ley 80 de 1993` | — |
| 2 | FIJACION DE INDICADORES.pdf | 2 | umbral | `AC/PC ≥ 1,5` | — |
| 3 | FIJACION DE INDICADORES.pdf | 2 | umbral | `PT / AT < 43 %` | — |
| 4 | FIJACION DE INDICADORES.pdf | 2 | umbral | `UO / GI > 4,4` | — |
| 5 | FIJACION DE INDICADORES.pdf | 2 | umbral | `UO/P > 15,3 %` | — |
| 6 | FIJACION DE INDICADORES.pdf | 2 | umbral | `UO/AT > 9,5 %` | — |
| 7 | FIJACION DE INDICADORES.pdf | 2 | asociación en tabla | `1,74` | `SA-MC-032-2025` |
| 8 | FIJACION DE INDICADORES.pdf | 3 | asociación en tabla | `67%` | `PSA-UNP-058-2022` |
| 9 | FIJACION DE INDICADORES.pdf | 4 | cifra | `cero pesos ($0,0)` | — |
| 10 | ESTUDIOS PREVIOS.pdf | 1 | fecha | `JULIO DE 2026` | `FECHA DE EMISIÓN` |
| 11 | ESTUDIOS PREVIOS.pdf | 7 | asociación en tabla | `$156.000.000` | `Impuesto Predial Unificado` |
| 12 | ESTUDIOS PREVIOS.pdf | 7 | cifra | `($82.500.000)` | — |
| 13 | ESTUDIOS PREVIOS.pdf | 18 | plazo | `sesenta (60) días calendario` | — |
| 14 | ESTUDIOS PREVIOS.pdf | 20 | identificador | `NIT 899.999.172-8` | — |
| 15 | ESTUDIOS PREVIOS.pdf | 20 | umbral | `Ocho por ciento (8%)` | — |
