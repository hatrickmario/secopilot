# Valoración sobre la extracción grabada

## ADDED Requirements

### Requirement: La valoración se graba sobre la extracción real

Las pruebas de la valoración que usan el modelo SHALL preparar la licitación con la extracción y la validación
grabadas, de modo que la grabación de la valoración cubra las mismas peticiones que hace el recorrido de empresa de G3
(FR-13, FR-14). Con ellas, G3 de empresa SHALL exigir un estado valorado en cada requisito con evidencias.

#### Scenario: Valoración sobre la extracción grabada

- **WHEN** la licitación de `pliego_sint_s1()` se publica con la extracción y la validación grabadas, `SINT-A` vincula
  su certificado de existencia al requisito de existencia y representación legal, confirma y se valora con la
  grabación
- **THEN** el requisito recibe un estado valorado (`cumple`, `no_cumple`, `insuficiente` o `incierto`) con origen
  `ia`, explicación y cita, y no queda `no_analizado` por `grabacion_faltante`

