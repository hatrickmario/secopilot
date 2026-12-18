# adjuntar-pdf Specification

## Purpose

Adjuntar un PDF al borrador de una licitación, con firma, huella, rechazo de duplicados y almacenamiento del original en S3 (FR-02). Creada al archivar el change `adjuntar-pdf` (EBI-44, S1-04, Sprint 1).

## Requirements

### Requirement: Guardar el PDF con su huella

Administración SHALL poder adjuntar un PDF a un borrador; el original SHALL guardarse tal cual, recuperarse con el
mismo SHA-256 y quedar en cola (FR-02).

#### Scenario: PDF adjuntado

- **WHEN** administración adjunta `SINT-pliego.pdf` a un borrador
- **THEN** el documento aparece en el listado con estado `en_cola`, y su contenido se recupera con el mismo SHA-256

#### Scenario: Duplicado por huella

- **WHEN** administración adjunta otra vez el mismo archivo a la misma licitación
- **THEN** se rechaza con la causa `duplicado` y el listado sigue teniendo un documento

### Requirement: Rechazar lo que no se admite

La subida SHALL rechazar, con su causa y sin afectar a los ya adjuntados, los formatos no admitidos, los archivos cuya
firma no coincide con su extensión y los que pasan del límite de tamaño.

#### Scenario: Formato no admitido

- **WHEN** administración adjunta `SINT-anexos.rar`
- **THEN** se rechaza con la causa `formato_no_admitido` y los documentos ya adjuntados siguen igual

#### Scenario: Firma que no coincide

- **WHEN** administración adjunta un `.pdf` cuyo contenido no empieza como un PDF
- **THEN** se rechaza con la causa `firma_no_coincide`

#### Scenario: Tamaño excedido

- **WHEN** administración adjunta un PDF mayor que el límite por archivo
- **THEN** se rechaza con la causa `tamano_excedido`

### Requirement: Solo administración adjunta

Una sesión de empresa SHALL NOT poder adjuntar documentos a una licitación.

#### Scenario: Empresa adjuntando

- **WHEN** `SINT-A` intenta adjuntar un PDF a un borrador
- **THEN** la respuesta es 403 y no se guarda nada
