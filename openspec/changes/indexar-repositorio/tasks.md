## 1. Tareas

- [ ] 1.1 Extra `modelos` con sentence-transformers 6.3.0, torch 2.15.0 y transformers 5.24.1 (`uv add --optional modelos`)
- [ ] 1.2 `Embebedor`, `EmbebedorBgeM3` y `EmbebedorDeterminista`
- [ ] 1.3 Troceado parent-child y `IndiceFragmentos` (Qdrant y memoria) con `owner_id` de palabra clave
- [ ] 1.4 Etapa `indexacion` tras `lectura` en el ámbito `repositorio`
- [ ] 1.5 PR con `## Evaluación local` (HITL-4): indexar los certificados de la comprobación local con bge-m3

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_indexar_repositorio.py`, con `@pytest.mark.scenario` y
`@pytest.mark.fr("FR-11")` (indexación) o `fr("FR-27")` (aislamiento), con `EmbebedorDeterminista`:

- `indexar-repositorio:certificados-indexados` → FR-11
- `indexar-repositorio:pagina-sin-texto-no-indexada` → FR-11
- `indexar-repositorio:indexacion-fallida` → FR-11
- `indexar-repositorio:busqueda-de-la-propia-empresa` → FR-11
- `indexar-repositorio:busqueda-de-otra-empresa` → FR-27

Integración (G2, del dev): Qdrant real con dos empresas.

## Contact set

- `backend/src/secopilot/ia/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/dominio/**`
- `backend/alembic/versions/**`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/openapi.json`

## Contracts changed

- `Documento` del repositorio: estado `indexacion_fallida` y campo opcional `fragmentos`
