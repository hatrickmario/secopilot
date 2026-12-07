# ADR-006 — Selección del motor OCR por fidelidad de extracción

**Estado** aceptado para el MVP · **Fecha de decisión** 2026-12-02

## Decisión

Usar **PaddleOCR-VL 1.6 con detección automática de regiones** para el OCR de SECOPilot. Obtuvo el mejor resultado entre los motores probados, con **22/22** comprobaciones en recortes y **16/17** en páginas completas. En páginas completas recuperó los diez campos exactos y las cuatro asociaciones de tablas y gráficos.

El primer criterio es la fidelidad de la extracción. Una fecha, un importe o un código mal leído puede cambiar la evaluación de un requisito. Se exige conservar los signos, cifras y asociaciones con su fila o etiqueta. También se requiere procesamiento local y trazabilidad hasta la página original. El tiempo de procesamiento se usa como desempate.

## Evaluación inicial de Tesseract

La prueba de detección de páginas que necesitan OCR incluyó 17 casos con escaneos, páginas mixtas, logotipos y capas de texto degradadas. La regla de `pypdf` basada en imágenes y ausencia de texto acertó 14/17. La regla basada en el área de la imagen más grande acertó 16/17. Ambas omitieron una capa degradada.

Después se probaron tres configuraciones de Tesseract sobre las mismas cinco páginas con 15 comprobaciones por configuración. Se verificaron fragmentos exactos, asociaciones de celdas y el tratamiento de capas de texto existentes.

| Tesseract en español | Aciertos | Tiempo total en CPU | Fallos observados |
| --- | ---: | ---: | --- |
| `spa` fast, 300 DPI | 13/15 | 2,74 s | Tilde en «íntegramente» y fecha en una capa degradada |
| `spa` best, 300 DPI | 14/15 | 12,63 s | Fecha en una capa degradada |
| `spa` best 4.1.0, 450 DPI | 15/15 | 14,08 s | Ninguno en las comprobaciones anotadas |

La configuración a 450 DPI obtuvo el mejor resultado de Tesseract y sirvió de referencia para las comparaciones posteriores.

## Comparación de motores en recortes

Los cuatro motores recibieron los mismos siete recortes de texto, tablas y un gráfico rotulado, con las resoluciones de sus configuraciones. Los recortes procedían de diferentes archivos de prueba e incluían casos controlados. Se comprobaron 13 campos, ocho asociaciones y una secuencia de lectura.

| Motor | Campos | Asociaciones | Orden | Total |
| --- | ---: | ---: | ---: | ---: |
| **PaddleOCR-VL 1.6** | **13/13** | **8/8** | **1/1** | **22/22** |
| Unlimited-OCR 1 Q8_0 | 13/13 | 6/8 | 1/1 | 20/22 |
| GLM-OCR BF16 | 11/13 | 8/8 | 0/1 | 19/22 |
| Tesseract `spa` best | 10/13 | 8/8 | 0/1 | 18/22 |

PaddleOCR recuperó las filas de una tabla tras ajustar el orden de entrada de la imagen y la instrucción de reconocimiento. En ese recorte transcribió «habilitantes» como «habitantes», una palabra fuera de las comprobaciones puntuadas. Unlimited-OCR identificó el gráfico y omitió sus porcentajes. GLM-OCR falló en un folio, una tilde y el orden de columnas. Tesseract falló en una fecha de cierre, una diéresis, el signo `±` y el orden de columnas.

## Comparación en páginas completas

Se anotaron 17 comprobaciones antes de ejecutar los motores. La muestra incluyó tres páginas completas de distintos archivos de prueba, con contenido escaneado y un caso controlado de dos columnas y un gráfico rotulado. La puntuación normalizó espacios y comprobó campos exactos, asociaciones y orden de lectura.

| Configuración | Campos | Asociaciones | Orden | Total |
| --- | ---: | ---: | ---: | ---: |
| **PaddleOCR-VL 1.6, 300 DPI, detector PP-DocLayoutV3** | **10/10** | **4/4** | **2/3** | **16/17** |
| Unlimited-OCR 1 Q8_0, 150 DPI | 10/10 | 2/4 | 2/3 | 14/17 |
| Tesseract `spa` best 4.1.0, 450 DPI | 8/10 | 3/4 | 2/3 | 13/17 |

- **PaddleOCR** leyó correctamente un identificador, vinculó una fecha con su actividad y conservó el signo `±` en un porcentaje. También asoció los rótulos del gráfico con sus porcentajes. Mezcló el orden de las dos columnas.
- **Unlimited-OCR** conservó el orden de las dos columnas y omitió las dos asociaciones del gráfico y un encabezado. Una página se volvió a evaluar con la misma imagen y modelo tras agotarse el tiempo de espera del primer intento.
- **Tesseract** confundió una letra con un número en un identificador, perdió la asociación de una fecha con su actividad, sustituyó `±` por `+` y mezcló el orden de las columnas.

PaddleOCR se evaluó en CPU con los pesos GGUF oficiales, detección automática de regiones y reconocimiento de gráficos. En dos páginas de prueba tardó cerca de cuatro minutos por página. Tesseract tardó 11 y 15 segundos en esas mismas páginas. Unlimited-OCR 2, GLM-OCR en páginas completas y la lectura de gráficos sin rótulos quedan fuera de esta prueba.

## Alternativas revisadas en documentación

OCRmyPDF con Tesseract permite generar un PDF buscable. Tesseract como ejecutable requiere renderizar y asociar cada página. PP-StructureV3 ofrece análisis de diseño y tablas. Azure Document Intelligence ofrece un servicio administrado que requiere enviar los documentos al proveedor.

