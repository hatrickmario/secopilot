# harness-v0 Specification

## Purpose

Harness de evaluación que recorre la API con el modelo real y mide la extracción y la validación, con gold opcional por tramo (FR-26, FR-27). Creada al archivar el change `harness-v0` (EBI-114, S1-14, Sprint 1).

## Requirements

### Requirement: Emparejamiento uno a uno

El harness SHALL emparejar un requisito extraído con uno anotado solo si están en el mismo documento y página y el
solape es 0,5 o más, uno a uno, de mayor a menor solape (FR-26).

#### Scenario: Coincide

- **WHEN** un extraído y un anotado están en la misma página y el solape es 0,8
- **THEN** se emparejan

#### Scenario: Otra página

- **WHEN** el texto coincide pero la página es distinta
- **THEN** no se emparejan

#### Scenario: Solape bajo

- **WHEN** el solape es 0,4
- **THEN** no se emparejan

#### Scenario: Dos candidatos

- **WHEN** dos extraídos superan 0,5 con el mismo anotado
- **THEN** se empareja solo el de mayor solape y el otro cuenta como propuesta sin anotado

### Requirement: Informe de evaluación

El harness SHALL usar la API pública con sesión de administración y escribir un informe con la procedencia de la
ejecución, los recuentos por estado de revisión, las propuestas y duraciones del registro y, si hay gold, las
métricas del tramo (FR-26, FR-27).

#### Scenario: Con gold

- **WHEN** se ejecuta sobre un proceso sintético con un gold sintético de un tramo
- **THEN** el informe da precisión, recall, exactitud de tipo y categoría, validadas y pendientes del tramo, y validadas sin anotado

#### Scenario: Sin gold

- **WHEN** se ejecuta sin gold
- **THEN** el informe da recuentos, validación y coincidencia entre ejecuciones, y dice que falta el gold

#### Scenario: Procedencia y registro

- **WHEN** termina una ejecución
- **THEN** el informe registra commit, modelos, prompts, parámetros, propuestas del pliego completo y duración de cada etapa

#### Scenario: Coincidencia entre ejecuciones

- **WHEN** se ejecuta dos veces con la misma grabación
- **THEN** el informe da la proporción de propuestas emparejadas que coinciden en tipo y categoría
