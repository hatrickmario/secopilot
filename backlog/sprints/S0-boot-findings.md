# S0-boot · Hallazgos

Hallazgos no bloqueantes de Gate 2. Gate 2 se corrió a posteriori sobre #37 (merge 2bdfbb2) el 2026-12-12, a petición de MJ. Ninguno
bloquea. Se proponen como issues `agent-proposed` para el Sprint 1; los aceptan los ingenieros (HITL-2).

| # | Revisor | Tipo | Dónde | Hallazgo | Propuesta |
|---|---|---|---|---|---|
| 1 | test-reviewer | mejora | `backend/tests/aceptacion/test_salud.py` (`test_salud_en_el_openapi`) | Solo comprueba que `estado` está en `properties`, no que sea obligatorio ni el literal `"ok"`. Hoy lo cubren la instantánea de G4 y la unitaria | Comprobar `required == ["estado"]` y el `const`/`enum` `"ok"` |
| 2 | test-reviewer | mejora | `backend/tests/unitarias/api/test_salud.py` (`test_la_ruta_de_salud_declara_el_perfil_publico`) | Mira detalles internos (`router.routes`, `openapi_extra`) y se rompe si el router gana otra ruta | Quitarla o comprobarlo sobre `crear_app().openapi()` |
| 3 | test-reviewer | nota | `test_salud_sin_sesion` | «Sin sesión» es trivial hasta que exista la sesión | Revisarla en S1-02 |
| 4 | design-principles-reviewer | nota | `backend/src/secopilot/api/salud.py` | El esquema `Salud` vive en `api/` y no en `contrato/` (ADR-008 §3.15), por decisión de design.md | Anotarlo como deuda; moverlo a `contrato/` cuando tenga otro consumidor |
| 5 | design-principles-reviewer | nota | `backend/tests/contrato/test_openapi.py` | G4 aún no exige «errores declarados» (diferido en design.md) | Ampliarlo en S1-02 con 401 y 403 |
| 6 | design-principles-reviewer | nota | `tasks.md` del change | El Contact set no lista las pruebas que el diff toca; el hook las permite aparte | Aclarar en ADR-007 §8.4 que las pruebas van fuera del Contact set |
| 7 | design-principles-reviewer | mejora | pruebas de #37 | El filtro del aviso de `opentelemetry._logs` está repetido en cada prueba | Lo centraliza #38; quitar las copias después |
| 8 | design-principles-reviewer | nota | `exportar_openapi.py` | La ruta de salida usa `parents[3]` y depende del layout `src/` | Sin acción: es una herramienta de desarrollo |
