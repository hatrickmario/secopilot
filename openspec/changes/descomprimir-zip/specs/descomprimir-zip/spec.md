# Descomprimir ZIP

## ADDED Requirements

### Requirement: Un documento por archivo del ZIP

Un ZIP adjuntado al borrador o cargado en el repositorio de la empresa SHALL producir un documento por cada archivo
admitido que contiene, también dentro de ZIP anidados, con la ruta interna como parte de su nombre (FR-02).

#### Scenario: ZIP con un archivo inválido

- **WHEN** administración adjunta un ZIP `SINT-` con tres PDF válidos y un `.rar`, y se drena la cola
- **THEN** el borrador tiene tres documentos con `origen_zip_id` igual al del ZIP, y el documento ZIP lista el `.rar`
  como rechazado con la causa `formato_no_admitido`

#### Scenario: ZIP anidado

- **WHEN** administración adjunta un ZIP que contiene otro ZIP con un PDF, y se drena la cola
- **THEN** ese PDF es un documento cuyo nombre es `<nombre del ZIP adjuntado>/<ZIP interno>/<PDF>` y cuya
  `ruta_interna` es `<ZIP interno>/<PDF>`

#### Scenario: Mismo resultado en el repositorio de la empresa

- **WHEN** `SINT-A` carga en su repositorio el mismo ZIP de tres PDF válidos y un `.rar`, y se drena la cola
- **THEN** su repositorio tiene los tres documentos con su `owner_id` y el mismo rechazado, y administración no los ve

### Requirement: Formatos rechazados

RAR, `.doc`, `.xls` y `.xlsb` SHALL rechazarse con un mensaje, sueltos o dentro de un ZIP, sin detener el resto de
la carga (FR-02).

#### Scenario: Formatos no admitidos dentro del ZIP

- **WHEN** administración adjunta un ZIP con un PDF, un `.doc`, un `.xls` y un `.xlsb`
- **THEN** el PDF queda como documento y los otros tres aparecen como rechazados con la causa `formato_no_admitido`

#### Scenario: Formatos no admitidos sueltos

- **WHEN** administración adjunta a la vez un `.doc`, un `.xls`, un `.xlsb` y un PDF
- **THEN** la respuesta guarda el PDF y rechaza los otros tres con la causa `formato_no_admitido`

### Requirement: Sin duplicados por huella

Un archivo de dentro de un ZIP con la misma huella que un documento ya adjuntado al mismo destino SHALL rechazarse con
la causa `duplicado` (FR-02).

#### Scenario: Archivo del ZIP ya adjuntado

- **WHEN** administración adjunta un PDF y después un ZIP que contiene el mismo PDF y otro distinto
- **THEN** solo el distinto se convierte en documento y el repetido aparece como rechazado con la causa `duplicado`

### Requirement: ZIP hostiles

Un ZIP que supera un límite de `prompts/umbrales.yaml` o que trae rutas que salen del directorio de trabajo SHALL
rechazarse con su causa; el resto de la carga continúa y nada se escribe fuera del directorio temporal (ADR-008
§3.12).

#### Scenario: Ruta que sale del directorio

- **WHEN** administración adjunta un ZIP con una entrada `../SINT-fuera.pdf`, otra con ruta absoluta y un PDF válido
- **THEN** las dos entradas se rechazan con la causa `zip_ruta_insegura`, el PDF válido queda como documento y no
  existe ningún archivo fuera del directorio temporal

#### Scenario: Enlace simbólico

- **WHEN** administración adjunta un ZIP con una entrada que es un enlace simbólico
- **THEN** la entrada se rechaza con la causa `zip_ruta_insegura`

#### Scenario: Bomba de descompresión

- **WHEN** administración adjunta un ZIP con una entrada cuya razón de compresión supera la de los umbrales
- **THEN** la entrada se rechaza con la causa `zip_limite_excedido` y las demás entradas siguen

#### Scenario: Demasiadas entradas

- **WHEN** administración adjunta un ZIP con más entradas que el límite
- **THEN** el documento ZIP queda `procesado`, con un único rechazado de `ruta_interna` vacía y causa
  `zip_limite_excedido`, y no produce documentos

#### Scenario: Anidamiento excesivo

- **WHEN** administración adjunta un ZIP con cuatro niveles de ZIP anidados
- **THEN** el ZIP del cuarto nivel se rechaza con la causa `zip_limite_excedido` y los documentos de los tres primeros
  niveles se guardan

#### Scenario: ZIP corrupto

- **WHEN** administración adjunta un `.zip` cuyo contenido no se puede abrir
- **THEN** el documento ZIP queda `error_lectura` con la causa `lectura:zip_ilegible` y los demás documentos siguen
