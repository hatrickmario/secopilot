# borrador-desde-secop Specification

## Purpose

Crear el borrador de una licitación a partir de su código de SECOP II, con la ficha que devuelve datos.gov.co (FR-01, FR-28). Creada al archivar el change `borrador-desde-secop` (EBI-43, S1-03, Sprint 1).

## Requirements

### Requirement: Consultar la ficha del proceso

Administración SHALL poder consultar las fichas de SECOP II de un código con los datos de FR-28 que la fuente
informa, sin suponer los que no informa.

#### Scenario: Ficha del proceso de la demo

- **WHEN** administración consulta `CO1.NTC.10633812` con la respuesta guardada de la fuente
- **THEN** recibe una ficha con nombre, descripción, referencia, entidad, fase, fecha de cierre y presupuesto oficial

#### Scenario: Dato no informado

- **WHEN** la fuente no informa el presupuesto de un proceso
- **THEN** la ficha trae `presupuesto_oficial` nulo, nunca un valor supuesto

#### Scenario: Código no encontrado

- **WHEN** la fuente no tiene filas para el código
- **THEN** la respuesta es 404 con el problema `proceso-no-encontrado` y no se crea nada

#### Scenario: Fuente caída

- **WHEN** la fuente no responde
- **THEN** la respuesta es 502 con el problema `fuente-no-disponible` y no se crea nada

#### Scenario: Varias fichas

- **WHEN** la fuente devuelve dos filas para un código
- **THEN** administración recibe las dos fichas y no existe ninguna licitación hasta que crea una con la ficha elegida

### Requirement: Crear el borrador

Al elegir una ficha SHALL crearse una licitación en estado `borrador`, una sola por código, invisible para las
empresas (FR-01).

#### Scenario: Borrador creado

- **WHEN** administración crea la licitación con la ficha de `CO1.NTC.10633812`
- **THEN** la licitación queda en estado `borrador` y aparece en su listado con ese estado

#### Scenario: Código con licitación

- **WHEN** administración vuelve a crear la licitación del mismo código
- **THEN** recibe la existente y el listado sigue teniendo una sola

#### Scenario: Borrador invisible para empresas

- **WHEN** una empresa lista las licitaciones o pide el borrador por su identificador
- **THEN** no aparece en el listado y la petición por identificador da 404
