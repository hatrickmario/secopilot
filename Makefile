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

.PHONY: spike-ocr setup test estatico unitarias contrato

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

# Spike S0-05: tiempo y fidelidad del OCR (PaddleOCR-VL 1.6 sobre llama.cpp y Tesseract de referencia). Necesita
# SECOPILOT_GOLD_DIR, llama-server y tesseract; lo lanza un ingeniero en el Mac. Entorno aparte, fuera del lock.
SPIKE_TESSDATA ?= $(HOME)/.cache/secopilot/tessdata_best
spike-ocr:
	SPIKE_TESSDATA=$(SPIKE_TESSDATA) uv run --no-project --python 3.12 --with paddlepaddle==3.3.1 \
		--with "paddleocr[doc-parser]==3.8.0" --with pypdfium2==5.15.2 --with pdfplumber==0.11.11 \
		--with psutil==7.2.2 python spikes/ocr/medir_ocr.py
