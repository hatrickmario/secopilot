# Calidad de lectura por página

## ADDED Requirements

### Requirement: Calidad de 0 a 1 por página

La lectura SHALL dar a cada página con texto una calidad entre 0 y 1, calculada con la misma regla para el texto
nativo y el OCR, y la API SHALL devolver la calidad de cada página y la del documento, que es la de su peor página
(FR-05).

#### Scenario: Página nativa limpia

- **WHEN** termina la lectura de un PDF sintético con texto nativo limpio
- **THEN** cada página tiene una calidad de al menos 0,95, ninguna lleva la marca y la calidad del documento es la de
  su peor página

#### Scenario: Página degradada

- **WHEN** termina la lectura de un PDF sintético de dos páginas cuya segunda página tiene glifos `(cid:…)` o
  caracteres de sustitución en la mayoría de sus palabras
- **THEN** la segunda página tiene una calidad por debajo del umbral y aparece en `paginas_lectura_deficiente`, la
  primera no, y la calidad del documento es la de la segunda

#### Scenario: Página que requiere OCR

- **WHEN** termina la lectura de un PDF con una página sin capa de texto y sin motor de OCR
- **THEN** esa página no tiene calidad y no cuenta para la calidad del documento

#### Scenario: Mismo resultado en el repositorio de la empresa

- **WHEN** `SINT-A` carga en su repositorio el mismo PDF de dos páginas con la segunda degradada
- **THEN** sus páginas tienen la misma calidad y la misma marca que en la licitación

### Requirement: Umbral configurable

El umbral de «Lectura deficiente» SHALL leerse de `calidad_lectura_umbral` en `prompts/umbrales.yaml`.

#### Scenario: Cambiar el umbral

- **WHEN** se lee una vez una página con calidad entre 0,80 y 0,90 y se consulta el documento con el umbral en 0,80 y,
  sin releerlo, con el umbral en 0,90
- **THEN** con 0,80 no lleva la marca y con 0,90 sí, sin cambiar el código

### Requirement: Las propuestas heredan la marca

Una propuesta extraída de una página con «Lectura deficiente» SHALL llevar `lectura_deficiente: true` y quedar
`pendiente_revision` con el motivo `lectura_deficiente`, aunque el agente validador la hubiera respaldado (FR-05,
FR-30).

#### Scenario: Propuesta de una página deficiente

- **WHEN** se extrae un requisito de la página degradada con `ClienteSimulado` y se drena la cola
- **THEN** el requisito lleva `lectura_deficiente: true`, queda `pendiente_revision` con el motivo
  `lectura_deficiente` y no se pidió validación al modelo

#### Scenario: Propuesta de una página limpia

- **WHEN** se extrae un requisito de una página limpia del mismo documento
- **THEN** lleva `lectura_deficiente: false` y pasa por la validación como hasta ahora
