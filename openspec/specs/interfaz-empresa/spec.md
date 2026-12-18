# interfaz-empresa Specification

## Purpose

Interfaz mínima de la empresa: catálogo de licitaciones, postulación, carga de evidencias, confirmación y resultado. Creada al archivar el change `interfaz-empresa` (EBI-134, S1-13b, Sprint 1).

## Requirements

### Requirement: Flujo de empresa

Con la sesión de una empresa, la interfaz SHALL permitir abrir el catálogo, aplicar a una licitación, vincular
documentos a requisitos, confirmar e iniciar el análisis y ver el resultado (FR-01, FR-33).

#### Scenario: Aplicar desde el catálogo

- **WHEN** la empresa abre el catálogo y aplica a una licitación publicada
- **THEN** ve su postulación con los requisitos de la licitación

#### Scenario: Cargar evidencias y confirmar

- **WHEN** la empresa carga dos documentos sobre dos requisitos y confirma e inicia el análisis
- **THEN** ve el avance del análisis hasta que termina

#### Scenario: Resultado citado

- **WHEN** termina el análisis
- **THEN** ve el estado de cada requisito valorado con su explicación y su página citada, y «Sin evidencia» en los demás

### Requirement: Aviso de IA para la empresa

Toda carga de la empresa SHALL mostrar el aviso de que el contenido se envía a servicios externos de IA y de que no
deben cargarse documentos confidenciales.

#### Scenario: Aviso al cargar evidencias

- **WHEN** la empresa abre el formulario para cargar documentos en su postulación
- **THEN** el aviso de IA es visible
