# Design: valoracion-extraccion-real

## Context

Hallazgo 39 de `S1-findings.md` y decisión de MJ en la revisión del PR #96 (17-dic). ADR-008 §3.11 (cliente del modelo
con grabación y reproducción) y ADR-007 §12 (grabaciones: las genera `make grabar`, nunca se fabrican). Autorización
de `make grabar` en `backlog/sprints/S2-plan.md` §3, P7, y §4.11: lo lanza la sesión del run (modo B, la de MJ),
con su autorización en el momento, nunca un subagente.

## Public interface

- `make grabar PRUEBA="valorar_requisitos or valoracion_extraccion_real"` (objetivo existente): graba solo las pruebas
  de aceptación con `usa_modelo` que pide. Las peticiones de extracción y de validación ya tienen grabación y se
  reproducen. Si alguna faltara, el reproductor falla y el agente se para: no se graba de nuevo ninguna extracción.
- Helper nuevo del tester en `backend/tests/aceptacion/test_valorar_requisitos.py`:
  `_licitacion_publicada_grabada(contenedor, cliente_admin) -> str`. Publica la licitación de `pliego_sint_s1()` con
  `ClienteReproductor` en la extracción y la validación, descarta el requisito sembrado de S1-07 con un motivo y
  confirma los pendientes que queden (`confirmar-pendientes`). Construye siempre ese cliente con
  `Config(cliente_modelo="reproducir")`, venga lo que venga de `SECOPILOT_CLIENTE_MODELO`, para que `make grabar` no
  vuelva a grabar la extracción ni la validación. Devuelve el id de la licitación.
- El escenario nuevo vive en `test_valoracion_extraccion_real` (el nombre de la función contiene el término que
  filtra `make grabar`).
- Los dos escenarios con `usa_modelo` de `valorar-requisitos` (`existencia-y-representacion-legal` y
  `objeto-de-la-experiencia`) usan ese helper. Los escenarios sin modelo siguen con `ClienteSimulado`.

## Decisions

- Antes de grabar, el tester comprueba qué categoría trae la extracción grabada para cada requisito de S1-11b. Si el
  requisito de experiencia no sale con la categoría `experiencia`, el escenario `objeto-de-la-experiencia` dejaría de
  tener sentido: el tester se para y lo anota como hallazgo, sin cambiar la expectativa por su cuenta.
- Las grabaciones viejas de `grabaciones/valoracion/` que nadie reproduzca se borran en el mismo PR, para que la
  carpeta solo tenga lo que usan las pruebas.
- El dev quita de `backend/tests/e2e/test_flujo_empresa.py` la rama de `grabacion_faltante` y el `TODO(HITL-4)`, y
  exige `estado in VALORADOS` en los dos requisitos con evidencias.

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **Quién graba.** La sesión del run (modo B) con la autorización de MJ en el momento, como en S1 (`5d07da3`), con
   la clave en el `.env` de su máquina. Ni el `tester` ni el `dev` lo lanzan, y no se toca `.claude/**`. El commit de
   `grabaciones/**` lleva `Role: dev` y solo toca esa carpeta (S2-plan §4.11).
2. **`ClienteGrabador`.** El helper construye siempre el reproductor con `Config(cliente_modelo="reproducir")` para
   la extracción y la validación; solo la valoración usa el cliente del entorno.
3. **Pendientes.** El helper confirma los pendientes que deje la validación grabada antes de publicar.
4. **Nombre.** `test_valoracion_extraccion_real`, que `PRUEBA="valorar_requisitos or valoracion_extraccion_real"`
   selecciona.
5. **Embebedor y reordenador.** `_instalar_valorador` usa los mismos deterministas que
   `tests/e2e/worker_determinista.py`; si difieren, el dev los alinea y lo anota en `## Desviaciones`.
6. **G3.** El dev no puede lanzar G3 (Docker): lo verifica la CI del PR, y la historia no está hecha hasta que G3
   pasa en verde.
