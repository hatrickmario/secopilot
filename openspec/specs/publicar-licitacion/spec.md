# publicar-licitacion Specification

## Purpose

Resolver los requisitos pendientes de revisión y publicar la licitación cuando se cumplen sus condiciones (FR-09, FR-20). Creada al archivar el change `publicar-licitacion` (EBI-75, S1-08, Sprint 1).

## Requirements

### Requirement: Resolver los pendientes

Administración SHALL poder confirmar los requisitos pendientes de uno en uno o todos a la vez, y descartarlos de uno
en uno con motivo obligatorio, con la decisión atribuida a su usuario (FR-09, FR-20).

#### Scenario: Confirmar uno

- **WHEN** administración confirma una propuesta pendiente
- **THEN** queda `confirmado` con su usuario y la fecha de la decisión

#### Scenario: Confirmar todos los pendientes

- **WHEN** administración usa confirmar todos los pendientes en una licitación con dos pendientes y un descartado
- **THEN** los dos pendientes quedan `confirmado` y el descartado sigue descartado

#### Scenario: Descartar sin motivo

- **WHEN** administración descarta una propuesta sin motivo
- **THEN** la respuesta es 422 y la propuesta sigue pendiente

#### Scenario: Descartar con motivo

- **WHEN** administración descarta una propuesta con un motivo
- **THEN** queda `descartado` con su motivo, se conserva y deja de contar como requisito

### Requirement: Condiciones de publicación

La publicación SHALL rechazarse, diciendo qué falta, si hay un requisito pendiente, un documento en cola o en
procesamiento, o ningún documento vigente (FR-01).

#### Scenario: Publicar con pendientes

- **WHEN** administración publica un borrador con una propuesta pendiente
- **THEN** la respuesta es 409 con la condición `requisitos_pendientes`

#### Scenario: Publicar con documentos en proceso

- **WHEN** administración publica un borrador con un documento en cola
- **THEN** la respuesta es 409 con la condición `documentos_en_proceso`

#### Scenario: Publicar sin documentos

- **WHEN** administración publica un borrador sin documentos
- **THEN** la respuesta es 409 con la condición `sin_documentos_vigentes`

### Requirement: Licitación publicada

Una licitación publicada SHALL quedar en solo lectura y SHALL aparecer para las empresas con sus requisitos activos.

#### Scenario: Publicación correcta

- **WHEN** administración publica un borrador que cumple las tres condiciones
- **THEN** la licitación queda `publicada` y una empresa la ve con sus requisitos confirmados y validados, sin los descartados

#### Scenario: Solo lectura tras publicar

- **WHEN** administración intenta adjuntar un documento o confirmar un requisito de una licitación publicada
- **THEN** la respuesta es 409 con el problema `licitacion-publicada`
