## 1. Tareas

- [ ] 1.1 (tester) `test_salud.py`: el escenario del OpenAPI exige `required == ["estado"]` y el valor `"ok"`; quita las
  copias del filtro de `opentelemetry._logs` de `test_salud.py` y de `tests/aceptacion/conftest.py`
- [ ] 1.2 `Salud` a `contrato/salud.py`
- [ ] 1.3 La unitaria de salud comprueba el perfil sobre `crear_app().openapi()`
- [ ] 1.4 Comprobar que el filtro de `pytest.ini` cubre la colección y quitar las copias de `test_openapi.py`,
  `unitarias/test_comprobaciones_locales.py`, `unitarias/test_sesion_servicio.py` y los nueve de `unitarias/api/`
- [ ] 1.5 Comprobar que `backend/openapi.json` no cambia
- [ ] 1.6 Cerrar EBI-123, EBI-124, EBI-126 y EBI-129 con el merge (la sesión del run)

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_salud.py` (sin `@pytest.mark.fr`, como hoy):

- `limpieza-salud:salud-declarada-en-el-openapi` (modificado), además de `salud:salud-declarada-en-el-openapi`
- `limpieza-salud:salud-sin-sesion` y `limpieza-salud:salud-solo-admite-get`, además de sus marcadores `salud:…`

Historia de solo pruebas (S2-plan P22): el commit del tester lleva `Red-Evidence: no aplica: …`.

Unitaria del dev: el perfil `publico` de la salud en `crear_app().openapi()`.

## Contact set

- `backend/src/secopilot/api/salud.py`
- `backend/src/secopilot/contrato/salud.py`
- `backend/tests/contrato/test_openapi.py`
- `backend/tests/unitarias/api/**`
- `backend/tests/unitarias/test_comprobaciones_locales.py`
- `backend/tests/unitarias/test_sesion_servicio.py`
- `backend/tests/aceptacion/test_salud.py`
- `backend/tests/aceptacion/conftest.py`

## Contracts changed

none

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
