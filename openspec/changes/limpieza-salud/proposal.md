# Proposal: limpieza-salud

Issue: [EBI-150](https://linear.app/ebis-lab/issue/EBI-150) · Sprint 2 · lote 3, #1 (`backlog/sprints/S2-plan.md` §5.3).
Cierra los hallazgos de S0-boot [EBI-123](https://linear.app/ebis-lab/issue/EBI-123),
[EBI-124](https://linear.app/ebis-lab/issue/EBI-124), [EBI-126](https://linear.app/ebis-lab/issue/EBI-126) y
[EBI-129](https://linear.app/ebis-lab/issue/EBI-129).

## Why

Cuatro hallazgos de Gate 2 de `S0-boot` siguen abiertos desde el Sprint 0:

- la prueba del OpenAPI de salud no exige el campo ni su valor (EBI-123);
- la unitaria de salud mira detalles internos del router (EBI-124);
- el esquema `Salud` vive en `api/` y no en `contrato/` (EBI-126);
- el filtro del aviso de `opentelemetry._logs` está copiado en cinco pruebas (EBI-129).

## What Changes

- La spec de `salud` exige en el OpenAPI que `estado` sea obligatorio y solo admita `"ok"`. Es un escenario
  modificado: lo prueba el tester.
- `Salud` pasa a `secopilot/contrato/salud.py`; `api/salud.py` lo importa.
- La unitaria de salud comprueba el perfil en `crear_app().openapi()`, no en `router.routes`.
- Un solo filtro del aviso de `opentelemetry._logs` para todas las pruebas. Quita las copias de `test_openapi.py`,
  `test_comprobaciones_locales.py`, `test_sesion_servicio.py` y las pruebas de `unitarias/api/`. Las de
  `tests/aceptacion/` (`test_salud.py` y `conftest.py`) las quita el tester.

## Out of scope

- El resto de hallazgos de S0-boot: EBI-125 y EBI-127 los resolvió S1-02, EBI-128 el close de S1, y EBI-130 se cancela.

No toca rutas protegidas: el filtro común no puede ir en `backend/tests/conftest.py` ni en `backend/pytest.ini`, que
son protegidas (design.md). No toca `ai_sensitive_paths`.
