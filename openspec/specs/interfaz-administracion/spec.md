# interfaz-administracion Specification

## Purpose

Interfaz mínima de administración: sesión, borrador desde SECOP II, documentos, revisión de pendientes y publicación (FR-01, FR-33). Creada al archivar el change `interfaz-administracion` (EBI-113, S1-13a, Sprint 1).

## Requirements

### Requirement: Acceso con sesión

Toda ruta de la interfaz SHALL llevar al inicio de sesión cuando no hay sesión, también tras cerrarla (FR-33).

#### Scenario: Ruta sin sesión

- **WHEN** se abre `/licitaciones` sin sesión
- **THEN** la interfaz muestra el inicio de sesión

#### Scenario: Tras cerrar sesión

- **WHEN** administración cierra sesión y vuelve a abrir `/licitaciones`
- **THEN** la interfaz muestra el inicio de sesión

### Requirement: Flujo de administración

Con la sesión de administración, la interfaz SHALL permitir crear la licitación desde el código, adjuntar un PDF, ver
el avance y la tabla de propuestas, resolver pendientes y publicar (FR-01).

#### Scenario: Crear y adjuntar

- **WHEN** administración escribe un código, elige la ficha y adjunta un PDF
- **THEN** ve el documento en cola y el avance por etapa hasta que termina

#### Scenario: Tabla de propuestas

- **WHEN** termina el procesamiento
- **THEN** ve la tabla de propuestas con tipo, categoría, página citada y estado de revisión, y puede filtrar las pendientes

#### Scenario: Resolver y publicar

- **WHEN** administración confirma los pendientes en bloque, descarta uno con motivo y publica
- **THEN** la licitación aparece como publicada y la interfaz deja de ofrecer adjuntar, confirmar y descartar

### Requirement: Aviso de IA

Toda carga SHALL mostrar el aviso de que el contenido se envía a servicios externos de IA y de que no deben cargarse
documentos confidenciales.

#### Scenario: Aviso al adjuntar

- **WHEN** administración abre el formulario para adjuntar documentos
- **THEN** el aviso de IA es visible
