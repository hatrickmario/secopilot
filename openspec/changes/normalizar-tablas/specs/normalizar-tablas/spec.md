# Normalizar tablas

## ADDED Requirements

### Requirement: Estructura de la tabla

La lectura SHALL guardar cada tabla, de texto nativo o de OCR, con su estructura: cada fila es un bloque y cada celda
conserva el encabezado de su columna y la fila a la que pertenece (FR-05).

#### Scenario: Pares encabezado y valor

- **WHEN** se lee un PDF sintético con una tabla de indicadores con encabezado arriba
- **THEN** cada fila es un bloque `fila_tabla` cuyo `texto_extraccion` son los pares `encabezado: valor` de sus celdas,
  con el localizador de la tabla

#### Scenario: Tabla leída por OCR

- **WHEN** el motor de OCR determinista devuelve en HTML una tabla de 3 filas de 8 celdas con su encabezado
- **THEN** cada fila es un bloque `fila_tabla` con los pares `encabezado: valor` de sus 8 celdas

#### Scenario: Columnas vacías

- **WHEN** se lee una tabla con una columna vacía en todas sus filas
- **THEN** esa columna no aparece en ningún bloque

#### Scenario: Encabezado partido

- **WHEN** se lee una tabla cuyo encabezado ocupa dos líneas o dos celdas
- **THEN** el encabezado se une en uno solo en los pares de cada fila

#### Scenario: Encabezado en otra posición

- **WHEN** se leen tablas con el encabezado abajo, a la izquierda y a la derecha
- **THEN** en las tres cada registro queda en un bloque con los pares de su encabezado

#### Scenario: Tabla que continúa en la página siguiente

- **WHEN** se lee una tabla que sigue en la página siguiente con las mismas columnas y sin encabezado
- **THEN** las filas de la segunda página llevan los pares con el encabezado de la primera

#### Scenario: Número de fila junto a una celda

- **WHEN** se lee una tabla cuya primera columna es el número de fila
- **THEN** el número de fila y el texto de la celda de al lado no se mezclan

### Requirement: Tablas giradas

Una tabla entera girada en una hoja sin `/Rotate` SHALL quedar con un registro por fila, y una tabla que solo lleva
las celdas en vertical SHALL seguir como está.

#### Scenario: Tabla girada sin marca de giro

- **WHEN** se lee una página sin `/Rotate` cuya tabla y todo su texto están girados 90 grados
- **THEN** cada registro de la tabla queda en un bloque

#### Scenario: Celdas en vertical

- **WHEN** se lee una tabla derecha cuyas celdas llevan el texto en vertical
- **THEN** sus filas son las mismas que antes de este cambio

### Requirement: Estructura no reconocida

Una tabla cuya estructura no se recupera SHALL no adivinarse: la página SHALL llevar la marca «Lectura deficiente»
(FR-05).

#### Scenario: Tabla sin estructura

- **WHEN** el motor de OCR devuelve una tabla cuyas filas no tienen un número de columnas coherente
- **THEN** sus filas se guardan como bloques `texto` sin pares y la página lleva la marca «Lectura deficiente»

### Requirement: La cita sigue siendo literal

La extracción SHALL enviar al modelo los pares `encabezado: valor`. SHALL verificar la cita contra el texto literal de
las celdas y, si no aparece, contra los pares enviados. El requisito SHALL guardar siempre texto literal del documento,
sin los encabezados añadidos (FR-07).

#### Scenario: Cita de una fila de tabla

- **WHEN** se extrae con `ClienteSimulado` un requisito cuya cita copia el valor de una celda
- **THEN** la petición al modelo contiene los pares de la fila y la cita se verifica contra el texto literal

#### Scenario: Cita con la etiqueta del encabezado

- **WHEN** el modelo devuelve una cita que copia uno o varios pares `encabezado: valor` completos de una fila enviada
- **THEN** la cita se verifica y el requisito guarda el texto literal de la fila entera, sin los encabezados, con su
  localizador

#### Scenario: Cita con un encabezado que no es el de la celda

- **WHEN** el modelo devuelve una cita con un par `encabezado: valor` que no estaba en la petición
- **THEN** la cita no se verifica y la propuesta se descarta
