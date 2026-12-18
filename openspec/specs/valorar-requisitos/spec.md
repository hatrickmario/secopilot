# valorar-requisitos Specification

## Purpose

Valorar el cumplimiento de un requisito con las evidencias asociadas, con citas verificadas y estado final según la política (FR-11, FR-13, FR-14). Creada al archivar el change `valorar-requisitos` (EBI-132, S1-11b, Sprint 1).

## Requirements

### Requirement: Estado citado con origen IA

La valoración de un requisito con evidencias SHALL dar un estado con explicación, cita del requisito, cita de la
evidencia y origen `ia`, usando solo los documentos asociados al requisito (FR-11, FR-13, FR-14).

#### Scenario: Existencia y representación legal

- **WHEN** se valora el requisito de existencia con el certificado sintético de `SINT-A` asociado
- **THEN** el resultado tiene estado, explicación, cita del requisito, cita de la evidencia en el certificado y origen `ia`

#### Scenario: Documento no asociado

- **WHEN** `SINT-A` tiene en su repositorio un documento que no asoció al requisito
- **THEN** ningún fragmento de ese documento llega a la petición al modelo

### Requirement: Experiencia como requisito compuesto

En el requisito de experiencia SHALL guardarse el juicio sobre el objeto como subcondición, y su estado SHALL ser
«Incierto» con el motivo «faltan subcondiciones por valorar».

#### Scenario: Objeto de la experiencia

- **WHEN** se valora el requisito de experiencia con el certificado de experiencia sintético asociado
- **THEN** la subcondición `objeto_relacionado` guarda resultado, explicación y la cita del contrato, y el estado es `incierto` con ese motivo

### Requirement: Citas verificadas

Una cita cuyo texto no aparece en el fragmento citado SHALL descartarse, y entonces el estado SHALL NOT ser «Cumple».

#### Scenario: Cita falsa

- **WHEN** el modelo propone `cumple` con una cita de evidencia que no es subcadena del fragmento citado
- **THEN** la cita se descarta y el estado no es `cumple`
