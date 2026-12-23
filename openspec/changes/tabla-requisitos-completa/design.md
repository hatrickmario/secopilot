# Design: tabla-requisitos-completa

## Context

- Interfaz: `frontend/src/api/cliente.ts` (`listarRequisitos`) y `frontend/src/pantallas/DetalleLicitacion.tsx`
  (`TablaPropuestas`).
- API: `GET /api/v1/licitaciones/{l}/requisitos` con `limite` de 1 a 200, `desplazamiento` y `estado_revision`; ya
  devuelve `total`.
- e2e: `backend/tests/e2e/conftest.py` (API y worker como subprocesos sobre `compose.test.yml`) y
  `frontend/e2e/flujo-administracion.spec.ts`.
- Diseño común en `backlog/sprints/S2-plan.md` §4.9 (sembrado). Decisión P10 del planning: el caso de más de 200 se
  siembra en la base de datos, sin modelo ni grabación. Va después de EBI-153 (`formulario-descartar`) en el lote 2, y
  reutiliza su fixture de 250 propuestas.

## Public interface

**Interfaz**

- `listarRequisitos(id: string, estado?: EstadoRevision): Promise<Lista<Requisito>>`: pide páginas de 200 con
  `desplazamiento` creciente hasta reunir `total` elementos, o hasta que una página llega vacía. Devuelve
  `{ elementos, total }`, con el `total` de la última respuesta. Sustituye a la firma `(id, soloPendientes)`.
- `confirmarRequisito(id: string, requisitoId: string): Promise<Requisito>`: `PATCH …/requisitos/{r}` con
  `{"accion": "confirmar"}`.
- En el detalle:
  - selector `<select aria-label="Estado de revisión">` con las opciones «Todos», «Validado automáticamente»,
    «Pendiente de revisión», «Confirmado» y «Descartado» (etiquetas de `etiquetas.ts`); sustituye a la casilla «Solo
    pendientes»;
  - encima de la tabla, `<p role="status" aria-label="Recuento de propuestas">` con «N de total», o «Cargando
    propuestas…» mientras falta alguna página;
  - en cada propuesta pendiente, el botón «Confirmar» junto a «Descartar»;
  - cada fila de propuesta lleva `data-fila="propuesta"` (EBI-153); los recuentos y las pruebas cuentan solo esas
    filas.
- Fixture: `crearApiFalsa({ conSesion: true, licitacion: "larga" })` de EBI-153, que ahora atiende `limite`,
  `desplazamiento` y `estado_revision` como la API. Con `retenerPagina: 2` devuelve además `soltarPagina()`, y la página 2 no
  llega hasta que la prueba la suelta (escenario «Recuento mientras carga»).

**e2e (`backend/tests/e2e/sembrado.py`, no protegido)**

- `@dataclass(frozen=True) class LicitacionSembrada: licitacion_id: UUID; codigo: str; documento_id: UUID`.
- `sembrar_licitacion_con_requisitos(config: Config, *, n: int = 250, estados: Mapping[str, int] | None = None)
  -> LicitacionSembrada`. Crea, con inserciones de SQLAlchemy Core:
  - un borrador con un código `SINT-E2E-<8 hex>` y una ficha `SINT-`;
  - un documento `SINT-pliego-250.pdf` en estado procesado, con sus bloques;
  - `n` requisitos con texto `SINT-requisito-<n>`.
  `estados` reparte los estados de revisión, incluidas decisiones `confirmado` y `descartado` en
  `decisiones_requisito`. Por defecto: 100 validados automáticamente, 80 pendientes, 50 confirmados y 20 descartados.
  Escribe con SQLAlchemy Core sobre las tablas, sin tipos de dominio (S2-plan §4.11). Inserta además trabajos `hecho`
  de `lectura` y `extraccion` del documento, para que su estado sea `procesado`, y sube un original `SINT-` a S3, para
  que la reconciliación de S2-08 no lo encole.
- CLI para el e2e de navegador: `uv run python -m tests.e2e.sembrado licitacion-con-requisitos [--n 250]` lee la
  `Config` del entorno (la que exporta el `Makefile` desde `.env`) e imprime en una línea el JSON de
  `LicitacionSembrada`.
