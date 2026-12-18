# indexar-repositorio Specification

## Purpose

Indexar los documentos del repositorio de una empresa en Qdrant y buscarlos por empresa con las ramas densa y léxica (FR-11, ADR-003). Creada al archivar el change `indexar-repositorio` (EBI-131, S1-09b, Sprint 1).

## Requirements

### Requirement: Fragmentos indexados por empresa

Al terminar la lectura de un documento del repositorio, sus fragmentos SHALL indexarse con `owner_type = empresa` y
el `owner_id` de la empresa, sin las páginas que requieren OCR (FR-11).

#### Scenario: Certificados indexados

- **WHEN** `SINT-A` carga sus certificados y se drena la cola
- **THEN** sus fragmentos quedan en el índice con el `owner_id` de `SINT-A`

#### Scenario: Página sin texto no indexada

- **WHEN** se indexa el certificado de experiencia
- **THEN** ningún fragmento procede de su página sin texto

#### Scenario: Indexación fallida

- **WHEN** el embebedor falla en cada intento al indexar un documento
- **THEN** el documento queda `indexacion_fallida` con su causa y el otro documento queda `procesado`

### Requirement: Búsqueda limitada a la empresa

Toda búsqueda en el índice SHALL filtrar por `owner_id` (FR-27).

#### Scenario: Búsqueda de la propia empresa

- **WHEN** se busca con el `owner_id` de `SINT-A` un texto que aparece en su certificado de existencia
- **THEN** el primer resultado es el fragmento que lo contiene

#### Scenario: Búsqueda de otra empresa

- **WHEN** se busca el mismo texto con el `owner_id` de `SINT-B`
- **THEN** no hay resultados
