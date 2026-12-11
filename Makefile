# Gate de calidad de ADR-008 §5.2. Único Makefile, en la raíz; entra en backend/ cuando hace falta.
# make test = G0 + G1 + G4: no necesita servicios ni red.
# make up / down / humo levantan y comprueban los servicios de compose.yml (S0-02).
# Los niveles G2, G3 y G5 se añaden con S0-03; G6 completo (API, worker y harness) con S1-12 y S1-14.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
BACKEND := backend
UV := uv run --locked

# Credenciales de desarrollo: .env si existe; si no, los valores sin secretos de .env.example.
ENV_FILE := $(if $(wildcard .env),.env,.env.example)
include $(ENV_FILE)
export
COMPOSE := docker compose --env-file $(ENV_FILE)

# pytest devuelve 5 cuando no recoge pruebas: el nivel termina en verde y lo indica.
define pytest_tolerante
	cd $(BACKEND) && { $(1) || { rc=$$?; if [ $$rc -eq 5 ]; then echo "AVISO: el nivel no tiene pruebas todavía"; else exit $$rc; fi; }; }
endef

.PHONY: spike-memoria setup test estatico unitarias contrato up down humo humo-persistencia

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

up:
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

# G6, parte de servicios: S3, MariaDB, Qdrant y Phoenix. La API, el worker y el harness llegan con S1-12 y S1-14.
humo:
	cd $(BACKEND) && $(UV) python ../tools/humo.py

# Tras `make down && make up`: exige que los datos de la corrida anterior de `make humo` sigan ahí.
humo-persistencia:
	cd $(BACKEND) && $(UV) python ../tools/humo.py --verificar-persistencia

# Spike S0-04: memoria del stack completo (contenedores, bge-m3, reranker y OCR). Necesita `make up` y
# SECOPILOT_GOLD_DIR en .env; lo lanza un ingeniero en el Mac. Dependencias solo del spike, fuera del lock.
SPIKE_MEMORIA_DEPS := --with torch==2.15.0 --with sentence-transformers==6.3.0 --with transformers==5.24.1 \
	--with psutil==7.2.2 --with pdfplumber==0.11.11
# OCR en un entorno aparte (PaddlePaddle no entra en el lock del backend); necesita llama-server (llama.cpp).
SPIKE_OCR_ENTORNO := uv run --no-project --python 3.12 --with paddlepaddle==3.3.1 \
	--with "paddleocr[doc-parser]==3.8.0" --with pypdfium2==5.15.2
spike-memoria:
	cd $(BACKEND) && $(UV) $(SPIKE_MEMORIA_DEPS) python ../spikes/memoria/medir.py \
		--ocr '$(SPIKE_OCR_ENTORNO) python ../spikes/memoria/ocr_dos_paginas.py'

