# sesion-perfiles Specification

## Purpose

Iniciar y cerrar sesión con cuentas de administración y de empresa, y limitar cada ruta a su perfil (FR-33, ADR-008 §3.8). Creada al archivar el change `sesion-perfiles` (EBI-41, S1-02, Sprint 1).

## Requirements

### Requirement: Iniciar y cerrar sesión

El sistema SHALL dar acceso solo con credenciales válidas, con el perfil de la cuenta, y SHALL permitir cerrar la
sesión (FR-33).

#### Scenario: Inicio de sesión válido

- **WHEN** la cuenta `admin` inicia sesión con su clave
- **THEN** recibe la cookie `secopilot_sesion` y `GET /api/v1/sesion` devuelve su usuario y el perfil `administracion`

#### Scenario: Credenciales inválidas

- **WHEN** se inicia sesión con un usuario inexistente, o con un usuario válido y una clave errónea
- **THEN** las dos respuestas son 401 con el mismo mensaje, que no dice cuál de los dos datos falló

#### Scenario: Sesión cerrada

- **WHEN** una cuenta cierra su sesión y vuelve a llamar a `GET /api/v1/sesion` con la misma cookie
- **THEN** la respuesta es 401

### Requirement: Toda operación exige sesión

Toda operación del OpenAPI salvo las de perfil `publico` SHALL responder 401 sin sesión, y SHALL declarar en el
OpenAPI su perfil y sus respuestas 401 y 403.

#### Scenario: Rutas sin sesión

- **WHEN** se llama sin sesión a cada operación del OpenAPI que no es `publico`
- **THEN** todas responden 401

#### Scenario: Salud con sesión cerrada

- **WHEN** se llama a `GET /api/v1/salud` con una cookie de una sesión ya cerrada
- **THEN** la respuesta es 200

### Requirement: Cada operación respeta el perfil

Cada operación SHALL rechazar con 403 una sesión de otro perfil (FR-27), y cada cuenta de empresa SHALL tener su
propio identificador de empresa.

#### Scenario: Empresa contra operación de administración

- **WHEN** una sesión de empresa llama a cada operación de perfil `administracion` del OpenAPI
- **THEN** todas responden 403

#### Scenario: Administración contra operación de empresa

- **WHEN** una sesión de administración llama a cada operación de perfil `empresa` del OpenAPI
- **THEN** todas responden 403

#### Scenario: Identificador de empresa por cuenta

- **WHEN** `SINT-A` y `SINT-B` consultan `GET /api/v1/sesion`
- **THEN** cada una recibe un `empresa_id` distinto y no nulo

#### Scenario: Escritura sin cabecera CSRF

- **WHEN** una sesión válida llama a `DELETE /api/v1/sesion` sin la cabecera `X-Requested-With: secopilot-web`
- **THEN** la respuesta es 403 y la sesión sigue abierta
