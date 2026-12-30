## 1. Tareas

- [x] 1.1 Antes del rojo: MJ lanzó `diagnostico_tablas.py` sobre el pliego (30-dic) y el `design.md` se corrigió con él
- [x] 1.1b Segunda medición, de la celda del importe de la p. 4 (30-dic): el cero de más está en el PDF
- [x] 1.2 `lectores/pdf.py`: solo los bordes que cuentan al buscar tablas
- [x] 1.3 `lectores/pdf.py`: un recuadro sin más de una celda con texto por fila se lee como texto
- [x] 1.4 `lectores/pdf.py`: texto superpuesto por trazos
- [x] 1.5 Fábrica `texto_con_fondo_sint`
- [ ] 1.6 PR con `## Evaluación local`: `S1-06-extraccion` frente a la medición del 29-dic (propuestas, % de citas
  verificadas y número de tablas), y las páginas 4, 12, 14 a 17, 25, 29 y 32 revisadas a mano

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_fondos_y_texto_superpuesto.py`, con `@pytest.mark.fr("FR-05")` (las de texto
superpuesto, además, `fr("FR-07")`) y `@pytest.mark.scenario`. Todos los PDF son sintéticos.

- `fondos-y-texto-superpuesto:parrafo-con-fondo-invisible`
- `fondos-y-texto-superpuesto:celda-de-varios-renglones-con-fondo-invisible`
- `fondos-y-texto-superpuesto:tabla-con-bordes-y-fondos-de-color-por-renglon`
- `fondos-y-texto-superpuesto:tabla-dibujada-con-rellenos`
- `fondos-y-texto-superpuesto:filas-alternas-sin-lineas`
- `fondos-y-texto-superpuesto:recuadro-de-texto`
- `fondos-y-texto-superpuesto:numero-de-fila-encima-de-una-celda`

Unitarias (dev): subrayado suelto entre párrafos; blanco en gris, RGB y CMYK; relleno blanco con trazo; lado justo por debajo y por encima de 2 pt; trazos
que se rozan sin pisarse (una letra con cursiva o `kerning` no se separa); el mismo carácter dos veces seguidas en una
palabra (`carro`, `1.000`) no se pierde. Las pruebas de `leer-pdf`, `marcas-de-agua` y `normalizar-tablas` siguen en verde.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/tests/fabricas/**`
- `backend/tests/unitarias/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

none

## Desviaciones

Sin cambios en `## Public interface`. Precisiones y diferencias con `design.md` (protegido), casi todas del Gate 2:

- **Roce entre trazos:** no está encima el que empieza dentro del último carácter de otro y sigue más allá. Sin esta
  excepción, el texto apretado con cambios de fuente salía desordenado sin tener nada superpuesto.
- **Tildes sueltas** (´ ` ˜ ¨ ^ y combinantes): no cuentan como pisadas; dibujadas aparte, desordenaban la línea.
- **Texto contiguo:** los trazos que continúan uno a otro son un mismo texto, y los textos pisados se ordenan por su
  `x0` (respuesta 2). Así el de encima no parte una palabra escrita con dos fuentes.
- **Tintas planas:** si la página o sus formularios declaran un `Separation` o `DeviceN` de un componente, un valor
  único de 1,0 no es blanco: ahí es la tinta completa, y pdfplumber no dice el espacio de color de cada rectángulo.
- **Ancho de un relleno de color:** desde 5 pt, no 2 (el blanco sigue en 2). Word dibuja bordes de 2,25 pt como relleno.
- **Tabla cebreada dentro de una dibujada:** un relleno de color de lado a lado de la tabla, con texto en más de una
  columna, sí es un borde. Sin esto, con marco y verticales pero sin horizontales, se fundían todas las filas.
- **Marcos:** una tabla dibujada sin texto en dos celdas de ninguna fila no anula los rellenos de dentro, y un marco que
  encierra otra tabla no corta la herencia de encabezado (no separa nada).
- **Fino blanco fuera de las tablas dibujadas** (el diseño no lo decía): solo cuenta si toca un relleno de color.
- **Blanco dentro de un color:** un relleno blanco ancho que cae dentro de uno de color también se ve y es un borde.
- **Tabla cebreada:** los rellenos de color con los que se compara un blanco son los de fuera de las tablas dibujadas.
- **Recuadro de una sola celda:** pdfplumber nunca lo tuvo por tabla, así que sigue como estaba y no corta la herencia.
- **Prueba unitaria de `leer-pdf`:** `test_en_una_pagina_girada_cada_etiqueta_sigue_junto_a_su_valor` usaba una tabla con
  texto en una sola celda, que ahora es un recuadro; lleva texto en las dos.

Límites conocidos:

- Una cebra pintada celda a celda (no de lado a lado) dentro de un marco sin horizontales sigue fundiendo las filas.
- Una tabla de celdas de color dentro de una celda de una tabla dibujada no se reconoce; su texto queda en esa celda.
- Un número de varias cifras dibujado sobre una tira de espacios sale partido, como antes: los espacios no cuentan como
  pisados.
- En una página con tintas planas, un relleno blanco en gris (1,0) se toma por tinta.
- Un texto dibujado sobre la mitad derecha del último carácter de otro, y que sigue más allá, se toma por un roce y se
  lee intercalado, como antes.
