# repositorio-empresa Specification

## Purpose

Cargar documentos en el repositorio de una empresa y leerlos, aislados por empresa (FR-02, FR-03). Creada al archivar el change `repositorio-empresa` (EBI-94, S1-09a, Sprint 1).

## Requirements

### Requirement: Cargar y leer documentos propios

Una empresa SHALL poder cargar documentos en su repositorio; quedan guardados con su `owner_id` y pasan por la
lectura en la cola (FR-02, FR-03).

#### Scenario: Certificados cargados y leídos

- **WHEN** `SINT-A` carga sus dos certificados sintéticos y se drena la cola
- **THEN** los dos quedan en su repositorio con estado `procesado` y bloques leídos

#### Scenario: Página sin texto del certificado

- **WHEN** se lee el certificado de experiencia, que tiene una página sin texto
- **THEN** esa página queda marcada `requiere_ocr`

#### Scenario: Carga en segundo plano

- **WHEN** `SINT-A` carga un documento
- **THEN** la respuesta llega antes de la lectura con el documento `en_cola`, y tras drenar la cola queda `procesado`

### Requirement: Repositorio aislado

El repositorio de una empresa SHALL NOT poder listarse ni descargarse con la sesión de otra empresa ni con la de
administración (FR-27).

#### Scenario: Otra empresa

- **WHEN** `SINT-B` lista su repositorio y pide el contenido de un documento de `SINT-A` por su identificador
- **THEN** el listado no lo incluye y el contenido da 404

#### Scenario: Administración

- **WHEN** administración llama a `GET /api/v1/repositorio/documentos`
- **THEN** la respuesta es 403
