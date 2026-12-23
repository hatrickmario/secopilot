# Design: limpieza-salud

## Context

Hallazgos 1, 2, 4 y 7 de `backlog/sprints/S0-boot-findings.md` (EBI-123, EBI-124, EBI-126 y EBI-129). ADR-008 §3.15
(`contrato/` guarda los esquemas de la API) y §3.5 (salud pública). Spec archivada en `openspec/specs/salud/spec.md`.

## Public interface

- `GET /api/v1/salud` no cambia: 200 `{"estado": "ok"}`, perfil `publico`.
- `secopilot.contrato.salud.Salud` (`estado: Literal["ok"]`). `secopilot.api.salud` deja de definirla.
- El OpenAPI no cambia: el componente sigue llamándose `Salud` y con el mismo esquema. Si `exportar_openapi` diera un
  `backend/openapi.json` distinto, la historia se para y lo anota como hallazgo.
- Sin filtro común nuevo: `backend/pytest.ini` ya ignora en todas las pruebas el aviso de `opentelemetry._logs` (commit
  `10ae9ce`). La historia borra las copias locales del filtro.

## Decisions

- Antes de borrar las copias, el dev comprueba que el filtro de `pytest.ini` cubre también el aviso que salta al
  importar FastAPI durante la colección (`make test` en verde sin ninguna copia). Si no lo cubriera, se para y lo
  anota: cambiar `pytest.ini` es HITL-3.
- Historia de solo pruebas (S2-plan P22, §4.10): las pruebas de aceptación pasan en verde desde el principio, porque
  `Salud` ya es `estado: Literal["ok"]`.
- La prueba de aceptación del OpenAPI lee el esquema siguiendo los `$ref`, como hace hoy `_resolver`. El valor único
  se comprueba como `const` o como `enum` de un elemento, según lo genere Pydantic 2.14.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Filtro.** `pytest.ini` ya lo tiene: la historia solo borra las copias, sin `tests/avisos.py`, después de
   comprobar que el filtro del ini cubre la colección.
2. **Marcadores para `trace`.** Las tres pruebas del requisito MODIFIED llevan los dos marcadores:
   `salud:<slug>` (el de siempre) y `limpieza-salud:<slug>`. `trace` admite varios por caso.
3. **Sin rojo.** Historia de solo pruebas (P22): commit del tester con `Red-Evidence: no aplica: …`.
4. **Archivos compartidos con el lote 1.** EBI-150 pasa al lote 1, detrás de EBI-149 (S2-plan P23).
5. **Lista de archivos.** Las copias están en `aceptacion/conftest.py`, `aceptacion/test_salud.py`,
   `contrato/test_openapi.py`, `unitarias/test_comprobaciones_locales.py`, `unitarias/test_sesion_servicio.py` y
   nueve archivos de `unitarias/api/`; el Contact set los cubre todos.
6. **Importación de `tests.avisos`.** Ya no hay módulo nuevo: no aplica.
7. **EBI-123, EBI-124, EBI-126 y EBI-129.** Los cierra la sesión del run al fusionar esta historia.
