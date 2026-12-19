# Resolver pendientes y publicar

## MODIFIED Requirements

### Requirement: Condiciones de publicación

La publicación SHALL rechazarse, diciendo qué falta, si hay un requisito pendiente de un documento vigente, un
documento en cola o en procesamiento, un documento `sin_clasificar` o ningún documento vigente. Las propuestas de los
documentos que no están vigentes no cuentan (FR-01, FR-06).

#### Scenario: Publicar con pendientes

- **WHEN** administración publica un borrador con una propuesta pendiente
- **THEN** la respuesta es 409 con la condición `requisitos_pendientes`

#### Scenario: Publicar con documentos en proceso

- **WHEN** administración publica un borrador con un documento en cola
- **THEN** la respuesta es 409 con la condición `documentos_en_proceso`

#### Scenario: Publicar sin documentos

- **WHEN** administración publica un borrador sin documentos
- **THEN** la respuesta es 409 con la condición `sin_documentos_vigentes`

#### Scenario: Publicar con un documento sin clasificar

- **WHEN** administración publica un borrador con un documento `sin_clasificar`
- **THEN** la respuesta es 409 con la condición `documentos_sin_clasificar`

#### Scenario: Pendientes de un documento sustituido

- **WHEN** administración publica un borrador cuyas únicas propuestas pendientes son de un documento `sustituido`
- **THEN** la publicación no las cuenta y no devuelve la condición `requisitos_pendientes`
