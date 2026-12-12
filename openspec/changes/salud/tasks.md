## 1. Tareas

- [ ] 1.1 `crear_app()` con el prefijo `/api/v1` y la URL del OpenAPI de ADR-008
- [ ] 1.2 Router de salud con el esquema `Salud` y `x-perfil: publico`
- [ ] 1.3 `exportar_openapi` y `backend/openapi.json` generado
- [ ] 1.4 Prueba de contrato de G4 en `backend/tests/contrato/test_openapi.py` (ver design.md)

## 2. Lista de pruebas

- `salud:salud-sin-sesion` → `backend/tests/aceptacion/test_salud.py::test_salud_sin_sesion`: 200 y `{"estado": "ok"}`
- `salud:salud-solo-admite-get` → `backend/tests/aceptacion/test_salud.py::test_salud_solo_admite_get`: `POST` da 405
- `salud:salud-declarada-en-el-openapi` → `backend/tests/aceptacion/test_salud.py::test_salud_en_el_openapi`: `summary`,
  esquema del 200 con `estado` y `x-perfil: publico` en `crear_app().openapi()`
- Todas con `@pytest.mark.scenario` y sin `@pytest.mark.fr` (no hay FR)
- Unitarias del dev, si hacen falta, en `backend/tests/unitarias/api/`

## Contact set

- `backend/src/secopilot/api/**`
- `backend/openapi.json`
- `backend/tests/contrato/test_openapi.py`

## Contracts changed

- GET /api/v1/salud
