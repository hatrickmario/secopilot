# Fondos y texto superpuesto

## ADDED Requirements

### Requirement: Solo los bordes visibles forman una tabla

La lectura de un PDF con texto nativo SHALL formar tablas solo con bordes visibles, y SHALL leer como texto un recuadro
en el que ninguna fila tiene más de una celda con texto (FR-05).

#### Scenario: Párrafo con fondo invisible

- **WHEN** se lee un subtítulo y un párrafo con un relleno blanco sin trazo detrás de cada renglón
- **THEN** cada renglón es un bloque `texto` y la página no tiene ningún bloque `encabezado` ni `fila_tabla`

#### Scenario: Celda de varios renglones con fondo invisible

- **WHEN** se lee una tabla con bordes en la que una celda de tres renglones lleva ese relleno detrás de cada uno, a todo
  el ancho de la celda
- **THEN** cada fila de la tabla es un solo bloque `fila_tabla`, con el texto completo de la celda y sus pares

#### Scenario: Tabla con bordes y fondos de color por renglón

- **WHEN** se lee una tabla con bordes finos cuyos rótulos y cuya última columna llevan un relleno gris detrás de cada renglón
- **THEN** la página tiene una sola tabla, sin columnas vacías añadidas, con un bloque `fila_tabla` por fila

#### Scenario: Tabla dibujada con rellenos

- **WHEN** se leen una tabla cuyas celdas son rellenos de color sin líneas y otra cuyos bordes son rellenos de menos de 2 puntos
- **THEN** las dos se leen como tablas, con su encabezado y un bloque `fila_tabla` por fila

#### Scenario: Filas alternas sin líneas

- **WHEN** se lee una tabla sin líneas cuyas filas son rellenos grises y blancos alternos
- **THEN** todas sus filas quedan en una sola tabla, con su encabezado

#### Scenario: Recuadro de texto

- **WHEN** se lee un aviso de varios renglones dentro de un recuadro con bordes visibles, sin más de una celda con texto por fila
- **THEN** sus renglones son bloques `texto` y las tablas de la página se numeran sin contarlo

### Requirement: Texto superpuesto

Dos textos dibujados uno encima de otro SHALL leerse enteros, sin intercalar sus caracteres, y un carácter repetido sobre
sí mismo SHALL leerse una sola vez (FR-05, FR-07).

#### Scenario: Número de fila encima de una celda

- **WHEN** se lee una celda en la que un número de fila está dibujado encima del texto
- **THEN** el bloque contiene el texto completo de la celda y el número, sin mezclar sus caracteres

#### Scenario: Cifra repetida encima

- **WHEN** se lee un importe en el que una cifra está dibujada otra vez sobre sí misma
- **THEN** el bloque contiene el importe con cada cifra una sola vez

#### Scenario: Carácter invisible

- **WHEN** se lee un importe con una cifra blanca, sin fondo de color, pisada por una cifra visible
- **THEN** el bloque contiene solo las cifras visibles
