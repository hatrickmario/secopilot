# Detalle de la licitación

## ADDED Requirements

### Requirement: Documentos del borrador

El detalle de la licitación SHALL mostrar una fila por documento con su nombre y ruta dentro del ZIP, rol, versión,
categorías, vigencia, estado de procesamiento y calidad de lectura, y la lista de archivos rechazados con su causa
(FR-02, FR-05, FR-06, FR-30).

#### Scenario: Documentos del borrador sembrado

- **WHEN** administración abre el detalle del borrador sembrado, con un ZIP y su documento hijo
- **THEN** ve una fila por documento con su nombre (con la ruta dentro del ZIP en el que viene de un ZIP), rol, versión, categorías, «Vigente» o «Sustituido», estado de procesamiento y calidad de lectura, y la marca «Lectura deficiente» en el documento que la tiene

#### Scenario: Rechazados del ZIP

- **WHEN** el borrador tiene un `.doc` rechazado dentro de un ZIP
- **THEN** aparece en «Rechazados» con su nombre, el ZIP del que viene y su causa

#### Scenario: Lectura fallida con reintento

- **WHEN** un documento está en «Lectura fallida»
- **THEN** su fila muestra la causa y el botón «Reintentar», y al pulsarlo la interfaz pide reintentar su trabajo fallido y el documento pasa a «En cola»

#### Scenario: Documento sin clasificar

- **WHEN** un documento está `sin_clasificar`
- **THEN** su fila indica que falta clasificarlo y ofrece fijar el rol a mano y reintentar

### Requirement: Corregir la clasificación y la ficha

En un borrador, administración SHALL poder corregir el rol, la versión, las categorías y la vigencia de un documento,
y la fecha de cierre y el presupuesto de la ficha. Lo corregido se guarda como valor del usuario y se distingue del
valor del sistema (FR-06, FR-28).

#### Scenario: Corregir la versión de un documento

- **WHEN** administración cambia la versión del pliego en versión proyecto a «Única» y guarda
- **THEN** tras recargar la página sigue «Única» y queda marcada como corregida por el usuario

#### Scenario: Corregir el presupuesto

- **WHEN** administración corrige el presupuesto de la ficha y guarda
- **THEN** tras recargar la página la cabecera muestra el nuevo presupuesto, marcado como del usuario, junto a los otros seis datos de la ficha

### Requirement: Avisos del borrador

El detalle SHALL mostrar los avisos que devuelve la API para el borrador, con su texto (FR-06).

#### Scenario: Avisos del borrador sembrado

- **WHEN** el borrador trae los avisos de fuente faltante, de proponentes plurales y de varias versiones de un mismo tipo de documento
- **THEN** la sección «Avisos» muestra los tres, con el texto que entrega la API

### Requirement: Operar los documentos del borrador

En un borrador, administración SHALL poder agregar, reemplazar y retirar un documento y reextraer sus requisitos. En
una licitación publicada, el detalle SHALL quedar en solo lectura (FR-02, FR-30).

#### Scenario: Reemplazar y retirar

- **WHEN** administración reemplaza un documento por otro archivo y retira otro, confirmando el retiro
- **THEN** el nuevo documento aparece en la tabla, el reemplazado aparece como «Retirado» con el enlace al nuevo, y el retirado aparece como «Retirado»

#### Scenario: Reextraer un documento

- **WHEN** administración pulsa «Reextraer requisitos» en un documento procesado
- **THEN** la interfaz pide la reextracción y el documento pasa a «En cola»

#### Scenario: Solo lectura en una publicada

- **WHEN** administración abre el detalle de una licitación publicada
- **THEN** no ve ningún control para adjuntar, corregir, reemplazar, retirar, reintentar ni reextraer
