# Design: fondos-y-texto-superpuesto

## Context

FR-05, FR-07 y ADR-005 §21 (solo tablas con bordes en texto nativo). Parte de `normalizar-tablas`. `AJUSTES_TABLA` usa la
estrategia `lines`, y pdfplumber toma también como bordes los cuatro lados de cada rectángulo relleno, aunque no se vea.

## Public interface

- `lectores.pdf.leer_pdf(contenido: bytes) -> Lectura` no cambia de firma. Los localizadores y los tipos de bloque son los
  de `normalizar-tablas`; lo que deja de ser tabla sale como bloques `texto` con el localizador `p. N` y no cuenta en la
  numeración de las tablas de la página.
- **Fábricas** (`backend/tests/fabricas/pdf.py`): `texto_con_fondo_sint(variante: VarianteFondo) -> bytes`, con
  `VarianteFondo` en `parrafo`, `celda_de_varios_renglones`, `celdas_de_color`, `lineas_de_relleno`, `recuadro`,
  `numero_encima`, `cifra_repetida`, `caracter_blanco` y `filas_alternas`. Las escribe el
  dev; el tester dice en su informe qué necesita.

## Decisions

- **Relleno invisible.** Un rectángulo con relleno blanco (en gris, RGB o CMYK), sin trazo y con los dos lados de 2 pt o
  más no aporta bordes. Los demás sí: con trazo, de color, o finos (muchas tablas se dibujan con rectángulos de menos de
  2 pt en lugar de líneas). Se filtra antes de `find_tables`, también en `paginas_con_tabla_girada`.
- **Recuadro de texto.** Si en una tabla del PDF ninguna fila tiene más de una celda con texto, no es una tabla: sus
  líneas salen como `texto`, como si no hubiera bordes. Cubre los fondos de color y los avisos en un recuadro. Excepción:
  la primera tabla de una página que hereda un encabezado sigue siendo tabla, porque puede ser el final de otra. No se
  aplica a las tablas del OCR, que ya vienen reconocidas.
- **Por qué dos reglas.** La primera arregla también las filas reales partidas por renglones, que la segunda no ve. La
  segunda no depende del color del fondo.
- **Texto superpuesto.** Un trazo son los caracteres seguidos en el PDF con la misma fuente, tamaño y línea de base
  (0,5 pt). Si dos trazos de una línea se pisan (dos caracteres comparten más de un tercio del ancho del más estrecho),
  no se intercalan: cada uno se lee entero, en el orden de su primer carácter y separados por un espacio. Sin caracteres
  pisados, la lectura es la de hoy.
- **Carácter repetido.** El mismo carácter dibujado otra vez encima (más de dos tercios del ancho y misma línea) sale una
  sola vez, y un carácter blanco pisado por otro visible no sale.
- **Lo que no se hace.** No se corrigen cifras por su formato: el lector no adivina un importe.

## Diagnóstico previo

Las causas están reproducidas con PDF sintéticos, no confirmadas en el pliego. MJ lanza en su Mac
`diagnostico_tablas.py`, que informa de rellenos, bordes y posiciones con las letras y las cifras enmascaradas. Si
contradice una decisión de arriba, se corrige este design (HITL-3) antes de lanzar al tester.

El script está en los archivos del proyecto (`diagnostico-tablas/diagnostico_tablas.py`), no en el repo: se usa una vez.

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
