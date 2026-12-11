# Backend de SECOPilot

Monolito modular en Python 3.12: API FastAPI, worker de la cola y harness de evaluación (ADR-008).

## Instalación

Requisitos: `uv` 0.13.12 (lo exige `[tool.uv] required-version`), `make` y `git`. `uv` descarga Python 3.12 si falta.

```bash
make setup   # desde la raíz: uv sync --locked en backend/ y pre-commit install
make test    # G0 + G1 + G4, sin servicios ni red
```

Copia `.env.example` a `.env` en la raíz y rellena lo que necesites. `.env` nunca se versiona.

## Órdenes

Todas se ejecutan desde la raíz del repositorio (ADR-008 §5.2).

| Orden | Nivel | Qué hace |
|---|---|---|
| `make setup` | | Instala dependencias con el lockfile y los hooks de pre-commit |
| `make estatico` | G0 | ruff (lint y formato), mypy estricto, import-linter y `uv lock --check` |
| `make unitarias` | G1 | Pruebas de `tests/aceptacion` y `tests/unitarias` sin red; 100 % de ramas en `dominio/` |
| `make contrato` | G4 | Documentación, marcadores y trazabilidad FR ↔ prueba |
| `make test` | G0 + G1 + G4 | Lo que debe pasar antes de abrir un PR |

Los niveles G2, G3, G5 y G6 llegan con S0-02 (Docker Compose) y S0-03 (factory y CI).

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
