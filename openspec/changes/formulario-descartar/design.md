# Design: formulario-descartar

## Context

`frontend/src/pantallas/DetalleLicitacion.tsx`, componente `TablaPropuestas`: hoy pinta el `<form>` después de la
`<table>`. ADR-004 (React y Vite). Diseño común en `backlog/sprints/S2-plan.md` §4. L4 de S1: las pruebas de
aceptación de la interfaz las escribe el agente tester, en `frontend/src/aceptacion/`.

## Public interface

Lo que usan las pruebas de aceptación (Vitest y Testing Library) y el e2e de navegador:

- En la tabla `role="table"` con nombre «Propuestas de requisitos», el formulario es un `<form aria-label="Descartar
  requisito">` dentro de una fila `<tr>` con una sola celda (`colSpan` igual al número de columnas), colocada justo
  después de la fila de la propuesta. Sigue sin haber formulario fuera de la tabla.
- Controles del formulario, con los mismos nombres accesibles de hoy: el texto literal de la propuesta, el campo
  «Motivo del descarte» (`textarea`, máximo 2.000 caracteres, obligatorio) y los botones «Confirmar descarte» y
  «Cancelar».
- Foco: al abrir, en «Motivo del descarte»; al cancelar, en el botón «Descartar» de la fila.
- Filas: cada fila de propuesta lleva `data-fila="propuesta"` y la del formulario `data-fila="formulario"`. Los
  recuentos de propuestas cuentan solo `data-fila="propuesta"`.
- Datos de prueba: `crearApiFalsa({ conSesion: true, licitacion: "larga" })` en `frontend/src/aceptacion/apiFalsa.ts`
  sirve un borrador con 250 propuestas desde el fixture `fixtures/requisitos-250.json`. Los crea el tester en su
  commit de rojo, y EBI-154 los reutiliza. Reparto fijo, todas de un documento `SINT-pliego.pdf`:
  - posiciones 1, 125 y 250: `pendiente_revision`;
  - posiciones 10, 20 … 100: `descartado`;
  - del resto, las pares `validado_automaticamente` y las impares `confirmado`.
  Hasta EBI-154, la API falsa «larga» ignora `limite` y devuelve las 250.

## Decisions

- **En la fila, no desplazamiento.** Mover el formulario a la fila lo deja junto a lo que se descarta y funciona igual
  con o sin JavaScript de desplazamiento. `scrollIntoView` se descarta como única solución: jsdom no lo implementa y la
  prueba no podría comprobar nada. El navegador desplaza la vista solo al dar el foco al campo.
- **Lo visible se comprueba en el navegador.** jsdom no calcula el diseño, así que Vitest comprueba la posición en el
  DOM y el foco. Que el formulario queda en la ventana lo comprueba el e2e de navegador de EBI-154 sobre el borrador de
  250 propuestas (`toBeInViewport()`).
- El fixture `fixtures/requisitos-250.json` se genera una vez, con textos `SINT-`, y se versiona. No queda ningún
  script en el repositorio.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Quién crea el fixture.** El tester, en su commit de rojo (`frontend/src/aceptacion/**`): el fixture
   `requisitos-250.json` y la opción `licitacion: "larga"` de `crearApiFalsa`. La tarea 1.3 pasa a ser suya.
2. **Reparto del fixture.** Fijo, en «Public interface»:
   - 1, 125 y 250 pendientes;
   - 10, 20 … 100 descartadas;
   - del resto, pares validadas automáticamente e impares confirmadas.
   Todas son del documento `SINT-pliego.pdf`. EBI-154 lo usa para su filtro por estado.
3. **Script o JSON.** Se versiona el JSON, generado una vez; no hay script en el repositorio.
4. **Fila del formulario.** Lleva `data-fila="formulario"`, y las propuestas, `data-fila="propuesta"`. Los recuentos,
   el de `filasDeDatos` incluido, cuentan solo `data-fila="propuesta"`. El tester ajusta el helper en su commit.
5. **Foco y motivo.** Al cambiar de propuesta, el motivo escrito se borra. Tras «Confirmar descarte», el foco va al
   encabezado de la tabla (el `<caption>` o el título «Propuestas de requisitos», con `tabIndex={-1}`).
6. **`limite`.** Sí: hasta EBI-154, la API falsa «larga» ignora `limite` y devuelve las 250, como hace hoy
   `apiFalsa.ts`.
7. **Linear y capability.** La capability propia `formulario-descartar` se acepta, en lugar de un escenario en
   `interfaz-administracion`. Fabián saca el issue de *Triage*, y la estimación (2) ya está en Linear.
