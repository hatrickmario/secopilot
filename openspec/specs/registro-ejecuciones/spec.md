# registro-ejecuciones Specification

## Purpose

Registro de cada ejecución (commit, modelos, prompts, duración por etapa, tokens y coste) y trazas en MLflow (FR-26, ADR-009). Creada al archivar el change `registro-ejecuciones` (EBI-133, S1-12b, Sprint 1).

## Requirements

### Requirement: Registro de cada ejecución

Cada ejecución terminada SHALL quedar registrada con el commit, los modelos, la versión de los prompts, los
parámetros, la duración y los elementos de cada etapa, los reintentos, los tokens y el coste (PRD §8).

#### Scenario: Ejecución registrada

- **WHEN** termina una ejecución de una licitación con dos trabajos de una etapa que llama a `ClienteSimulado`
- **THEN** su registro trae el commit, el modelo, la versión del prompt, 2 elementos en esa etapa, la duración, los tokens y el coste

#### Scenario: Coste con precios fechados

- **WHEN** se consulta el registro de una ejecución con tokens
- **THEN** el coste es el que dan los precios de la configuración y el registro trae la fecha de esos precios

### Requirement: Trazas sin texto

Cada trabajo SHALL producir un span raíz `trabajo {etapa}` enlazado al `traceparent` guardado al encolar, y ningún
atributo SHALL llevar texto de documentos.

#### Scenario: Span del trabajo enlazado

- **WHEN** se encola un trabajo con un `traceparent` y el worker lo ejecuta con un exportador en memoria
- **THEN** hay un span `trabajo {etapa}` con un link a ese `traceparent` y `session.id` igual al id del ámbito

#### Scenario: Atributos sin texto de documentos

- **WHEN** una etapa procesa un documento `SINT-` con un texto conocido
- **THEN** ningún atributo ni evento de los spans contiene ese texto
