# Backend de SECOPilot

Monolito modular en Python 3.12: API FastAPI, worker de la cola y harness de evaluación (ADR-008).

## Instalación

Requisitos: `uv` 0.13.12 (lo exige `[tool.uv] required-version`), `make`, `git` y Docker con Compose v2 (para `make up`). `uv` descarga Python 3.12 si falta.

```bash
make setup   # desde la raíz: uv sync --locked en backend/ y pre-commit install
make test    # G0 + G1 + G4, sin servicios ni red
```

Copia `.env.example` a `.env` en la raíz y rellena lo que necesites. `.env` nunca se versiona.

## Órdenes

Todas se ejecutan desde la raíz del repositorio (ADR-008 §5.2).

| Orden | Nivel | Qué hace |
|---|---|---|
| `make setup` | | Instala dependencias con el lockfile y los hooks de pre-commit. El modelo bge-m3 (`uv sync --extra modelos`: sentence-transformers, torch y transformers) es opcional y solo lo usan producción y la evaluación local |
| `make estatico` | G0 | ruff (lint y formato), mypy estricto, import-linter y `uv lock --check` |
| `make unitarias` | G1 | Pruebas de `tests/aceptacion` y `tests/unitarias` sin red; 100 % de ramas en `dominio/` |
| `make integracion` | G2 | Levanta `compose.test.yml` (tmpfs, puertos 13306, 17070 y 16333; MLflow en 15050 solo con el perfil `observabilidad`) y ejecuta `tests/integracion` |
| `make e2e` | G3 | `tests/e2e` sobre los mismos servicios de prueba; `make abajo-test` los apaga |
| `make contrato` | G4 | Documentación, marcadores y trazabilidad FR ↔ prueba |
| `make auditoria` | G5 | `pip-audit` del lockfile y `gitleaks` de los commits desde `BASE` (por defecto `origin/master`); necesita red y gitleaks 8.30.1 |
| `make herramientas` | | Pruebas de los scripts de los checks de la factory (`tools/tests`) |
| `make test` | G0 + G1 + G4 | Lo que debe pasar antes de abrir un PR (incluye `make herramientas`) |
| `make gate` | G0 a G5 | `make test` más G2, G3 y G5 |
| `make up` / `make down` | | Levanta (hasta «healthy») o detiene MariaDB, Versity S3 y Qdrant de `compose.yml`; `make up-observabilidad` añade MLflow (ADR-009). Los datos viven en volúmenes |
| `make humo` | G6 (servicios) | Comprueba los servicios: objeto S3 con SHA-256, fila en MariaDB y búsqueda filtrada por `owner_id` en Qdrant |
| `make humo-observabilidad` | G6 (servicios) | Lo mismo y, con `make up-observabilidad`, una traza OTLP enviada a MLflow y recuperada por su id |
| `make humo-persistencia` | | Tras `make down && make up`, exige que los datos del último `make humo` sigan ahí (con `OBSERVABILIDAD=1`, también las trazas de MLflow) |

Los niveles G2, G3 y G5 llegan con S0-03 (factory y CI). G6 completo, con la API, el worker y el harness, llega con S1-12 y S1-14.
`compose.test.yml` levanta los mismos servicios en tmpfs y en otros puertos (13306, 17070, 16333; 15050 para MLflow con el perfil `observabilidad`) para G2 y G3.

## Convenciones

- Estructura y fronteras entre capas: ADR-008 §3.15. `import-linter` las comprueba en G0.
- Nombres de dominio, rutas, campos y columnas en español sin tildes ni eñes (ADR-008 §3.6).
- La configuración de calidad vive en archivos propios (`ruff.toml`, `mypy.ini`, `pytest.ini`, `.coveragerc`,
  `.importlinter`), protegidos por la factory (ADR-007 §8.5).
- Cada prueba de aceptación lleva `@pytest.mark.fr("FR-NN")` y `@pytest.mark.scenario("<change>:<slug>")`.
  Son los únicos marcadores propios junto con `usa_modelo`.
- `tests/aceptacion/requisitos.yaml` lista los FR del PRD con su prioridad. Pasar `trazabilidad_bloqueante`
  a `true` es un PR propio de una persona.
- Ningún documento real entra en el repositorio. Los sintéticos empiezan por `SINT-` (ADR-008 §3.13). El gold set
  vive en la carpeta local indicada en `SECOPILOT_GOLD_DIR`.
