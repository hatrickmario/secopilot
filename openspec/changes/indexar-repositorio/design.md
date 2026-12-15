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
