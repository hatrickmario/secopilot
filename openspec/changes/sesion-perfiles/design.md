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

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Orden de las comprobaciones.** Primero la sesión y después el CSRF. Sin sesión, la respuesta es 401
   `no-autenticado`, lleve o no `X-Requested-With`. Con sesión y sin la cabecera en una operación que no es GET, la
   respuesta es 403 `csrf`. `POST /sesion` también exige la cabecera. El fixture `cliente_anonimo` la envía, como
   todos los demás.
2. **Códigos de esta historia:** `no-autenticado` (401), `credenciales-invalidas` (401), `perfil-no-autorizado`
   (403) y `csrf` (403). Las demás historias los reutilizan.
3. **Pruebas de perfil.**
   - La prueba que recorre el OpenAPI crece sola con cada historia. En S1-02 cubre `/sesion`.
   - Para que la de 403 compruebe algo desde ya, la prueba monta en una app de prueba dos rutas con `x-perfil:
     administracion` y `x-perfil: empresa`, con la misma dependencia de producción.
4. **Sesión cerrada.** El escenario «Tras cerrar sesión» recorre todas las operaciones no públicas con la cookie
   cerrada y espera 401. No basta con `GET /sesion`.
5. **Reloj.** `Contenedor.en_memoria(*, reloj: Callable[[], datetime] | None = None, umbrales: Umbrales | None =
   None)`. La vigencia lee `sesion_inactividad_h` y `sesion_maxima_h` (`cliente-modelo`, respuesta 5).
6. **`crear_cuenta --desarrollo`.**
   - Es idempotente: si la cuenta existe, actualiza la clave.
   - `empresa_id` fijos: `SINT-A` = `00000000-0000-4000-8000-00000000000a` y `SINT-B` =
     `00000000-0000-4000-8000-00000000000b`.
   - `.env.example` (añadido al Contact set) gana `SECOPILOT_CLAVE_ADMIN`, `SECOPILOT_CLAVE_SINT_A` y
     `SECOPILOT_CLAVE_SINT_B`, con valores de ejemplo que no son secretos.
