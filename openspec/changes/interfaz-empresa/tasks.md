## 1. Tareas

- [ ] 1.1 Pantalla de catálogo y acción «Aplicar»
- [ ] 1.2 Pantalla de postulación: carga de documentos con `AvisoIA`, vínculo a requisitos, confirmar e iniciar
- [ ] 1.3 Avance por sondeo y pantalla de resultado con explicación y página citada
- [ ] 1.4 `backend/tests/e2e/test_flujo_empresa.py` (G3)
- [ ] 1.5 Flujo de empresa en `frontend/e2e/` para `make e2e-navegador` (fuera de la CI)

## 2. Lista de pruebas

Aceptación con Vitest y Testing Library en `frontend/src/**/*.test.tsx`, con la API simulada, y el id del escenario
al principio del nombre (`[interfaz-empresa:<slug>]`):

- `interfaz-empresa:aplicar-desde-el-catalogo`
- `interfaz-empresa:cargar-evidencias-y-confirmar`
- `interfaz-empresa:resultado-citado`
- `interfaz-empresa:aviso-al-cargar-evidencias`

e2e (G3, `make e2e`): `backend/tests/e2e/test_flujo_empresa.py`, el flujo completo por la API con `ClienteReproductor`.

## Contact set

- `frontend/**`
- `backend/tests/e2e/**`

## Contracts changed

none
