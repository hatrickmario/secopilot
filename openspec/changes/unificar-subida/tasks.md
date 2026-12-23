## 1. Tareas

- [x] 1.1 `servicios/subida.py` con `DestinoSubida`, `subir` y sus fases `guardar`, `encolar_lectura` y `deshacer`, extraídos de `documentos.adjuntar` y `repositorio.cargar`
- [x] 1.2 `documentos.adjuntar` y `repositorio.cargar` delegan en `subir` sin cambiar su firma
- [x] 1.3 Quitar las funciones privadas duplicadas (`_guardar`, `_compensar`, `_reparar_duplicado`, `_encolar_lectura`)
- [x] 1.4 Unitarias de `subir` con los dos destinos (compensación, duplicado sin trabajo, carrera en la inserción)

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

- `deshacer` borra la fila y el objeto, no el trabajo: `AlmacenTrabajos` no tiene borrado y la persistencia está fuera
  del Contact set. No hace falta hoy ni en EBI-141 (`publicacion-atomica` encola después de anotar): siempre se llama
  sin trabajo creado.
- Además de las cuatro cosas de `## Decisions`, el destino decide si el rechazo por `duplicado` trae el `documento_id`
  (solo el repositorio, como antes).
- Si falla el encolado al reparar un duplicado sin trabajo, `guardar` no compensa: el documento ya estaba (como antes).
- `documentos.adjuntar` importa `subida` dentro de la función: `subida` usa los tipos de `documentos`, que no cambian
  de módulo.
