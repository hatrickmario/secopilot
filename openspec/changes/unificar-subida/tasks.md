## 1. Tareas

- [ ] 1.1 `servicios/subida.py` con `DestinoSubida`, `subir` y sus fases `guardar`, `encolar_lectura` y `deshacer`, extraídos de `documentos.adjuntar` y `repositorio.cargar`
- [ ] 1.2 `documentos.adjuntar` y `repositorio.cargar` delegan en `subir` sin cambiar su firma
- [ ] 1.3 Quitar las funciones privadas duplicadas (`_guardar`, `_compensar`, `_reparar_duplicado`, `_encolar_lectura`)
- [ ] 1.4 Unitarias de `subir` con los dos destinos (compensación, duplicado sin trabajo, carrera en la inserción)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_unificar_subida.py`, con `@pytest.mark.fr("FR-02")` y
`@pytest.mark.scenario`. Contenedor en memoria con la etapa `lectura`; PDF de `tests.fabricas.pdf`.

- `unificar-subida:mismo-rechazo-en-los-dos-origenes` → FR-02
- `unificar-subida:mismo-duplicado-en-los-dos-origenes` → FR-02
- `unificar-subida:encolado-fallido-sin-restos` → FR-02 (el tester sustituye `contenedor.trabajos` por uno que falla
  al encolar; `pytest.raises` y sin fila ni objeto)

El escenario del repositorio de la empresa lleva además `fr("FR-03")`.

No regresión: `test_adjuntar_pdf.py`, `test_repositorio_empresa.py` y `test_abrir_postulacion.py` en verde sin
cambios. Integración (G2, del dev): las pruebas actuales de subida contra MariaDB y Versity siguen en verde.

## Contact set

- `backend/src/secopilot/servicios/**`
- `backend/tests/unitarias/test_subida_servicio.py`
- `backend/tests/integracion/**`

## Contracts changed

none

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
