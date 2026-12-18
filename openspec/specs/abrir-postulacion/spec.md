# abrir-postulacion Specification

## Purpose

Postulación de una empresa a una licitación publicada y asociación de evidencias de su repositorio a cada requisito (FR-01, FR-31). Creada al archivar el change `abrir-postulacion` (EBI-96, S1-10, Sprint 1).

## Requirements

### Requirement: Catálogo de publicadas

Una empresa SHALL ver en el catálogo las licitaciones publicadas con sus requisitos activos y sus fuentes, y nunca un
borrador (FR-01).

#### Scenario: Licitación publicada en el catálogo

- **WHEN** `SINT-A` consulta el catálogo con una licitación publicada y otra en borrador
- **THEN** ve solo la publicada, con sus requisitos activos, cada uno con su documento, página y texto literal

### Requirement: Una postulación por empresa y licitación

Aplicar a una licitación SHALL crear la postulación de la empresa en `borrador`, o recuperar la que ya existe.

#### Scenario: Aplicar a la licitación

- **WHEN** `SINT-A` aplica a una licitación publicada
- **THEN** recibe 201 con su postulación en `borrador`

#### Scenario: Aplicar otra vez

- **WHEN** `SINT-A` aplica de nuevo a la misma licitación
- **THEN** recibe 200 con la misma postulación

### Requirement: Evidencias por requisito

La empresa SHALL poder asociar a cada requisito documentos de su repositorio o cargar uno nuevo, que queda también en
su repositorio, y los vínculos SHALL conservarse (FR-31).

#### Scenario: Asociar un documento del repositorio

- **WHEN** `SINT-A` asocia su certificado de existencia al requisito de existencia
- **THEN** la postulación muestra ese documento como evidencia del requisito

#### Scenario: Cargar una evidencia nueva

- **WHEN** `SINT-A` carga un PDF sobre el requisito de experiencia
- **THEN** el documento queda vinculado al requisito y aparece en su repositorio

#### Scenario: Postulación reabierta

- **WHEN** `SINT-A` cierra sesión, vuelve a iniciarla y abre su postulación
- **THEN** conserva las evidencias asociadas

### Requirement: Postulaciones aisladas

Ninguna empresa SHALL ver la postulación, los vínculos ni las evidencias de otra, ni asociar un documento de otra
(FR-27).

#### Scenario: Dos empresas en la misma licitación

- **WHEN** `SINT-A` y `SINT-B` tienen postulación a la misma licitación y `SINT-B` pide la de `SINT-A` por su identificador
- **THEN** la respuesta es 404 y el listado de `SINT-B` solo trae la suya

#### Scenario: Documento de otra empresa

- **WHEN** `SINT-B` intenta asociar un documento de `SINT-A` a un requisito de su postulación
- **THEN** la respuesta es 404 y no se guarda ningún vínculo
