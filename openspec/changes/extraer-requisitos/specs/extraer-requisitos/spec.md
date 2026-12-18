# Extracción de requisitos

## ADDED Requirements

### Requirement: Propuestas con cita verificada

La extracción SHALL producir propuestas de requisito con texto literal, página, tipo y categoría, y el 100 % SHALL
tener una cita verificada como subcadena de la página citada (FR-07, FR-08).

#### Scenario: Pliego sintético extraído

- **WHEN** termina la extracción de `SINT-pliego.pdf` con la grabación del modelo
- **THEN** cada propuesta tiene texto literal, página, tipo y categoría, y su texto literal es subcadena de su página

#### Scenario: Requisitos de S1-11 presentes

- **WHEN** termina la extracción de `SINT-pliego.pdf`
- **THEN** entre las propuestas están los dos requisitos de existencia y de experiencia con su texto literal

#### Scenario: Cita no verificada

- **WHEN** el modelo devuelve una propuesta cuyo texto literal no aparece en la página citada
- **THEN** la propuesta se descarta y el documento cuenta un requisito descartado

### Requirement: Fallos de extracción explícitos

Una salida mal formada SHALL reintentarse una vez y, si persiste, SHALL dejar el trabajo `fallido` y el documento
`extraccion_fallida` con su causa.

#### Scenario: Salida mal formada persistente

- **WHEN** el modelo devuelve dos veces una salida mal formada para un documento
- **THEN** el trabajo de extracción queda `fallido` y el documento `extraccion_fallida` con su causa, sin propuestas

#### Scenario: Página rechazada por el modelo

- **WHEN** el modelo rechaza una página y responde a las demás
- **THEN** se guardan los requisitos de las demás y el documento indica la página sin extraer

#### Scenario: Tipo o categoría fuera del esquema

- **WHEN** el modelo devuelve una propuesta sin categoría o con un tipo que no existe
- **THEN** ninguna propuesta guardada queda sin tipo o sin categoría
