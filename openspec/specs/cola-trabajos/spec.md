# cola-trabajos Specification

## Purpose

Cola de trabajos en MariaDB y worker: reclamar, procesar y cerrar por etapa, reintentos, latido y avance por ámbito (ADR-008 §3.7 y §3.9). Creada al archivar el change `cola-trabajos` (EBI-100, S1-12a, Sprint 1).

## Requirements

### Requirement: Encolar sin duplicar

El sistema SHALL encolar cada trabajo una sola vez por huella y la petición que encola SHALL responder sin esperar a
que el trabajo se ejecute.

#### Scenario: Trabajo encolado y ejecutado

- **WHEN** se encola un trabajo de una etapa registrada y se drena la cola
- **THEN** el trabajo pasa a `hecho` y su función se ejecutó una vez

#### Scenario: Encolar dos veces lo mismo

- **WHEN** se encola dos veces un trabajo con el mismo ámbito, etapa, unidad y versiones
- **THEN** la cola tiene un solo trabajo y se ejecuta una sola vez

### Requirement: Reintentos y fallo con causa

Un trabajo que falla SHALL reintentarse hasta `intentos_max` y después SHALL quedar `fallido` con su causa, sin
detener los demás trabajos.

#### Scenario: Fallo persistente

- **WHEN** la función de un trabajo lanza un error en cada ejecución
- **THEN** se ejecuta `intentos_max` veces, queda `fallido` con la causa y los demás trabajos de la cola terminan en `hecho`

#### Scenario: Fallo transitorio

- **WHEN** la función falla en la primera ejecución y termina en la segunda
- **THEN** el trabajo queda `hecho` con `intentos` igual a 2

### Requirement: Estado de un documento

El estado de procesamiento de un documento SHALL derivarse de sus trabajos con la regla de ADR-008 §3.7.

#### Scenario: Estados derivados

- **WHEN** un documento tiene un trabajo `pendiente`, uno `en_curso` o todos `hecho`
- **THEN** su estado es `en_cola`, `en_procesamiento` o `procesado`, respectivamente

#### Scenario: Documento con un trabajo fallido

- **WHEN** el trabajo de `lectura` de un documento queda `fallido` y otro trabajo suyo sigue `pendiente`
- **THEN** el documento queda `error_lectura` con la causa del trabajo, nunca en un estado por defecto

### Requirement: Avance consultable

El avance de un ámbito SHALL dar la etapa en curso, los trabajos hechos sobre el total de cada etapa y el estado de
cada documento, con ETag.

#### Scenario: Avance por etapa

- **WHEN** un ámbito tiene dos trabajos de `lectura`, uno `hecho` y otro `pendiente`
- **THEN** el avance da `etapa_en_curso` igual a `lectura` y 1 hecho de 2

#### Scenario: Avance sin cambios

- **WHEN** se repite la consulta de avance con `If-None-Match` igual al ETag recibido y nada cambió
- **THEN** la respuesta es 304
