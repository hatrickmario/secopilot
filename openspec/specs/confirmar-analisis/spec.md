# confirmar-analisis Specification

## Purpose

Confirmar una postulación, fijar requisitos y vínculos, encolar la valoración y consultar los resultados por requisito (FR-32, FR-13). Creada al archivar el change `confirmar-analisis` (EBI-98, S1-11a, Sprint 1).

## Requirements

### Requirement: Confirmar la postulación

Confirmar SHALL fijar los requisitos y las evidencias, dejar la postulación `enviada` en solo lectura y responder de
inmediato con un identificador de ejecución (FR-32).

#### Scenario: Postulación confirmada

- **WHEN** `SINT-A` confirma una postulación en borrador con evidencias asociadas
- **THEN** recibe 202 con un `ejecucion_id`, la postulación queda `enviada` y asociar otra evidencia da 409

#### Scenario: Requisitos sin evidencia antes de confirmar

- **WHEN** `SINT-A` consulta su postulación con un requisito sin evidencias
- **THEN** la postulación indica `sin_evidencia` igual a 1

### Requirement: Estados decididos por código

Un requisito sin evidencias SHALL quedar «Sin evidencia» sin llamar al modelo, y una valoración que falla SHALL dejar
el requisito «No analizado», nunca un estado por defecto (FR-14).

#### Scenario: Requisito sin evidencias

- **WHEN** se drena la cola de una postulación confirmada con un requisito sin evidencias
- **THEN** su resultado es `sin_evidencia` con origen `regla` y el valorador no recibió ninguna llamada para él

#### Scenario: Valoración fallida

- **WHEN** el valorador falla en todos los intentos para un requisito con evidencias
- **THEN** su resultado es `no_analizado` con la causa del fallo

### Requirement: Resultado consultable

La empresa SHALL poder consultar el resultado de cada requisito con su fuente, también en otra sesión.

#### Scenario: Resultado en otra sesión

- **WHEN** `SINT-A` cierra sesión, la inicia de nuevo y consulta los resultados de su postulación
- **THEN** recibe un resultado por requisito con su estado, su origen y la cita del requisito

### Requirement: Evidencias procesadas antes de confirmar

Confirmar SHALL exigir que todas las evidencias vinculadas estén procesadas (FR-32).

#### Scenario: Evidencias en proceso

- **WHEN** la empresa confirma con una evidencia vinculada que aún no está `procesado`
- **THEN** la respuesta es 409 `evidencias-en-proceso` y la postulación sigue en borrador
