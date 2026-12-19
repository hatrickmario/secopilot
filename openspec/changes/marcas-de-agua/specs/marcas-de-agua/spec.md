# Marcas de agua en diagonal

## ADDED Requirements

### Requirement: Texto en diagonal separado

La lectura de un PDF SHALL separar el texto en diagonal del resto de la página: sus letras no aparecen en las líneas
ni en las celdas, y el texto en diagonal se conserva en bloques propios de tipo `marca_agua` (FR-05).

#### Scenario: Marca sobre texto

- **WHEN** se lee un PDF sintético con la marca «SINT-BORRADOR» a 45 grados cruzando tres líneas de texto
- **THEN** las tres líneas son idénticas a las del mismo PDF sin marca y hay un bloque `marca_agua` con
  «SINT-BORRADOR»

#### Scenario: Marca sobre una tabla

- **WHEN** se lee un PDF sintético con la marca «SINT-COPIA» a 45 grados cruzando una tabla con bordes
- **THEN** cada fila de la tabla es idéntica a la del mismo PDF sin marca

#### Scenario: Marca a otros ángulos

- **WHEN** se leen PDF sintéticos con la marca a 30, 60 y −45 grados sobre texto
- **THEN** en los tres las líneas son idénticas a las del PDF sin marca

#### Scenario: Página sin texto en diagonal

- **WHEN** se lee un PDF sintético sin texto en diagonal
- **THEN** sus bloques son idénticos, en texto, tipo, caja y orden, a los que daba el lector antes de este cambio

#### Scenario: Texto apenas inclinado

- **WHEN** se lee un PDF sintético cuyo texto está inclinado 2 grados, como un escaneo torcido
- **THEN** no hay bloques `marca_agua` y todos sus bloques son de tipo `texto`

### Requirement: La marca no llega al modelo

La extracción SHALL omitir los bloques `marca_agua` de lo que envía al modelo y de la verificación de citas, y la
indexación del repositorio no los indexa.

#### Scenario: Extracción de una página con marca

- **WHEN** se extraen los requisitos de una página con marca usando `ClienteSimulado`
- **THEN** la petición al modelo no contiene el texto de la marca y las citas de las líneas que cruzaba se verifican
