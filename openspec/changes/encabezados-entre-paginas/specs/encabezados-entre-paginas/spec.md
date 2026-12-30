# Encabezados de tabla entre páginas

## ADDED Requirements

### Requirement: Encabezado de una tabla que continúa

Una tabla SHALL llevar el encabezado de la página anterior solo si es su continuación, y una fila cortada por el salto de
página SHALL conservar los rótulos de sus columnas en las dos páginas (FR-05).

#### Scenario: Encabezado solo al final de la página

- **WHEN** una página acaba en una tabla con solo la fila de rótulos y la siguiente empieza con sus filas
- **THEN** cada fila de la segunda página lleva los pares con esos rótulos y la fila de rótulos es un bloque `encabezado` de la primera

#### Scenario: Tabla independiente en la página siguiente

- **WHEN** una página empieza con una tabla del mismo número de columnas que la última de la anterior, pero con un texto antes o con otras columnas
- **THEN** ninguna de sus filas lleva los rótulos de la tabla anterior

#### Scenario: Fila cortada por el salto de página

- **WHEN** una fila con textos largos empieza en una página y termina en la siguiente
- **THEN** cada parte es un bloque `fila_tabla` de su página con los rótulos de sus columnas, y entre las dos está todo el texto de la fila

### Requirement: Título y rótulos

El título de una tabla SHALL quedar aparte de los rótulos de sus columnas, y cada valor SHALL llevar el rótulo de su
columna (FR-05).

#### Scenario: Título en una celda combinada

- **WHEN** se lee una tabla cuya primera fila es una celda que abarca todas las columnas y cuya segunda fila son los rótulos
- **THEN** el título es un bloque `encabezado` propio con el localizador de título y los pares de cada fila llevan solo los rótulos

#### Scenario: Fila de total con celdas combinadas

- **WHEN** se lee esa tabla con una última fila en la que el texto del total abarca todas las columnas menos la del importe
- **THEN** la fila lleva el importe con el rótulo de su columna y el texto del total una sola vez

#### Scenario: Líneas verticales que no coinciden

- **WHEN** se lee una tabla cuyas líneas verticales están desplazadas entre la fila de rótulos y las de datos
- **THEN** cada valor lleva el rótulo que tiene encima y ningún registro tiene celdas vacías de más
