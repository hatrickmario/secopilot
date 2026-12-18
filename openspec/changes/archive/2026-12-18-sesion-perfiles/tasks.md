## 1. Tareas

- [x] 1.1 Configuración de Alembic y migración de `cuentas` y `sesiones`
- [x] 1.2 Claves con scrypt y comparación en tiempo constante (con usuario inexistente también)
- [x] 1.3 `Contenedor` (`en_memoria`, `desde_config`) y `crear_app(contenedor)`
- [x] 1.4 Router `/sesion`, dependencias de perfil, CSRF y manejadores RFC 9457
- [x] 1.5 `crear_cuenta` y `--desarrollo` para `make cuentas`
- [x] 1.6 G4: 401 y 403 declarados en toda operación que no es `publico` (`backend/tests/contrato/test_openapi.py`)
- [x] 1.7 Regenerar `backend/openapi.json`
- [x] 1.8 `AlmacenCuentas` como `Protocol` (`servicios/puertos.py`) con implementación en memoria y `AlmacenCuentasSql`;
  `Contenedor.en_memoria()` sin SQLite; `persistencia/base.py` e `importar_modelos()` en `alembic/env.py`
- [x] 1.9 `Problema` en `contrato/problema.py`; 401, 403 y 422 como `application/problem+json`; `error.headers` y
  manejador de `Exception` (`error-interno`)
- [x] 1.10 `hash_ficticio()` perezoso, `SECOPILOT_BASE_DATOS_URL` en `.env.example` y `usuario` con `utf8mb4_bin`

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_sesion.py`, con `@pytest.mark.fr("FR-33")` (los tres primeros) o
`@pytest.mark.fr("FR-27")` (los de perfil) y `@pytest.mark.scenario`. El tester crea además los fixtures de
`backend/tests/aceptacion/conftest.py`.

- `sesion-perfiles:inicio-de-sesion-valido` → FR-33
- `sesion-perfiles:credenciales-invalidas` → FR-33; compara los dos `detail`
- `sesion-perfiles:sesion-cerrada` → FR-33; recorre todas las operaciones no públicas con la cookie cerrada
- `sesion-perfiles:rutas-sin-sesion` → FR-33; recorre el OpenAPI
- `sesion-perfiles:salud-con-sesion-cerrada` → FR-33; en `test_salud.py`, sin tocar las pruebas que ya existen
- `sesion-perfiles:empresa-contra-operacion-de-administracion` → FR-27; recorre el OpenAPI
- `sesion-perfiles:administracion-contra-operacion-de-empresa` → FR-27; recorre el OpenAPI
- `sesion-perfiles:identificador-de-empresa-por-cuenta` → FR-27
- `sesion-perfiles:escritura-sin-cabecera-csrf` → FR-33

Integración (G2, del dev): cuentas y sesiones en MariaDB; `crear_cuenta --desarrollo`.

## Contact set

- `backend/src/secopilot/api/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/config.py`
- `.env.example`
- `backend/alembic/**`
- `backend/alembic.ini`
- `backend/openapi.json`
- `backend/tests/contrato/test_openapi.py`

## Contracts changed

- POST /api/v1/sesion
- GET /api/v1/sesion
- DELETE /api/v1/sesion
- Respuestas 401 y 403 en toda operación que no es `publico`
