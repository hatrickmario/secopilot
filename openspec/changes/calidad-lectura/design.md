# Design: calidad-lectura

## Context

FR-05, FR-30, ADR-008 §3.7 (la etapa devuelve el resultado y `cerrar` lo escribe) y §3.12 (umbrales). Diseño común en
`backlog/sprints/S2-plan.md` §4.4 (P3). Esta historia va antes que S2-03 (DOCX, XLSX y HTML valen 1) y S2-04 (el OCR
usa la misma función sobre su texto).

## Public interface

- **Dominio.** `secopilot.dominio.calidad.calidad_unidad(texto: str, *, tabla_sin_estructura: bool = False) -> float |
  None`. Devuelve `None` si el texto no tiene ninguna palabra contable ni imprimible (la unidad requiere OCR).
  `secopilot.dominio.calidad.es_deficiente(calidad: float | None, umbral: float) -> bool`: `calidad < umbral`,
  estricto; `None` nunca es deficiente.
  `secopilot.dominio.calidad.calidad_documento(calidades: Iterable[float | None]) -> float | None`: el mínimo de las
  que no son `None`, o `None` si no hay ninguna.
- **Umbrales.** `prompts/umbrales.yaml` añade `calidad_lectura_umbral: 0.80`; `Umbrales.calidad_lectura_umbral: float`
  (entre 0 y 1).
- **`Documento`** (contrato) añade:
  - `calidad: float | null`: la del documento; `null` sin leer o si ninguna página tiene calidad;
  - `calidades: list[CalidadPagina] | null`, con `CalidadPagina = {pagina: int, calidad: float | null}`, una por
    página o unidad leída, incluidas las que tienen `calidad: null`;
  - `paginas_lectura_deficiente: list[int] | null`: números de página bajo el umbral, `[]` si ninguna.
- **`Requisito`** (contrato) añade `lectura_deficiente: bool` (por defecto `false`). `motivo_revision` admite el valor
  `lectura_deficiente`. Con la sesión de una empresa, `lectura_deficiente` se oculta como `motivo_revision`.
- **Fábrica.** `pliego_sint(..., paginas_degradadas: Sequence[int] = ())` en `backend/tests/fabricas/pdf.py`: esas
  páginas llevan escrito, con Helvetica, el literal `(cid:N)` en al menos el 60 % de sus palabras, más una línea
  legible: pdfplumber devuelve ese mismo texto, que es lo que mide la heurística. Constante `TEXTO_CALIDAD_MEDIA`: un
  texto que, con el pie «Pagina N de M» que añade `pliego_sint`, da a su página una calidad entre 0,80 y 0,90 (la
  prueba lo afirma antes de usarla).

## Decisions

- **Palabras.** Antes de contar, cada `(cid:N)` y cada U+FFFD se separan como palabras propias. Las palabras son las
  separadas por espacios. A cada palabra se le quitan por los dos lados los signos `.,;:()[]{}"'«»¿?¡!`.
- **Neutras (no cuentan):** las que quedan vacías, y las formadas solo por signos de esta lista:
  `- – — • · / | : ; , . ( ) % $ # ° º ª ≥ ≤ < > = + ± * _`.
- **Legibles:**
  1. alfabéticas (letras latinas con tildes, `ñ` y `ü`) de 2 o más letras con al menos una vocal (`aeiouáéíóúü`, o
     `y` al final), sin distinguir mayúsculas («RUT» es legible);
  2. de una letra en `{a, e, o, u, y}`, sin distinguir mayúsculas;
  3. números: `^[$]?[+-]?\d[\d.,]*%?$`, y fechas o rangos con `-` o `/` entre grupos de dígitos;
  4. identificadores: letras y dígitos con al menos un dígito y una letra, separados o no por `.-/_`
     (`CO1.NTC.10633812`, `SAMC-014-2026`);
  5. abreviaturas: `^([A-Za-zÁÉÍÓÚÑáéíóúñ]\.)+[A-Za-zÁÉÍÓÚÑáéíóúñ]?$` (`S.A.S`) y `Nº`, `No`, `N°`.
