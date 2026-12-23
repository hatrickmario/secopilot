Capa 3. Lectores de documentos, `MotorOcr` y descompresión de ZIP (ADR-008 §3.15).

- `pdf.py`: `leer_pdf(contenido)` con pdfplumber 0.11.11 (ADR-005). Devuelve páginas con sus bloques (una línea de texto
  o una fila de tabla con bordes), cada uno con página, caja y orden; una página sin caracteres imprimibles
  `requiere_ocr` y no tiene bloques. El texto en diagonal (15 a 75 grados) no entra en líneas ni celdas: sale en bloques
  `marca_agua` al final de la página, y no cuenta como texto para `requiere_ocr`. `LecturaFallida` lleva la causa `lectura:pdf_ilegible` o `lectura:pdf_cifrado`.
  El texto girado se lee en su dirección y cada párrafo va entero; las filas de una tabla son las de la página tal como se
  ve, y las cajas, las de la página sin girar.
