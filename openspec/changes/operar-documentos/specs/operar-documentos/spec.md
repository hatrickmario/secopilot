# Operar los documentos del borrador

## ADDED Requirements

### Requirement: Agregar un documento a un borrador procesado

Adjuntar un documento a un borrador ya procesado SHALL procesar solo ese documento y sumar sus propuestas a las que
había (FR-02, PRD §3).

#### Scenario: Agregar a un borrador procesado

- **WHEN** administración adjunta un documento a un borrador cuyos documentos ya están procesados
- **THEN** solo se encolan los trabajos del documento nuevo, y sus propuestas se suman a las anteriores, que no cambian

### Requirement: Retirar un documento

Administración SHALL poder retirar un documento del borrador. El documento SHALL dejar de estar entre los vigentes y
sus propuestas SHALL dejar de contar sin borrarse (FR-30, PRD §3).

#### Scenario: Retirar un documento

- **WHEN** administración retira un documento del borrador
- **THEN** su vigencia efectiva es `retirado`, sus propuestas siguen en la lista con `documento_vigente` en falso y no cuentan para publicar, y el borrador lo indica con el aviso `propuestas_de_documento_no_vigente`

#### Scenario: Retirar el último documento

- **WHEN** administración retira el único documento vigente del borrador e intenta publicar
- **THEN** la respuesta es 409 con la condición `sin_documentos_vigentes`

### Requirement: Reemplazar un documento

Administración SHALL poder reemplazar un documento del borrador por otro archivo. El nuevo SHALL quedar en su lugar,
con referencia al que sustituye, y SHALL procesarse. Una propuesta confirmada o descartada cuyo texto literal y
unidad de extracción coinciden en el nuevo documento SHALL conservar su decisión (FR-30, PRD §3).

#### Scenario: Reemplazar un documento

- **WHEN** administración reemplaza un documento del borrador por otro archivo
- **THEN** el nuevo documento tiene `reemplaza_a` con el anterior, se procesa, y el anterior queda `retirado` con `reemplazado_por`

#### Scenario: Reemplazo que conserva las decisiones

- **WHEN** el documento nuevo contiene, en la misma unidad, el texto literal de una propuesta confirmada y el de una descartada del documento anterior
- **THEN** las dos propuestas nuevas conservan la decisión, y las demás quedan como propuestas nuevas

#### Scenario: Reemplazar por el mismo archivo

- **WHEN** administración reemplaza un documento por un archivo con la misma huella
- **THEN** la respuesta es 409 con el problema `documento-duplicado` y nada cambia

### Requirement: Reintentar un trabajo fallido

Administración SHALL poder reintentar un trabajo fallido de la licitación. Reintentar una lectura fallida SHALL volver
a leer solo ese documento (FR-30).

#### Scenario: Reintentar una lectura fallida

- **WHEN** administración reintenta la lectura fallida de un documento y esta vez el documento se lee
- **THEN** se vuelve a leer solo ese documento, que sigue su procesamiento, y los demás no cambian

#### Scenario: La lectura vuelve a fallar

- **WHEN** administración reintenta la lectura fallida de un documento y vuelve a fallar
- **THEN** el documento queda `error_lectura` con su causa y los demás documentos no se ven afectados

#### Scenario: Reintentar un trabajo que no falló

- **WHEN** administración reintenta un trabajo que no está `fallido`
- **THEN** la respuesta es 409 con el problema `trabajo-no-fallido`

### Requirement: Documento en cola sin trabajo

Un documento no retirado de la licitación o del repositorio que quedó en cola sin ningún trabajo SHALL volver a
encolarse solo, sin intervención de la persona. Un documento de licitación vigente y clasificado que no tiene
extracción SHALL recibirla de la misma forma.

#### Scenario: Reconciliar un documento sin trabajo

- **WHEN** el worker reconcilia y encuentra un documento sin ningún trabajo en la versión vigente
- **THEN** encola su lectura, y el documento se procesa

### Requirement: Solo en borrador

Ninguna operación sobre los documentos SHALL permitirse en una licitación publicada (FR-01).

#### Scenario: Operar en una licitación publicada

- **WHEN** administración intenta retirar o reemplazar un documento, o reintentar un trabajo, de una licitación publicada
- **THEN** la respuesta es 409 con el problema `licitacion-publicada` y nada cambia