- **Ilegibles:** el resto, incluidas las que contienen `(cid:`, U+FFFD o un carácter de control.
- **Calidad** = legibles / (legibles + ilegibles), redondeada a 3 decimales. Si hay texto imprimible pero ninguna
  palabra contable (solo signos), vale 1,0. Con `tabla_sin_estructura`, `min(calidad, 0.5)`.
- **Tabla de casos** (`tests/unitarias/dominio/test_calidad.py`):

  | Texto | Calidad |
  |---|---|
  | «El proponente debe aportar el RUT.» | 1,0 |
  | «Valor: $ 1.234.567,89 (15 %) hasta 2026-12-19» | 1,0 |
  | «Proceso CO1.NTC.10633812 · SAMC-014-2026» | 1,0 |
  | «(cid:3)(cid:4)(cid:5) texto» | 0,25 |
  | «\uFFFD\uFFFD válido» | 0,333 |
  | «a o y e u» | 1,0 |
  | «x z q» | 0,0 |
  | «– · /» | 1,0 |
  | «» (vacío) | `None` |
  | «El proponente» con `tabla_sin_estructura` | 0,5 |

- **Dónde se calcula.** La etapa `lectura` la calcula por página a partir del texto de sus bloques (los de tipo
  `marca_agua`, si existen, no cuentan) y la añade a `ResumenLectura` (`calidades: tuple[float | None, ...]`). `cerrar`
  la guarda con la lectura (columna JSON en `lecturas`). La marca se deriva al leer con el umbral vigente, no se
  guarda: cambiar el umbral cambia la marca sin releer.
- **Herencia.** La extracción marca `lectura_deficiente` en cada requisito cuya página es deficiente al extraer. La
  etapa `validacion` de un requisito con la marca no llama al modelo: deja `pendiente_revision` con el motivo
  `lectura_deficiente`.
- **Sin OCR.** Una página que requiere OCR tiene calidad `null` mientras espera el OCR o si no hay motor; no hace el
  documento deficiente por sí sola. Si después del OCR (S2-04) sigue sin palabras, su calidad es 0 y lleva la marca
  (S2-plan §4.4): esa regla la aplica S2-04, que es quien sabe que el OCR se intentó.

## Respuestas de la lectura en frío (DoR, 19-dic)

Mandan sobre lo anterior de este archivo. Numeradas como las preguntas del lector.

1. El Contact set añade `backend/tests/integracion/**`.
2. La constante pasa a `TEXTO_CALIDAD_MEDIA`: con el pie de `pliego_sint`, su página da una calidad entre 0,80 y 0,90,
   y la prueba lo afirma antes de usarla. Los `(cid:N)` se escriben como literal con Helvetica: pdfplumber devuelve
   ese texto y la heurística mide el texto, así que vale para `paginas_degradadas`.
3. Manda este design: un signo suelto es neutro y `calidad_unidad` devuelve `float | None`. S2-plan §4.4 se alinea.
4. La regla 1 no distingue mayúsculas.
5. `es_deficiente` es estricto: `calidad < umbral`.
6. `lectores/` no cambia: sale del Contact set. HITL-4 se mantiene por `prompts/umbrales.yaml` e `ia/umbrales.py`.
7. `Requisito.lectura_deficiente` refleja el umbral del momento de la extracción; si el umbral cambia, se recalcula al
   reextraer (S2-08b). Es lo buscado: la decisión de revisión se tomó con ese dato. Las empresas no lo ven.
8. «Cambiar el umbral» lee el documento una sola vez, cambia `contenedor.umbrales` y repite el `GET`; la spec se
   reescribe así.
9. `calidades` incluye las páginas que requieren OCR, con `calidad: null`.
10. La fila `S2-04c-calidad` está corregida en el PR de planning: espera solo al final de la `lectura`, y
    `FIJACION DE INDICADORES.pdf` entra desde S2-04 (antes sus páginas salen con calidad nula).
