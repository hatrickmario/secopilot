# Tabla de propuestas completa

## ADDED Requirements

### Requirement: Todas las propuestas en la tabla

La tabla de propuestas SHALL mostrar todas las propuestas de la licitación que cumplen el filtro, aunque pasen del
límite de una página de la API, y SHALL mostrar cuántas son sobre el `total` de la API (FR-20, FR-30).

#### Scenario: Más de 200 propuestas

- **WHEN** administración abre el detalle de un borrador con 250 propuestas
- **THEN** la tabla tiene 250 filas de propuesta y muestra «250 de 250»

#### Scenario: Filtro por estado de revisión

- **WHEN** administración elige un estado en «Estado de revisión»
- **THEN** la tabla muestra todas las propuestas en ese estado, con su recuento sobre el `total` que da la API para ese estado

#### Scenario: Recuento mientras carga

- **WHEN** la segunda página de la API aún no ha llegado
- **THEN** la tabla no pinta filas, muestra un único «Cargando propuestas…» y no muestra un recuento menor que el `total` como si fuera definitivo

### Requirement: Confirmar una propuesta

Administración SHALL poder confirmar una propuesta pendiente desde su fila (FR-20).

#### Scenario: Confirmar uno desde la tabla

- **WHEN** administración pulsa «Confirmar» en una propuesta pendiente
- **THEN** la interfaz envía `PATCH …/requisitos/{r}` con `accion` `confirmar` y la fila muestra «Confirmado»
