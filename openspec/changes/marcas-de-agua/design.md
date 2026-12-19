# Design: marcas-de-agua

## Context

FR-05, ADR-005 (pdfplumber), el lector de `leer-pdf` (S1-05) con el texto girado de #79. Diseño común en
`backlog/sprints/S2-plan.md` §4.9 (fábricas).

## Public interface

- `TipoBloque` (dominio y contrato) añade `marca_agua`. `GET …/documentos/{d}/bloques` los devuelve con su caja y su
  orden, como cualquier otro bloque.
- `lectores.pdf.leer_pdf(contenido: bytes) -> LecturaPdf` no cambia de firma. `lectores.pdf.Bloque.tipo` admite
  `"marca_agua"`.
- La etapa `extraccion` no envía los bloques `marca_agua` al modelo ni los usa para verificar citas, y una página
  que solo tiene bloques `marca_agua` se omite como una página sin texto (no hay petición). La etapa `indexacion` del
  repositorio tampoco los indexa, así que no son fragmentos de evidencia.
- Fábrica: `pliego_sint(..., marca_agua: str | None = None, angulo_marca: float = 45.0)` en
  `backend/tests/fabricas/pdf.py` dibuja `marca_agua` en diagonal (fuente grande, gris) sobre la primera página con
  texto, cruzando el texto y la tabla si la hay. `inclinacion_texto: float = 0.0` inclina todo el texto de la página
  (para el escaneo torcido).

## Decisions

- **Qué es diagonal.** Se toma el ángulo de giro de la matriz de texto (`matrix` de pdfminer) y se normaliza a
  [0, 90): `a = ángulo mod 90`. El carácter es diagonal si 15 ≤ a ≤ 75, extremos incluidos; si no, es texto derecho o
  girado (#79). Así 14 y 76 grados no son diagonales, y 15 y 75 sí. Un escaneo torcido de 2 grados es derecho.
- **Agrupación.** Los caracteres diagonales se agrupan en un bloque `marca_agua` por línea de base común: misma
  dirección y distancia perpendicular a la línea de base de 3 pt como mucho. Su `texto` son los caracteres en el
  orden de la dirección de escritura, con un espacio donde el hueco supera media anchura de carácter. Su caja es la
  envolvente de sus caracteres.
- **Orden.** Los bloques `marca_agua` van después de todos los bloques de la página, para no cambiar el `orden` de los
  demás.
- **Sin marca, resultado idéntico.** La prueba compara con una instantánea JSON de los bloques (texto, tipo, caja y
  orden) de `pliego_sint_s1()` y de la fábrica de tabla de `tests/fabricas/pdf.py`, generada desde `master` por el
  tester en su commit de rojo, en `backend/tests/aceptacion/instantaneas/marcas-de-agua-sin-diagonal.json`. No se usa
  el texto girado, que no tiene fábrica.

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo. Numeradas como las preguntas del lector.

1. Ángulo normalizado a [0, 90): diagonal si 15 ≤ a ≤ 75, extremos incluidos. La tabla unitaria espera 14 → no,
   15 → sí, 45 → sí, 75 → sí, 76 → no, 90 → no y 135 → sí.
2. La instantánea la genera el tester en su commit de rojo, desde `master`, con `pliego_sint_s1()` y la fábrica de tabla
   existente, en `backend/tests/aceptacion/instantaneas/marcas-de-agua-sin-diagonal.json`. Sin texto girado.
3. «Texto apenas inclinado (2°)»: la prueba solo afirma que no hay bloques `marca_agua` y que todos son `texto`; no
   compara las líneas con las del PDF sin inclinar.
4. Los bloques `marca_agua` no se indexan en el repositorio (`servicios/indexacion.py`) y no se usan para verificar
   citas en la extracción. La valoración verifica contra fragmentos indexados, así que tampoco los ve.
5. `texto` de un bloque `marca_agua`: los caracteres en el orden de escritura, con espacio donde el hueco supera media
   anchura de carácter. Línea de base común: misma dirección y a 3 pt como mucho.
6. Una página con solo bloques `marca_agua` se omite en la extracción como una página sin texto.
7. Estimación: 5 puntos, ya en Linear.
