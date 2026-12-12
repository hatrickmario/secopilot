# Design: salud

## Context

Primera ruta del API (ADR-008 §3.5). Las pruebas de aceptación son de caja negra: usan la aplicación con el
cliente de pruebas de FastAPI (`httpx`), sin servicios ni red.

## Public interface

- `secopilot.api.app.crear_app() -> fastapi.FastAPI`: fábrica de la aplicación. Rutas bajo `/api/v1`;
  `openapi_url="/api/v1/openapi.json"`. Las pruebas leen el OpenAPI con `crear_app().openapi()`, no por HTTP,
  porque S1-02 pondrá esa URL detrás de la sesión.
- `GET /api/v1/salud` → 200, `application/json`, esquema `Salud`: `{"estado": "ok"}` (`estado` es el literal
  `"ok"`). Extensión de la operación: `x-perfil: publico`.
- `python -m secopilot.api.exportar_openapi`: escribe el OpenAPI de `crear_app()` en `backend/openapi.json`
  (ruta calculada desde el paquete, no desde el directorio actual) con
  `json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False) + "\n"`, para que G4 compare bytes.

## Decisions

Respuestas a la lectura en frío del DoR (2026-12-12):

- Las pruebas de aceptación llevan solo `@pytest.mark.scenario`: la salud no corresponde a ningún FR del PRD.
- El 405 solo se comprueba por su estado. Los manejadores globales en RFC 9457 (`application/problem+json`) y la
  cabecera `Allow` quedan fuera: llegan con la primera historia que devuelva errores propios. Solo se prueba
  `POST`; los demás métodos los rechaza FastAPI igual.
- «Modelo de respuesta» significa que el 200 tiene un esquema con la propiedad `estado`. El nombre del componente
  (`Salud`) no forma parte del contrato.
- «Errores declarados» de G4: la salud no tiene respuestas de error propias, así que no declara ninguna. La prueba de
  contrato exige `summary` y esquema del 200 en toda operación; los 401 y 403 se exigen desde S1-02.
- `/api/v1/docs` según `SECOPILOT_ENTORNO` queda fuera de esta historia.
- La prueba de contrato de G4 (OpenAPI generado igual al versionado, `summary` y esquema del 200 en cada operación)
  la escribe el dev en `backend/tests/contrato/test_openapi.py`: es una barrera genérica de G4, no un criterio
  de esta historia, y la revisa el `test-reviewer`.

- El esquema `Salud` vive en `secopilot.api` mientras no haya otro consumidor; si lo necesita otro paquete, pasa a
  `secopilot.contrato` en esa historia.
- La salud no consulta servicios: una caída de MariaDB no debe tumbar la comprobación de que el proceso responde.
