# Design: fondos-y-texto-superpuesto

## Context

FR-05, FR-07 y ADR-005 §21 (solo tablas con bordes en texto nativo). Parte de `normalizar-tablas`. `AJUSTES_TABLA` usa la
estrategia `lines`, y pdfplumber toma también como bordes los cuatro lados de cada rectángulo relleno, aunque no se vea.

## Public interface

- `lectores.pdf.leer_pdf(contenido: bytes) -> Lectura` no cambia de firma. Los localizadores y los tipos de bloque son los
  de `normalizar-tablas`; lo que deja de ser tabla sale como bloques `texto` con el localizador `p. N` y no cuenta en la
  numeración de las tablas de la página.
- **Fábricas** (`backend/tests/fabricas/pdf.py`): `texto_con_fondo_sint(variante: VarianteFondo) -> bytes`, con
  `VarianteFondo` en `parrafo`, `celda_de_varios_renglones`, `fondo_gris_por_renglon`, `celdas_de_color`, `lineas_de_relleno`, `recuadro`,
  `numero_encima`, `cifra_repetida`, `caracter_blanco` y `filas_alternas`. Las escribe el
  dev; el tester dice en su informe qué necesita.

## Decisions

- **Bordes que cuentan.** Se decide antes de `find_tables`, también en `paginas_con_tabla_girada`. «Ancho» es un rectángulo
  con relleno, sin trazo y con los dos lados de 2 pt o más; «blanco» vale en gris, RGB o CMYK.
  1. Primero se buscan las tablas solo con los bordes dibujados: líneas, rectángulos con trazo y rectángulos finos (menos de
     2 pt) que no son blancos. Cuentan las que tienen más de una celda.
  2. Dentro de una de esas tablas (1 pt de holgura) ningún relleno ancho aporta bordes, sea blanco o de color, ni tampoco un
     fino blanco: es el fondo de una celda o de un renglón.
  3. Fuera de ellas, un relleno ancho de color sí aporta bordes, y uno blanco no, salvo el de una tabla cebreada (respuesta 6).
- **Recuadro de texto.** Si en una tabla del PDF ninguna fila tiene más de una celda con texto, no es una tabla: sus
  líneas salen como `texto`, como si no hubiera bordes. Cubre los fondos de color y los avisos en un recuadro. Excepción:
  la primera tabla de una página que hereda un encabezado sigue siendo tabla, porque puede ser el final de otra. No se
  aplica a las tablas del OCR, que ya vienen reconocidas.
- **Por qué dos reglas.** La primera arregla también las filas reales partidas por renglones, que la segunda no ve. La
  segunda cubre un subrayado suelto entre párrafos y los fondos de color.
- **Texto superpuesto.** Un trazo son los caracteres seguidos en el PDF con la misma fuente, tamaño y línea de base
  (0,5 pt). Si dos trazos de una línea se pisan (dos caracteres comparten más de un tercio del ancho del más estrecho),
  no se intercalan: cada uno se lee entero, en el orden de su primer carácter y separados por un espacio. Sin caracteres
  pisados, la lectura es la de hoy.
- **Carácter repetido.** El mismo carácter dibujado otra vez encima (más de dos tercios del ancho y misma línea) sale una
  sola vez, y un carácter blanco pisado por otro visible no sale.
- **Lo que no se hace.** No se corrigen cifras por su formato: el lector no adivina un importe.

## Diagnóstico previo

MJ lanzó `diagnostico_tablas.py` sobre el pliego de la demo el 30-dic (14 páginas, 48 tablas, sin texto del documento).

- **Párrafos: confirmado.** Las ocho tablas falsas que marcó MJ son rellenos blancos anchos, uno por renglón. Dos páginas
  añaden un solo rectángulo fino (en la p. 25 parece el subrayado de un enlace).
- **Filas partidas: confirmado, y corrige la primera decisión.** Los bordes reales son rectángulos finos. Dentro de las
  celdas hay un relleno por renglón que no siempre es blanco: gris en la última columna de la p. 29 y en los rótulos de las
  p. 4 y 28. Quitar solo los blancos dejaba esas filas partidas, columnas dobles a 5 o 6 pt y tablas falsas anidadas. La
  regla nueva está probada con PDF sintéticos que reproducen los tres efectos.
- **Número encima: confirmado en la p. 35.** El número va en negrita sobre el texto, en la misma línea y con otra fuente.
- **Importe de la p. 4: sin causa todavía.** En esa tabla no hay caracteres pisados, así que «Carácter repetido» y «Carácter
  blanco» no lo explican. MJ lanza una segunda medición, solo de esa celda, antes del tester. Si no los confirma, se quitan
  esas dos reglas y sus escenarios.

## Respuestas de la lectura en frío (DoR, 29-dic)

Mandan sobre lo anterior de este archivo.

1. **Cuándo empieza un trazo.** Al cambiar la fuente, el tamaño o la línea de base, y también cuando la `x0` de un carácter
   retrocede respecto al anterior. Así se separa un número dibujado después del texto, en su misma línea.
2. **Orden y línea.** Los trazos pisados se ordenan por su `x0`, y a igualdad, por su orden en el PDF. Son de una misma
   línea si su `top` dista 3 pt o menos. Los espacios no cuentan como pisados. La regla vale en las celdas y fuera de
   las tablas, con los caracteres ya girados.
3. **Carácter blanco.** Un carácter blanco pisado por otro visible no sale, salvo que detrás tenga un relleno de color
   (un rótulo blanco sobre fondo oscuro es visible). Tiene su escenario.
4. **Giro.** `_giro_de_tabla` se calcula con todas las tablas halladas y los recuadros se descartan después. Las líneas
   de un recuadro descartado salen de `_bloques_de_texto`, como el resto del texto. Una celda combinada cuenta como una.
5. **Herencia.** Un recuadro de texto no hereda ni deja encabezado: rompe la continuación entre las tablas que separa.
   Uno sin texto sigue sin contar, como hoy.
6. **Tabla cebreada.** Un relleno blanco se conserva como borde si sus dos lados verticales coinciden (1 pt) con los de
   un relleno de color de la página. Así no se pierden las filas blancas de una tabla con filas alternas sin líneas.
7. **Tabla de una columna.** Una tabla real de una sola columna, o un formulario con la segunda columna vacía, pasa a
   leerse como texto. Se acepta: no se pierde texto ni la cita, solo el localizador de fila. El PR lo cuenta en la
   evaluación local.
