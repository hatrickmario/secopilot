# validar-requisitos Specification

## Purpose

Comprobar con un agente si el fragmento citado respalda cada requisito extraído y dejar pendientes los dudosos (FR-30). Creada al archivar el change `validar-requisitos` (EBI-72, S1-07, Sprint 1).

## Requirements

### Requirement: Estado de revisión decidido por código

Cada propuesta SHALL quedar `validado_automaticamente` solo si el agente responde que el fragmento citado la
respalda; en cualquier otro caso SHALL quedar `pendiente_revision`, con el motivo a la vista (FR-30).

#### Scenario: Propuesta respaldada

- **WHEN** corre la validación de una propuesta cuyo fragmento contiene la exigencia con sus condiciones
- **THEN** queda `validado_automaticamente` con el motivo del agente

#### Scenario: Propuesta no respaldada

- **WHEN** corre la validación de la propuesta sembrada cuyo tipo no se desprende del fragmento
- **THEN** queda `pendiente_revision` con el motivo del agente

#### Scenario: Fallo del modelo

- **WHEN** el modelo devuelve dos veces una salida mal formada para una propuesta
- **THEN** la propuesta queda `pendiente_revision`, nunca `validado_automaticamente`

### Requirement: Detalle y recuento

El detalle de una propuesta SHALL devolver el documento, la cita y su estado de revisión, y la ejecución SHALL
registrar cuántas propuestas quedaron en cada estado.

#### Scenario: Detalle de la propuesta

- **WHEN** administración pide el detalle de una propuesta validada
- **THEN** recibe el documento, el texto literal, la página, el fragmento citado y el estado de revisión

#### Scenario: Filtro de pendientes

- **WHEN** administración lista los requisitos filtrando por `pendiente_revision`
- **THEN** recibe solo los que están en ese estado

#### Scenario: Recuento por estado

- **WHEN** termina la ejecución de la licitación
- **THEN** su registro da cuántas propuestas quedaron en cada estado de revisión
