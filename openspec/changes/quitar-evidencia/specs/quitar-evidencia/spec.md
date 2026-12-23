# Quitar evidencias y evidencia ilegible

## ADDED Requirements

### Requirement: Reemplazar las evidencias de un requisito

En una postulación en borrador, la empresa SHALL poder reemplazar la lista de evidencias de un requisito, también por
una más corta, y los documentos que salen de la lista SHALL seguir en su repositorio (FR-31, FR-32).

#### Scenario: Quitar una evidencia

- **WHEN** la empresa envía `PUT …/evidencias` con una lista que omite un documento ya vinculado a un requisito de su
  postulación en borrador
- **THEN** la respuesta es 200 con la lista guardada, sin ese documento, y `GET /postulaciones/{p}` ya no lo muestra
  en el requisito

#### Scenario: El documento sigue en el repositorio

- **WHEN** la empresa quita una evidencia de un requisito
- **THEN** el documento sigue en `GET /repositorio/documentos` con el mismo estado

#### Scenario: Postulación enviada

- **WHEN** la empresa envía `PUT …/evidencias` en una postulación ya confirmada
- **THEN** la respuesta es 409 `postulacion-enviada` y las evidencias no cambian

### Requirement: Una evidencia ilegible bloquea la confirmación con su causa

Confirmar SHALL rechazarse con `evidencia-ilegible`, nombrando los documentos, cuando una evidencia vinculada falló al
leerse o al indexarse. Tras quitarla, la confirmación SHALL funcionar con las demás evidencias procesadas (FR-32).

#### Scenario: Confirmar con una evidencia ilegible

- **WHEN** la empresa confirma una postulación con una evidencia vinculada cuya lectura falló
- **THEN** la respuesta es 409 `evidencia-ilegible` con `documento_ids` igual a la lista con el id de esa evidencia,
  y no `evidencias-en-proceso`

#### Scenario: Confirmar tras quitar la evidencia ilegible

- **WHEN** la empresa quita la evidencia ilegible y confirma, con las demás evidencias procesadas
- **THEN** la respuesta es 202 y la postulación queda enviada
