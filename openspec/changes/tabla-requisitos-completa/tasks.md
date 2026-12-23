## 1. Tareas

- [ ] 1.1 `listarRequisitos` con todas las páginas y el filtro por estado; `confirmarRequisito`
- [ ] 1.2 Recuento «N de total», selector «Estado de revisión» y botón «Confirmar» por propuesta pendiente
- [ ] 1.3 `crearApiFalsa` atiende `limite`, `desplazamiento` y `estado_revision` con el fixture de 250 propuestas
- [ ] 1.4 `backend/tests/e2e/sembrado.py` (función y CLI) y `config` en `Aplicacion`
- [ ] 1.5 `backend/tests/e2e/test_requisitos_total.py` y `frontend/e2e/tabla-requisitos.spec.ts`
- [ ] 1.6 Ajustar `frontend/e2e/flujo-administracion.spec.ts` al selector

## 2. Lista de pruebas

Aceptación con Vitest y Testing Library en `frontend/src/aceptacion/tabla-requisitos.test.tsx`, con la API simulada y
el id del escenario al principio del nombre (`[tabla-requisitos-completa:<slug>]`). Las escribe el agente tester (L4),
que también ajusta en `flujo.test.tsx` el filtro de pendientes al selector.

- `tabla-requisitos-completa:mas-de-200-propuestas`
- `tabla-requisitos-completa:filtro-por-estado-de-revision`
- `tabla-requisitos-completa:recuento-mientras-carga`
- `tabla-requisitos-completa:confirmar-uno-desde-la-tabla`

Verificación del dev, sin marcador `scenario` (`trace` solo lee G1 y Vitest, S2-plan §4.11). Criterio de MJ del
18-dic: lo que se ve coincide con la API y con la base de datos.

- G3 (CI y `make e2e`), `backend/tests/e2e/test_requisitos_total.py`: el e2e de API siembra un borrador con 250
  requisitos en varios estados y pide `GET …/requisitos` sin filtro y por cada estado. Cada `total` es igual al
  recuento en MariaDB de `requisitos` unidos a `decisiones_requisito` con `COALESCE(decision.estado,
  estado_revision)`, y recorrer las páginas devuelve ese número de elementos sin repetir ninguno.
- e2e de navegador (ingeniero, `make e2e-navegador`), `frontend/e2e/tabla-requisitos.spec.ts`: sobre el borrador
  sembrado, sin filtro y con cada estado, el número de filas `data-fila="propuesta"` es el `total` de
  `GET …/requisitos` leído con `page.request`, y la pantalla muestra ese «N de total». Además, al pulsar «Descartar»
  en la última propuesta pendiente, el formulario queda en la ventana (`toBeInViewport()`, EBI-153). Es la primera
  historia de interfaz del sprint: adelanta el e2e de navegador (L9).

## Contact set

- `frontend/src/api/cliente.ts`
- `frontend/src/api/cliente.test.ts`
- `frontend/src/etiquetas.ts`
- `frontend/src/pantallas/DetalleLicitacion.tsx`
- `frontend/src/aceptacion/**`
- `frontend/e2e/**`
- `frontend/src/estilos.css`
- `backend/tests/e2e/sembrado.py`
- `backend/tests/e2e/conftest.py`
- `backend/tests/e2e/test_requisitos_total.py`

## Contracts changed

none

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