- `Aplicacion` (`backend/tests/e2e/conftest.py`) añade `config: Config`, la de la API y el worker de la prueba, para
  sembrar en su misma base. Se construye con `Config(_env_file=None, **_entorno)`: G3 no lee `.env`.
- `backend/tests/e2e/test_requisitos_total.py`: el e2e de API (G3) de MJ, punto 2.
- `frontend/e2e/tabla-requisitos.spec.ts`: el e2e de navegador de MJ, punto 1. Siembra con la CLI de arriba
  (`child_process.execFileSync`, desde `backend/`) y lee el `total` con `page.request`, que reutiliza la sesión.

## Decisions

- **Cargar todas las páginas en el cliente** en lugar de paginar la tabla: los pliegos reales dan unas 380
  propuestas, y «Confirmar pendientes» decide sobre todas, así que administración tiene que poder verlas. Paginar la
  tabla queda para S3-07, con los filtros.
- **El selector sustituye a la casilla.** MJ pide el recuento por cada estado de revisión, y una casilla solo da dos.
  El escenario `interfaz-administracion:tabla-de-propuestas` («puede filtrar las pendientes») se sigue cumpliendo. El
  tester ajusta `frontend/src/aceptacion/flujo.test.tsx` en su commit `Role: tester`, y el dev ajusta
  `frontend/e2e/flujo-administracion.spec.ts`, que usaban la casilla.
- **Sembrar, no grabar** (P10). El borrador sembrado no pasa por el worker: el e2e mide la lectura y el recuento, no la
  extracción.
- El e2e de navegador comprueba también lo que dejó EBI-153 en una tabla de 250: al pulsar «Descartar» en la última
  propuesta pendiente, el formulario queda en la ventana (`toBeInViewport()`).

## Respuestas de la lectura en frío (DoR, 19-dic)

1. **`trace` (bloqueante).** El check solo lee el JUnit de G1 y de Vitest (S2-plan §4.11). Los dos escenarios que solo
   se prueban en G3 o en el navegador salen de la spec y pasan a `tasks.md` §2 como verificación del dev: el
   requisito «Lo que se ve coincide con la API y con la base de datos». Las pruebas e2e no llevan marcador `scenario`.
2. **Documento sembrado procesado (bloqueante).** `sembrado.py` inserta trabajos `hecho` de `lectura` y `extraccion`
   del documento (estado `procesado`) y sube un original `SINT-` a S3. Así la reconciliación de S2-08 no lo encola.
3. **`sembrado.py` y el lote 1 (bloqueante).** Escribe con SQLAlchemy Core sobre las tablas, sin tipos de dominio
   (S2-plan §4.11), y mypy no lo ata a `Bloque`, `Requisito` ni `huella_requisito`. Las migraciones del lote 1 añaden
   columnas que admiten nulos o llevan valor por defecto. La historia que no pueda cumplirlo toca `sembrado.py`.
4. **Repositorios.** No se usan: inserciones de Core en las tablas, con la huella calculada como en `master`.
5. **Selector de filas.** `data-fila="propuesta"` (EBI-153) en Vitest y en Playwright; ni la cabecera ni la fila del
   formulario cuentan.
6. **Recuento mientras carga.** La tabla no pinta nada hasta reunir `total`, y hay un solo «Cargando propuestas…», el
   del `role="status"`; se quita el `<p>` de `TablaPropuestas`. La API falsa retiene la página 2 con la opción
   `retenerPagina: 2` de `crearApiFalsa`, que devuelve además una función para soltarla.
7. **Filtro activo al decidir.** Se vuelve a pedir la lista con el mismo filtro: la fila sale del filtro y el
   recuento cambia.
8. **Contact set.** Se añaden `frontend/src/api/cliente.test.ts` (firma nueva de `listarRequisitos`) y
   `frontend/src/etiquetas.ts` («Todos»).
9. **`Config` en G3.** `Config(_env_file=None, **_entorno)`, con los valores de `_entorno` del `conftest.py` de e2e.
10. **Playwright.** `getByRole("button", { name: "Confirmar", exact: true })` dentro de la fila. Los borradores
    `SINT-E2E-…` que deja el sembrado en la base de desarrollo se aceptan: los limpia `make down`.
11. **Linear.** Fabián lo saca de *Triage*; la estimación (3) ya está en Linear. Depende del fixture de EBI-153 por el
    orden del lote 2, sin relación de bloqueo.
