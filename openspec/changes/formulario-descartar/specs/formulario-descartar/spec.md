# Formulario de descarte en la fila

## ADDED Requirements

### Requirement: Descartar desde la fila de la propuesta

El formulario para descartar una propuesta SHALL abrirse en la tabla de propuestas, en la fila siguiente a la propuesta
que se descarta, con el foco en el campo del motivo, sea cual sea la longitud de la tabla (FR-09).

#### Scenario: Descartar en una tabla larga

- **WHEN** administración pulsa «Descartar» en la última propuesta pendiente de una tabla de 250 propuestas
- **THEN** el formulario «Descartar requisito» aparece en la fila siguiente a esa propuesta y el campo «Motivo del descarte» tiene el foco

#### Scenario: Cambiar de propuesta

- **WHEN** con el formulario abierto en una propuesta, administración pulsa «Descartar» en otra
- **THEN** solo hay un formulario abierto, en la fila de la segunda propuesta, y muestra su texto literal

#### Scenario: Cancelar el descarte

- **WHEN** administración pulsa «Cancelar» en el formulario
- **THEN** el formulario se cierra, la propuesta sigue pendiente y el foco vuelve a su botón «Descartar»

#### Scenario: Confirmar el descarte desde la fila

- **WHEN** administración escribe un motivo y pulsa «Confirmar descarte»
- **THEN** la interfaz envía `PATCH …/requisitos/{r}` con `accion` `descartar` y el motivo, la fila muestra «Descartado», el formulario se cierra y el foco va al encabezado de la tabla
