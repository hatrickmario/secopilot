Capa 3. Lectores de documentos, `MotorOcr` y descompresión de ZIP (ADR-008 §3.15).

- `pdf.py`: `leer_pdf(contenido)` con pdfplumber 0.11.11 (ADR-005). Devuelve páginas con sus bloques (una línea de texto
  o una fila de tabla con bordes), cada uno con página, caja y orden; una página sin caracteres imprimibles
  `requiere_ocr` y no tiene bloques. `LecturaFallida` lleva la causa `lectura:pdf_ilegible` o `lectura:pdf_cifrado`.
