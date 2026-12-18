## 1. Tareas

- [x] 1.1 Extra `modelos` con sentence-transformers 6.3.0, torch 2.15.0 y transformers 5.24.1 (`uv add --optional modelos`)
- [x] 1.2 `Embebedor`, `EmbebedorBgeM3` y `EmbebedorDeterminista`
- [x] 1.3 Troceado parent-child y `IndiceFragmentos` (Qdrant y memoria) con `owner_id` de palabra clave
- [x] 1.4 Etapa `indexacion` tras `lectura` en el ámbito `repositorio`
- [x] 1.5 PR con `## Evaluación local` (HITL-4): indexar los certificados de la comprobación local con bge-m3 (close de S1: «Evaluación local» de #70)
- [x] 1.6 Versión de la ejecución del ámbito `repositorio` por carga (`siguiente_version`; las etapas encadenadas la heredan)
- [x] 1.7 Reindexar escribe primero los puntos nuevos y después borra los que sobran (`borrar_salvo`)
- [x] 1.8 El worker borra del índice los puntos de un documento retirado al cerrar la indexación
- [x] 1.9 Carga de bge-m3 con cerrojo y doble comprobación
- [x] 1.10 Barrera de aislamiento para `IndiceFragmentos*`, índices de payload `owner_type` y `level`, `IndiceFragmentosQdrant.desde_config`
- [x] 1.11 Despacho exhaustivo de `ResultadoEtapa` (`match` con `assert_never`, `TIPOS_DE_RESULTADO = get_args(...)`)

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

Tocados además de lo anterior, ya en la rama (se declaran aquí por transparencia, no son un cambio de contrato):

- `backend/src/secopilot/config.py`: `qdrant_url` y `qdrant_coleccion`
- `.env.example`: `SECOPILOT_QDRANT_URL` y `SECOPILOT_QDRANT_COLECCION`
- `backend/README.md`: nota sobre Qdrant y el extra `modelos`

## Contracts changed

- `Documento` del repositorio: estado `indexacion_fallida` y campo opcional `fragmentos`
