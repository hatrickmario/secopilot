## 1. Tareas

- [ ] 1.1 `asociar_evidencias` reemplaza la lista (desvincula lo que falta); quitar `QuitarNoDisponible` y
  `quitar-no-disponible`
- [ ] 1.2 `confirmar_postulacion` lanza `EvidenciaIlegible` con los documentos en `error_lectura` o
  `indexacion_fallida`; error 409 `evidencia-ilegible` en `api/errores.py`
- [ ] 1.3 Regenerar `backend/openapi.json`
- [ ] 1.4 Unitarias de dominio de la precedencia entre `evidencia-ilegible` y `evidencias-en-proceso`
- [ ] 1.5 ADR-008 §3.5 al día

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_quitar_evidencia.py`, con `@pytest.mark.fr("FR-31")` (quitar) o
`fr("FR-32")` (confirmar) y `@pytest.mark.scenario`. Licitación con `licitacion_publicada_s1` (`ClienteSimulado`, sin
grabaciones); contenedor con `lectura`, `extraccion`, `validacion` e `indexacion`.

- `quitar-evidencia:quitar-una-evidencia` → FR-31
- `quitar-evidencia:el-documento-sigue-en-el-repositorio` → FR-31
- `quitar-evidencia:postulacion-enviada` → FR-31
- `quitar-evidencia:confirmar-con-una-evidencia-ilegible` → FR-32
- `quitar-evidencia:confirmar-tras-quitar-la-evidencia-ilegible` → FR-32
- `quitar-evidencia:evidencias-en-proceso` (escenario MODIFIED de `confirmar-analisis`) → FR-32: una evidencia
  `en_cola` y ninguna ilegible da `evidencias-en-proceso`

El tester quita `test_no_se_puede_quitar_un_vinculo_existente` de `test_abrir_postulacion.py` (afirma el
`quitar-no-disponible` que desaparece) en su commit `Role: tester`. El escenario MODIFIED
«Evidencias en proceso» se cubre con la prueba `quitar-evidencia:evidencias-en-proceso` de este change.

Integración (G2, del dev): quitar un vínculo en MariaDB deja la postulación enviada de otra empresa intacta.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/tests/integracion/**`
- `backend/openapi.json`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- PUT /api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias: reemplaza la lista; sin
  `quitar-no-disponible`
- POST /api/v1/postulaciones/{postulacion_id}/confirmar: 409 `evidencia-ilegible` con `documento_ids`

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
