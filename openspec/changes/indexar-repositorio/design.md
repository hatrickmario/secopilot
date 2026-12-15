# Design: indexar-repositorio

## Context

ADR-003 §2.2 (troceado, bge-m3, Qdrant con denso y BM25 en español, filtro `owner_id`) y ADR-008 §3.4 (payload) y
§3.7 (etapa `indexacion`). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `secopilot.ia.embebedor.Embebedor(Protocol)`: `embeber(textos: list[str]) -> list[list[float]]`.
  `EmbebedorBgeM3` (real) y `EmbebedorDeterminista` (vector derivado de un hash del texto, ADR-008 §3.11).
- `secopilot.persistencia.indice.IndiceFragmentos`: `escribir(fragmentos, *, owner_id)` y
  `buscar(texto, *, owner_id, doc_ids=None, limite=30) -> list[Fragmento]`. `Fragmento`: `id`, `doc_id`, `pagina`,
  `texto`, `padre_id`, `puntuacion`. Implementaciones: Qdrant y en memoria.
- `Documento` del repositorio añade el estado `indexacion_fallida` y `fragmentos: int`.

## Decisions

- bge-m3 se carga con sentence-transformers 6.3.0, torch 2.15.0 y transformers 5.24.1, las versiones medidas en el
  spike S0-04 (`docs/spikes/memoria-32gb.md`). Van en un extra opcional `modelos` de `backend/pyproject.toml`
  (`uv sync --extra modelos`), para que la CI y `make test` no descarguen torch: las pruebas usan
  `EmbebedorDeterminista`. `EmbebedorBgeM3` importa sentence-transformers dentro de la función, y falla con un
  mensaje claro si falta el extra. Cambia `uv.lock`; no es un paquete de `ai_sensitive_packages`, pero la historia ya
  es HITL-4 por `ia/**`.
- Las pruebas de G1 y G2 usan `EmbebedorDeterminista`; el modelo real solo se usa en producción y en la evaluación.
- La búsqueda del escenario «otra empresa» se hace por la API interna del servicio, porque no hay ruta pública de
  búsqueda en este sprint.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Búsqueda en S1-09b.**
   - `buscar` devuelve las dos ramas de ADR-003 por separado, sin fusionar: `ResultadoBusqueda(densa: list[Hit],
     lexica: list[Hit])`.
   - La rama léxica usa un vector disperso que calcula el cliente: tokens en minúsculas sin tildes, con el id de
     cada término sacado de un hash. En Qdrant va con `modifier: idf`.
   - En memoria, la rama léxica es un BM25 propio de unas 30 líneas, sin dependencias.
   - El escenario «el primer resultado es el fragmento que lo contiene» se comprueba sobre la rama léxica. La fusión
     es de S1-11b.
2. **Troceado.**
   - El padre es la página. Los hijos son grupos de líneas consecutivas de hasta 800 caracteres, sin solape, y cada
     fila de tabla es un hijo.
   - Solo se indexan los hijos, con este payload: `{owner_id, owner_type: "empresa", documento_id, pagina, level:
     "hijo", padre_id: "<documento_id>:<pagina>", texto}`.
   - El id de cada hijo es `uuid5(documento_id, f"{pagina}:{orden}")`.
3. **Encadenado.** Lo hace la cola (`cola-trabajos`, respuesta 4). En el ámbito `repositorio`, `ambito_id` es el
   `owner_id` de la empresa y la unidad es el `documento_id`.
4. **Nombres y migración.**
   - Se usa un solo nombre: `secopilot.persistencia.indice.IndiceFragmentos` (`Protocol`), con `indexar(fragmentos)`,
     `borrar(documento_id)` y `buscar(texto, *, owner_id, doc_ids=None, limite=30) -> ResultadoBusqueda`.
   - No hay función de servicio en S1-09b.
   - `Documento.fragmentos` se guarda en una columna, así que `backend/alembic/versions/**` entra en el Contact set.
   - La colección es `Config.qdrant_coleccion` (`fragmentos`). La dimensión la da `Embebedor.dimension` (1.024 en el
     determinista y en bge-m3).
5. **FR.** Las pruebas llevan FR-11 y FR-27. La etiqueta FR-03 sale de EBI-131.
6. **Evaluación local (HITL-4).** Es la fila `S1-09b-indexacion` de `eval/comprobaciones-locales.md`, con fragmentos
   por documento, páginas sin fragmentos, segundos por página y memoria máxima del embebedor real.
