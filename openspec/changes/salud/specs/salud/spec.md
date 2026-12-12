# Salud del API

## ADDED Requirements

### Requirement: Salud pública del API

El API SHALL responder `GET /api/v1/salud` sin sesión, con estado 200 y el cuerpo `{"estado": "ok"}`, y la
operación SHALL declarar el perfil `publico` en el OpenAPI (ADR-008 §3.5).

#### Scenario: Salud sin sesión

- **WHEN** un cliente sin sesión llama a `GET /api/v1/salud`
- **THEN** la respuesta tiene estado 200 y el cuerpo JSON `{"estado": "ok"}`

#### Scenario: Salud solo admite GET

- **WHEN** un cliente llama a `POST /api/v1/salud`
- **THEN** la respuesta tiene estado 405

#### Scenario: Salud declarada en el OpenAPI

- **WHEN** se lee el OpenAPI de la aplicación
- **THEN** la operación `GET /api/v1/salud` tiene `summary`, un modelo de respuesta para el 200 y `x-perfil` igual a `publico`
