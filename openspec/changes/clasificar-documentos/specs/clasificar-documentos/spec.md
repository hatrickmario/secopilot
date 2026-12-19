# Clasificar los documentos de la licitación

## ADDED Requirements

### Requirement: Clasificación de cada documento

Cada documento de una licitación SHALL recibir, después de su lectura y antes de su extracción, un rol, una versión y
las categorías de requisito que contiene, propuestos por el modelo a partir del nombre del archivo y del texto de sus
primeras unidades (FR-06).

#### Scenario: Clasificar el juego sintético

- **WHEN** termina la clasificación del juego de documentos `SINT-` que imita la carpeta de un proceso
- **THEN** cada documento tiene rol, versión y categorías, y el pliego en versión proyecto, el pliego definitivo, la adenda y la página del proceso quedan con el rol y la versión esperados

#### Scenario: Clasificar solo por el nombre

- **WHEN** se clasifica un documento sin texto legible
- **THEN** la petición al modelo lleva solo el nombre del archivo, y el documento queda con el rol que propone el modelo

#### Scenario: Sin información suficiente

- **WHEN** el modelo responde que no puede clasificar un documento sin texto legible
- **THEN** el documento queda `sin_clasificar`, sin ningún rol, y conserva la marca «Lectura deficiente»

#### Scenario: Rol otro propuesto por el modelo

- **WHEN** el modelo propone el rol `otro` para un documento
- **THEN** el documento queda con el rol `otro` y sus requisitos se extraen

#### Scenario: Fallo del modelo al clasificar

- **WHEN** el modelo falla tras reintentar o devuelve una salida mal formada
- **THEN** el documento queda `sin_clasificar`, no recibe ningún rol por defecto y no se extraen sus requisitos

### Requirement: Vigencia editable

Cada documento de una licitación SHALL tener un campo de vigencia, cuyo valor del sistema es `vigente` al crearse, que
administración puede cambiar (FR-06). Esta capacidad no lo calcula.

#### Scenario: Vigencia inicial

- **WHEN** termina la clasificación de un documento
- **THEN** su vigencia tiene `vigente` como valor del sistema y como valor efectivo, y ningún valor del usuario

### Requirement: Corrección de administración

Administración SHALL poder cambiar por la API el rol, la versión, las categorías y la vigencia de un documento del
borrador. El cambio SHALL guardarse como valor del usuario, que manda, y SHALL conservar el valor del sistema (FR-06).

#### Scenario: Corregir rol, versión, categorías y vigencia

- **WHEN** administración cambia el rol, la versión, las categorías y la vigencia de un documento del borrador
- **THEN** cada campo devuelve el valor del sistema que había, el del usuario y como efectivo el del usuario

#### Scenario: Quitar una corrección

- **WHEN** administración envía `null` en un campo que había corregido
- **THEN** el valor del usuario queda vacío y el efectivo vuelve a ser el del sistema

#### Scenario: Fijar el rol de un documento sin clasificar

- **WHEN** administración fija el rol de un documento `sin_clasificar`
- **THEN** el documento deja de estar `sin_clasificar` y se extraen sus requisitos

#### Scenario: Corregir en una licitación publicada

- **WHEN** administración intenta corregir el rol de un documento de una licitación publicada
- **THEN** la respuesta es 409 con el problema `licitacion-publicada` y el documento no cambia
