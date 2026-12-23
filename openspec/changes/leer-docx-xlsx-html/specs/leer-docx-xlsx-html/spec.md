# Leer DOCX, XLSX y la página HTML del proceso

## ADDED Requirements

### Requirement: DOCX con su localizador

La lectura de un DOCX SHALL producir un bloque por párrafo, por fila de tabla y por nota al pie, cada uno con su
localizador de FR-05, y SHALL agruparlos en unidades de extracción (FR-05).

#### Scenario: Párrafos, filas y notas

- **WHEN** termina la lectura de un DOCX sintético con párrafos, una tabla con celdas combinadas y notas al pie
- **THEN** cada párrafo, cada fila y cada nota es un bloque con su localizador (`párrafo N`, `tabla T, fila F` o
  `nota N`), y una celda combinada aparece una sola vez en su fila

#### Scenario: Fragmentos de DOCX con su localizador

- **WHEN** se buscan 3 fragmentos fijados de cada clase (párrafo, fila y nota) entre los bloques del DOCX
- **THEN** cada fragmento aparece en un bloque con el localizador donde se escribió

### Requirement: XLSX con hoja y coordenada

La lectura de un XLSX SHALL producir un bloque por celda con contenido, con su hoja y su coordenada, y SHALL registrar
una fórmula sin valor calculado como tal (FR-05).

#### Scenario: Celdas con hoja y coordenada

- **WHEN** termina la lectura de un XLSX sintético con dos hojas
- **THEN** cada celda con contenido es un bloque con el localizador `<hoja>!<coordenada>` y 3 valores fijados se
  recuperan con su localizador correcto

#### Scenario: Fórmula sin valor calculado

- **WHEN** el XLSX tiene una celda con una fórmula sin valor calculado guardado
- **THEN** esa celda es un bloque `formula_sin_valor` cuyo texto es la fórmula

### Requirement: Página HTML del proceso

La lectura de la página HTML del proceso SHALL extraer cada pregunta del cuestionario con su numeral, su texto y su
sección (FR-02, FR-05).

#### Scenario: Preguntas del cuestionario

- **WHEN** termina la lectura de una página HTML sintética con la estructura de la página de un proceso
- **THEN** cada pregunta es un bloque `pregunta` con el localizador `pregunta <numeral>`, su texto y, en `seccion`, el
  encabezado de la sección a la que pertenece, y 3 preguntas fijadas se recuperan con su localizador correcto

### Requirement: Ningún bloque sin localizador

Todo bloque de cualquier formato SHALL tener localizador, y la calidad de lectura de DOCX, XLSX y HTML SHALL ser 1
(FR-05).

#### Scenario: Localizador y calidad en los tres formatos

- **WHEN** termina la lectura del DOCX, el XLSX y la página HTML sintéticos
- **THEN** ningún bloque tiene el localizador vacío y la calidad de cada documento es 1

### Requirement: Extracción con localizador

La extracción SHALL trabajar por unidad en DOCX, XLSX y HTML, y cada requisito SHALL llevar el localizador del bloque
donde empieza su texto literal (FR-05, FR-07).

#### Scenario: Requisito extraído de un DOCX

- **WHEN** se extrae con `ClienteSimulado` un requisito cuyo texto literal está en el párrafo 4 de un DOCX sintético
- **THEN** el requisito tiene el localizador `párrafo 4`, su cita se verifica y su `pagina` es la unidad que contiene
  ese párrafo

### Requirement: Formatos admitidos en los dos orígenes

La subida SHALL admitir DOCX, XLSX y la página HTML del proceso en el borrador, y DOCX y XLSX en el repositorio de la
empresa, donde sus fragmentos se indexan con su `owner_id` (FR-02).

#### Scenario: Formatos en el repositorio de la empresa

- **WHEN** `SINT-A` carga en su repositorio el DOCX y el XLSX sintéticos y se drena la cola
- **THEN** quedan `procesado`, con los mismos bloques que en una licitación, y sus fragmentos indexados con el
  `owner_id` de `SINT-A`

#### Scenario: Firma que no coincide en un DOCX

- **WHEN** administración adjunta un `.docx` cuyo contenido no empieza como un ZIP
- **THEN** se rechaza con la causa `firma_no_coincide`

#### Scenario: HTML rechazado en el repositorio

- **WHEN** `SINT-A` carga en su repositorio la página HTML sintética
- **THEN** se rechaza con la causa `formato_no_admitido` y nada se guarda
