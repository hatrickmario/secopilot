# Confirmar el análisis

## MODIFIED Requirements

### Requirement: Evidencias procesadas antes de confirmar

Confirmar SHALL exigir que todas las evidencias vinculadas estén procesadas (FR-32). Una evidencia que todavía se está
leyendo o indexando SHALL dar `evidencias-en-proceso`; una cuya lectura o indexación falló SHALL dar
`evidencia-ilegible` (`quitar-evidencia`).

#### Scenario: Evidencias en proceso

- **WHEN** la empresa confirma con una evidencia vinculada que aún está `en_cola` o `en_procesamiento`, y ninguna
  ilegible
- **THEN** la respuesta es 409 `evidencias-en-proceso` y la postulación sigue en borrador
