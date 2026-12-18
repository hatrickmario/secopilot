## 1. Tareas

- [x] 1.1 `prompts/umbrales.yaml` con los valores de ADR-008 §3.8 y §3.12, y `cargar_umbrales()`
- [x] 1.2 `PeticionModelo`, `RespuestaModelo`, `FalloModelo`, `huella_peticion` y el `Protocol`
- [x] 1.3 Validación contra el esquema y reintento único
- [x] 1.4 `ClienteSimulado`, `ClienteReproductor`, `ClienteGrabador` y `ClienteAnthropic`
- [x] 1.5 Semáforo `MODELO_CONCURRENCIA_MAX` y `crear_cliente_modelo`

## 2. Lista de pruebas

Pruebas de aceptación en `backend/tests/aceptacion/test_cliente_modelo.py`, con `@pytest.mark.scenario` y sin
`@pytest.mark.fr` (infraestructura, sin FR):

- `cliente-modelo:json-invalido-persistente` → `FalloModelo(json_invalido)`, `reintentos == 1`
- `cliente-modelo:json-invalido-una-vez` → devuelve la segunda respuesta
- `cliente-modelo:esquema-incumplido` → `FalloModelo(esquema_incumplido)`
- `cliente-modelo:grabacion-faltante` → `FalloModelo(grabacion_faltante)` con `prompt_id` y huella; pytest-socket
  confirma que no hay conexión
- `cliente-modelo:grabacion-existente` → grabación de ejemplo en `tmp_path`
- `cliente-modelo:grabaciones-sin-secretos` → recorre `backend/tests/grabaciones/`
- `cliente-modelo:metadatos-de-la-llamada` → campos de `RespuestaModelo`
- `cliente-modelo:limite-de-concurrencia` → `ClienteSimulado` lento y contador de llamadas en curso

## Contact set

- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/config.py`
- `prompts/umbrales.yaml`
- `prompts/precios.yaml`

## Contracts changed

none
