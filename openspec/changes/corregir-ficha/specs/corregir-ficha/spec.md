# Corregir la ficha de la licitación

## ADDED Requirements

### Requirement: Fecha de cierre y presupuesto corregibles

La licitación SHALL devolver la fecha de cierre y el presupuesto oficial con tres valores: el de la fuente (SECOP II),
el del usuario y el efectivo. En un borrador, administración SHALL poder fijar el valor del usuario sin perder el de
la fuente, y el efectivo SHALL ser el del usuario cuando lo haya (FR-28).

#### Scenario: Ficha con tres valores

- **WHEN** administración consulta un borrador recién creado desde la ficha de SECOP II
- **THEN** `fecha_cierre` y `presupuesto_oficial` traen `sistema` con el valor de la fuente, `usuario` en `null` y
  `efectivo` igual a `sistema`

#### Scenario: Corregir el presupuesto

- **WHEN** administración corrige el presupuesto oficial de un borrador
- **THEN** `usuario` y `efectivo` traen el valor corregido, `sistema` conserva el de la fuente, y una consulta
  posterior devuelve lo mismo

#### Scenario: Dato no informado

- **WHEN** la fuente no informa la fecha de cierre y administración todavía no la ha escrito
- **THEN** `sistema`, `usuario` y `efectivo` son `null`, nunca un valor supuesto; y cuando administración la escribe,
  queda como valor del usuario y como efectivo

#### Scenario: Volver al valor de la fuente

- **WHEN** administración envía `null` en un dato que había corregido
- **THEN** `usuario` vuelve a `null` y `efectivo` vuelve a ser el valor de la fuente

#### Scenario: Decimales y zona sin pérdida

- **WHEN** administración guarda el presupuesto `1234567.33` y la fecha de cierre `2027-01-15T17:30:00-05:00`
- **THEN** la consulta devuelve exactamente `1234567.33` y la misma fecha con la hora y el desfase `-05:00`

#### Scenario: Ficha de una licitación publicada

- **WHEN** administración intenta corregir la ficha de una licitación publicada
- **THEN** la respuesta es 409 `licitacion-publicada` y la ficha no cambia
