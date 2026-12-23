## 1. Tareas

- [x] 1.1 `TablaPropuestas`: el formulario de descarte en una fila tras la propuesta, con un solo formulario abierto
- [x] 1.2 Foco en «Motivo del descarte» al abrir y en el botón «Descartar» de la fila al cancelar
- [x] 1.3 (tester, commit de rojo) Fixture `frontend/src/aceptacion/fixtures/requisitos-250.json` con el reparto de `design.md` y opción `licitacion: "larga"` de `crearApiFalsa`
- [ ] 1.4 `make frontend-test` y `make e2e-navegador` (este, un ingeniero) en verde
  - `frontend-test`: en verde (30 pruebas, `tsc --noEmit` y `vite build`). `e2e-navegador`: pendiente, lo lanza un ingeniero
- [x] 1.5 `data-fila="propuesta"` y `data-fila="formulario"` en las filas; foco al encabezado de la tabla tras confirmar el descarte

## 2. Lista de pruebas

Aceptación con Vitest y Testing Library en `frontend/src/aceptacion/descartar.test.tsx`, con la API simulada y el id
del escenario al principio del nombre del caso (`[formulario-descartar:<slug>]`). Las escribe el agente tester (L4).

- `formulario-descartar:descartar-en-una-tabla-larga`
- `formulario-descartar:cambiar-de-propuesta`
- `formulario-descartar:cancelar-el-descarte`
- `formulario-descartar:confirmar-el-descarte-desde-la-fila`

e2e de navegador (ingeniero, `make e2e-navegador`): el flujo de `frontend/e2e/flujo-administracion.spec.ts` sigue en
verde. Que el formulario queda en la ventana en una tabla larga lo comprueba EBI-154 (`tabla-requisitos-completa`).

## Contact set

- `frontend/src/pantallas/DetalleLicitacion.tsx`
- `frontend/src/aceptacion/**`
- `frontend/src/estilos.css`

## Contracts changed

none

## Desviaciones

Ninguna. El foco tras confirmar va al título `<h2>` «Propuestas de requisitos», una de las dos opciones de `design.md`.
