# Gate de calidad de ADR-008 §5.2. Único Makefile, en la raíz; entra en backend/ cuando hace falta.
# make test = G0 + G1 + G4: no necesita servicios ni red.
# Los niveles G2, G3, G5 y G6 se añaden con S0-02 y S0-03.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
BACKEND := backend
UV := uv run --locked

# pytest devuelve 5 cuando no recoge pruebas: el nivel termina en verde y lo indica.
define pytest_tolerante
	cd $(BACKEND) && { $(1) || { rc=$$?; if [ $$rc -eq 5 ]; then echo "AVISO: el nivel no tiene pruebas todavía"; else exit $$rc; fi; }; }
endef

.PHONY: setup test estatico unitarias contrato spike-extraccion spike-secop

setup:
	cd $(BACKEND) && uv sync --locked
	cd $(BACKEND) && $(UV) pre-commit install

test: estatico unitarias contrato

estatico:
	cd $(BACKEND) && $(UV) ruff check .
	cd $(BACKEND) && $(UV) ruff format --check .
	cd $(BACKEND) && $(UV) mypy
	cd $(BACKEND) && $(UV) lint-imports
	cd $(BACKEND) && uv lock --check

unitarias:
	$(call pytest_tolerante,$(UV) coverage run -m pytest tests/aceptacion tests/unitarias --disable-socket --allow-unix-socket)
	cd $(BACKEND) && $(UV) coverage report --include="src/secopilot/dominio/*" --fail-under=100
	cd $(BACKEND) && $(UV) coverage report

contrato:
	$(call pytest_tolerante,$(UV) pytest tests/contrato --disable-socket --allow-unix-socket)

# Spike S0-06: Claude Haiku 5.5 sobre las páginas 10-19 del pliego de CO1.NTC.10633812 (SECOPILOT_GOLD_DIR).
# Necesita ANTHROPIC_API_KEY en .env y lo lanza un ingeniero. pdfplumber (ADR-005) solo para el spike.
spike-extraccion:
	cd $(BACKEND) && $(UV) --with pdfplumber==0.11.11 python ../spikes/extraccion/extraer.py

# Spike S0-07: consulta SECOP II (datos.gov.co, p6dx-8zbt) y escribe docs/spikes/secop-ficha.md. Necesita red.
spike-secop:
	cd $(BACKEND) && $(UV) python ../spikes/secop/consultar_ficha.py
