# Subida común de documentos

## ADDED Requirements

### Requirement: Un solo flujo de subida para los dos orígenes

La subida de documentos SHALL aplicar las mismas reglas, en el mismo orden (formato, tamaño, firma, huella y
duplicado, objeto, fila y trabajo `lectura`), a los documentos que administración adjunta a un borrador y a los que
una empresa carga en su repositorio (FR-02, FR-03). El resultado de cada origen SHALL ser el mismo que antes de la
unificación.

#### Scenario: Mismo rechazo en los dos orígenes

- **WHEN** administración adjunta a un borrador y `SINT-A` carga en su repositorio el mismo lote: un PDF válido, un
  archivo con extensión no admitida y un PDF cuya firma no coincide
- **THEN** en los dos orígenes se guarda solo el PDF válido, en estado `en_cola`, y los otros dos se rechazan con
  `formato_no_admitido` y `firma_no_coincide`

#### Scenario: Mismo duplicado en los dos orígenes

- **WHEN** administración adjunta dos veces el mismo PDF a un borrador y `SINT-A` carga dos veces el mismo PDF en su
  repositorio
- **THEN** en los dos orígenes la segunda subida se rechaza con `duplicado` y queda un solo documento con un solo
  trabajo `lectura`

#### Scenario: Encolado fallido sin restos

- **WHEN** falla el encolado del trabajo `lectura` de un documento, en cualquiera de los dos orígenes
- **THEN** la subida sale con el error, no queda ni la fila ni el objeto del documento, y subir otra vez el mismo
  archivo lo guarda
