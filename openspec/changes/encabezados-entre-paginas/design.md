# Design: encabezados-entre-paginas

## Context

FR-05 y ADR-005 §21. Parte de `normalizar-tablas` (regla «Continuación») y de `fondos-y-texto-superpuesto`, que quita los
bordes falsos: sin ella, las columnas de una tabla que sigue en otra página no coinciden.

## Public interface

- `lectores.pdf.leer_pdf(contenido: bytes) -> Lectura` no cambia de firma. `Celda.abarca` y `TablaNormalizada.titulo`
  llevan valor por defecto.
- Localizador nuevo: `p. N, tabla T, título`, en un bloque `encabezado` que va antes del de los rótulos. `GET
  …/documentos/{d}/bloques` lo devuelve como cualquier otro.
- **Fábricas** (`backend/tests/fabricas/pdf.py`): `tabla_entre_paginas_sint(variante: VarianteEntrePaginas) -> bytes`, con
  `VarianteEntrePaginas` en `encabezado_al_final`, `tabla_independiente`, `fila_cortada`, `titulo_combinado`,
  `fila_total` y `columnas_desplazadas`. Las escribe el dev; el tester dice en su informe qué necesita.

## Decisions

- **Cuándo una tabla continúa.** Es la primera de su página, la de la página inmediatamente anterior era la última, y:
  - entre las dos no hay texto, sin contar las líneas que se repiten en las dos páginas en la misma posición (cabeceras
    y pies, comparados sin sus cifras);
  - sus bordes izquierdo y derecho coinciden (3 pt), y también las verticales de sus columnas con texto.
  Si no, es independiente y se le aplican las reglas de una tabla nueva. Sustituye a «mismo número de columnas»; la
  herencia en el OCR, que no da posiciones de columna, sigue como está.
- **Encabezado al final.** Si la última tabla de una página tiene una sola fila, con dos celdas o más, todas con un
  texto que no es un número, y la primera de la siguiente la continúa, esa fila es su encabezado: sale como bloque
  `encabezado` en su página y las filas de la siguiente llevan sus rótulos.
- **Fila cortada.** No se une: cada parte se queda en su página, con su literal y su caja. La parte de la segunda página
  lleva los rótulos heredados. Una primera fila de una continuación nunca se toma por encabezado sin marca.
- **Título.** Una primera fila con una sola celda que abarca todas las columnas con texto, seguida de una fila de rótulos
  con dos celdas distintas o más, es el título. No entra en los pares. Una celda que abarca solo parte de las columnas
  sigue siendo un encabezado partido. Vale también para `colspan` en el OCR.
- **Fila TOTAL.** Una celda combinada en una fila de datos sigue en su primera columna, sin repetirse. El importe lleva
  el rótulo de su columna: `NUMERO RUBRO: TOTAL… | VALOR: …`. Que el texto «TOTAL» lleve el rótulo de la primera columna
  se acepta: quitarlo exigiría adivinar qué filas son totales.
- **Columnas desplazadas.** Cada celda de datos toma el rótulo de la celda de encabezado con la que comparte más ancho.
  Las columnas que solo existen por un desfase de líneas se unen y no dejan celdas vacías.

## Diagnóstico previo

El mismo de `fondos-y-texto-superpuesto` (30-dic):

- **P. 25 a 26:** la tabla del final tiene una fila y las mismas columnas y bordes que la de la página siguiente. Encaja con
  «Encabezado al final».
- **P. 29 a 30:** coinciden todas las verticales, salvo dos que salen de un relleno gris y desaparecen con EBI-159.
- **P. 27 a 28:** la segunda tiene una vertical más, así que no hereda. Se acepta: falta el rótulo, pero no sale uno falso.
- **Columnas por desfase:** las que se ven en el pliego distan 5 o 6 pt y salen de los rellenos, que ya quita EBI-159. La regla
  de la respuesta 10 queda para otros documentos, con 6 pt en lugar de 15, para no unir columnas estrechas reales.

## Respuestas de la lectura en frío (DoR, 29-dic)

Mandan sobre lo anterior de este archivo.

1. **Encabezado al final.** No se aplica a una tabla que ya continúa a la de la página anterior: su única fila puede ser
   el final de esa tabla. El número de filas se cuenta después de apartar el título.
2. **Celda combinada.** `lectores.tablas.Celda` añade `abarca: int = 1`, las columnas que ocupa la celda, y las posiciones
   repetidas llevan el mismo valor. Dos celdas distintas con el mismo texto («SI | SI») no son un título.
3. **Título sin rótulos reconocibles.** Si la segunda fila no cumple las reglas de encabezado de `normalizar-tablas`, no
   se aparta ningún título: la tabla queda como hoy.
4. **`TablaNormalizada`** añade `titulo: str = ""`. El título se aparta antes de comparar con el encabezado heredado, para
   que una continuación que repite título y rótulos no los deje como datos.
5. **Geometría.** `Unidad.encabezado_final` sigue siendo la tupla de rótulos, que usa el OCR. La posición de las columnas,
   las líneas repetidas y la señal «había una tabla al final», aunque no tuviera encabezado, van en un campo nuevo de
   `Unidad`, y a `_leer_pagina` le llegan dentro de `previo`: su firma no gana argumentos.
6. **La primera de su página** es la primera con texto. Un recuadro vacío no cuenta, ni las marcas de agua, ni una tabla
   que se repite igual en las dos páginas (una cabecera dibujada como tabla).
7. **Líneas repetidas.** Misma posición a 3 pt y mismo texto sin cifras.
8. **Nota al pie o cabeceras alternas.** El texto que queda en el 10 % superior o inferior de la página no cuenta como
   texto en medio si todas las verticales de las dos tablas coinciden a 3 pt. Cualquier otro texto en medio impide
   heredar: una fila sin rótulo es mejor que una con un rótulo falso.
9. **Combinada frente a «más ancho en común».** La regla del ancho es para celdas que no están combinadas. Una combinada
   en una fila de datos lleva el rótulo de su primera columna.
10. **Columnas por desfase.** Dos verticales a 6 pt o menos se unen si entre ellas ninguna fila tiene texto.
11. **Índice.** El localizador `, título` cuenta como de tabla en `dominio/fragmentos.py`, igual que `, encabezado`.
