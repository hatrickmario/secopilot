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
| 16 | FIJACION DE INDICADORES.pdf | 2 | celda | `PROCESO: MENOR CUANTÍA No. SA-MC-032-2025` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 17 | FIJACION DE INDICADORES.pdf | 2 | celda | `ENTIDAD: ALCALDIA DISTRITAL BARRANCABERMEJA` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 18 | FIJACION DE INDICADORES.pdf | 2 | celda | `OBJETO: ADQUISICIÓN, ADAPTACIÓN E IMPLEMENTACIÓN DE UN SOFTWARE PARA EL FORTALECIMIENTO DE LAS ACCIONES DE INSPECCIÓN, VIGILANCIA Y CONTROL SANITARIO A LOS ESTABLECIMIENTOS DE INTERÉS EN SALUD PUBLICA UBICADO` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 19 | FIJACION DE INDICADORES.pdf | 2 | celda | `ÍNDICE DE LIQUIDEZ: 1,74` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 20 | FIJACION DE INDICADORES.pdf | 2 | celda | `ÍNDICE DE ENDEUDAMIENTO: 50%` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 21 | FIJACION DE INDICADORES.pdf | 2 | celda | `RAZÓN DE COBERTURA DE INTERESES: 2,55` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 22 | FIJACION DE INDICADORES.pdf | 2 | celda | `RENTABILIDAD SOBRE PATRIMONIO: 4,00%` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 23 | FIJACION DE INDICADORES.pdf | 2 | celda | `RENTABILIDAD SOBRE EL ACTIVO: 3,00%` | `MENOR CUANTÍA No. SA-MC-032-2025` |
| 24 | FIJACION DE INDICADORES.pdf | 3 | celda | `PROCESO: MSA-MC-2023_003` | `MSA-MC-2023_003` |
| 25 | FIJACION DE INDICADORES.pdf | 3 | celda | `ENTIDAD: ICTY` | `MSA-MC-2023_003` |
| 26 | FIJACION DE INDICADORES.pdf | 3 | celda | `OBJETO: ADQUISICIÓN DE UNA HERRAMIENTA DE SOFTWARE EN AMBIENTE WEB, IMPLEMENTACIÓN, MIGRACIÓN DE DATOS, CAPACITACIÓN, SOPORTE Y PUESTA EN FUNCIONAMIENTO DE UN SISTEMA INTEGRAL (ERP) LICENCIADO, MÓDULOS DE CONTABILIDAD, TESORERÍA, PRESUPUESTO, ALMACÉN, NOMINA, GESTIÓN DOCUMENTAL -VENTANILLA ÚNICA PARA MEJORAR LOS PROCESOS ADMINISTRATIVOS, FINANCIEROS Y DE GESTIÓN DEL INSTITUTO DE CULTURA Y TURISMO DE YOPAL` | `MSA-MC-2023_003` |
| 27 | FIJACION DE INDICADORES.pdf | 3 | celda | `ÍNDICE DE LIQUIDEZ: 25,0` | `MSA-MC-2023_003` |
| 28 | FIJACION DE INDICADORES.pdf | 3 | celda | `ÍNDICE DE ENDEUDAMIENTO: 30%` | `MSA-MC-2023_003` |
| 29 | FIJACION DE INDICADORES.pdf | 3 | celda | `RAZÓN DE COBERTURA DE INTERESES: 5,0` | `MSA-MC-2023_003` |
| 30 | FIJACION DE INDICADORES.pdf | 3 | celda | `RENTABILIDAD SOBRE PATRIMONIO: 15,00%` | `MSA-MC-2023_003` |
| 31 | FIJACION DE INDICADORES.pdf | 3 | celda | `RENTABILIDAD SOBRE EL ACTIVO: 10,00%` | `MSA-MC-2023_003` |
| 32 | FIJACION DE INDICADORES.pdf | 3 | identificador | `SAMC-006-2022` | `ALCALDÍA DISTRITAL DE SANTA MARTA` |
