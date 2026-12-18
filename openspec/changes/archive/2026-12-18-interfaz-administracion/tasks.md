## 1. Tareas

- [x] 1.1 Proyecto Vite con las versiones de P5 y `package-lock.json`; proxy de `/api` al backend
- [x] 1.2 Cliente de la API con la cookie y `X-Requested-With: secopilot-web`
- [x] 1.3 Pantallas de inicio de sesión, listado, nueva licitación y detalle del borrador
- [x] 1.4 Avance por sondeo, tabla de propuestas, filtro, confirmar todos, descartar con motivo y publicar
- [x] 1.5 `AvisoIA` en toda carga
- [x] 1.6 Playwright en `frontend/e2e/` para `make e2e-navegador` (fuera de la CI)

## 2. Lista de pruebas

Aceptación con Vitest y Testing Library en `frontend/src/**/*.test.tsx`, con la API simulada, y el id del escenario
al principio del nombre (`[interfaz-administracion:<slug>]`):

- `interfaz-administracion:ruta-sin-sesion`
- `interfaz-administracion:tras-cerrar-sesion`
- `interfaz-administracion:crear-y-adjuntar`
- `interfaz-administracion:tabla-de-propuestas`
- `interfaz-administracion:resolver-y-publicar`
- `interfaz-administracion:aviso-al-adjuntar`

G3 (ingeniero o CI, `make e2e`): `backend/tests/e2e/test_flujo_administracion.py`, con el `conftest.py` de e2e que crea esta historia.

e2e de navegador (ingeniero, `make e2e-navegador`): el flujo de administración contra la API real.

## Contact set

- `frontend/**`
- `backend/tests/e2e/**`

## Contracts changed

none
