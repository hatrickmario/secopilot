# Design: sesion-perfiles

## Context

ADR-008 §3.8 fija el mecanismo y §3.4 el origen del `owner_id`. Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `POST /api/v1/sesion` (`x-perfil: publico`). Cuerpo `{"usuario": str, "clave": str}`. 200 con
  `Set-Cookie: secopilot_sesion=…; HttpOnly; SameSite=Strict; Path=/api` y cuerpo `Cuenta`:
  `{"usuario": str, "perfil": "administracion" | "empresa", "empresa_id": uuid | null}`. Credenciales inválidas:
  401, problema `credenciales-invalidas`, el mismo `detail` para usuario o clave.
- `GET /api/v1/sesion` (`cualquiera`): 200 con `Cuenta`.
- `DELETE /api/v1/sesion` (`cualquiera`): 204; borra la cookie y marca `cerrada_en`.
- Toda operación que no sea `publico` declara en el OpenAPI `x-perfil` y respuestas 401 y 403. Sin sesión, o con
  sesión cerrada o vencida: 401 `no-autenticado`. Perfil equivocado: 403 `perfil-no-autorizado`. Operación que no
  es `GET` sin `X-Requested-With: secopilot-web`: 403 `csrf`.
- `secopilot.api.app.crear_app(contenedor: Contenedor | None = None) -> FastAPI`.
- `secopilot.servicios.contenedor.Contenedor.en_memoria()`; `Contenedor.crear_cuenta(usuario, clave, perfil,
  empresa_id=None)` para las pruebas.
- `python -m secopilot.api.crear_cuenta --usuario U --perfil administracion|empresa [--empresa-id UUID]`: pide la
  clave sin eco.
- `python -m secopilot.api.crear_cuenta --desarrollo`: crea `admin`, `SINT-A` y `SINT-B` con las claves de
  `SECOPILOT_CLAVE_ADMIN`, `SECOPILOT_CLAVE_SINT_A` y `SECOPILOT_CLAVE_SINT_B`. Es lo que lanza `make cuentas`.
  Si falta una variable, no crea nada y sale con error.
- Fixtures de `backend/tests/aceptacion/conftest.py`: `contenedor`, `cliente_anonimo`, `cliente_admin`,
  `cliente_sint_a`, `cliente_sint_b`.

## Decisions

- La prueba «todas las rutas sin sesión» recorre `crear_app().openapi()` y llama a cada operación que no es
  `publico` con parámetros de ruta UUID fijos y un cuerpo vacío: espera 401 antes de cualquier validación del
  cuerpo. Así una ruta nueva queda cubierta sin otra prueba.
- La prueba de perfiles recorre igual las operaciones: con sesión de empresa, toda operación `administracion` da
  403, y al revés.
- La vigencia (8 h desde el último uso, 24 h como máximo) se lee de `prompts/umbrales.yaml` y se prueba con un reloj
  inyectado en el `Contenedor`.
- `make cuentas` en MariaDB es G2 (`make integracion`); no entra en las pruebas de aceptación.
