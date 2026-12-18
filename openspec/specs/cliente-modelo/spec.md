# cliente-modelo Specification

## Purpose

Cliente del modelo detrás de una interfaz, con grabación, reproducción y simulación para que ninguna prueba llame al modelo real (ADR-008 §3.11). Creada al archivar el change `cliente-modelo` (EBI-116, S1-16, Sprint 1).

## Requirements

### Requirement: Salida del modelo validada

El cliente SHALL devolver solo respuestas que son JSON válido y cumplen el JSON Schema de la petición, con un
reintento como máximo, y nunca una respuesta por defecto (ADR-008 §3.11).

#### Scenario: JSON inválido persistente

- **WHEN** `ClienteSimulado` devuelve dos veces un texto que no es JSON válido
- **THEN** el cliente lanza `FalloModelo` con causa `json_invalido` y `reintentos` igual a 1

#### Scenario: JSON inválido una vez

- **WHEN** `ClienteSimulado` devuelve primero un texto inválido y después un JSON que cumple el esquema
- **THEN** el cliente devuelve la segunda respuesta con `reintentos` igual a 1

#### Scenario: Esquema incumplido

- **WHEN** la respuesta es JSON válido pero no cumple el esquema de la petición, dos veces
- **THEN** el cliente lanza `FalloModelo` con causa `esquema_incumplido` y quien llama no recibe datos

### Requirement: Reproducción sin red

`ClienteReproductor` SHALL responder desde las grabaciones y SHALL fallar, sin abrir conexiones, si falta la
grabación de una petición.

#### Scenario: Grabación faltante

- **WHEN** se pide a `ClienteReproductor` una petición sin grabación
- **THEN** lanza `FalloModelo` con causa `grabacion_faltante`, el `prompt_id` y la huella, y no abre ningún socket

#### Scenario: Grabación existente

- **WHEN** existe la grabación de la huella de la petición
- **THEN** devuelve su respuesta validada contra el esquema

#### Scenario: Grabaciones sin secretos

- **WHEN** se recorren las grabaciones del repositorio
- **THEN** ninguna contiene cabeceras HTTP ni texto con forma de clave de API

### Requirement: Datos de cada llamada

Cada respuesta SHALL llevar el modelo, la versión del prompt, los tokens, la duración y los reintentos, y las
llamadas simultáneas SHALL respetar `MODELO_CONCURRENCIA_MAX` de `prompts/umbrales.yaml`.

#### Scenario: Metadatos de la llamada

- **WHEN** una llamada termina bien
- **THEN** la respuesta trae `modelo`, `version_prompt`, `tokens_entrada`, `tokens_salida`, `duracion_s` y `reintentos`

#### Scenario: Límite de concurrencia

- **WHEN** se lanzan más llamadas simultáneas que `MODELO_CONCURRENCIA_MAX`
- **THEN** nunca hay más de `MODELO_CONCURRENCIA_MAX` en curso a la vez
