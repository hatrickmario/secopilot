# Gate de calidad de ADR-008 §5.2. Único Makefile, en la raíz; entra en backend/ cuando hace falta.
# make test = G0 + G1 + G4: no necesita servicios ni red.
# make up / down / humo levantan y comprueban los servicios de compose.yml (S0-02).
# make gate = G0 a G5 (S0-03). G6 completo (API, worker y harness) llega con S1-12 y S1-14.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
BACKEND := backend
UV := uv run --locked

# Credenciales de desarrollo: .env si se puede leer; si no, los valores sin secretos de .env.example. Dentro del
# sandbox de Bash de Claude Code (make proteger-gold) .env no se puede leer y make usa .env.example.
ENV_FILE := $(if $(shell test -r .env && echo si),.env,.env.example)
include $(ENV_FILE)
export
COMPOSE := docker compose --env-file $(ENV_FILE)
# Servicios de prueba de G2 y G3: credenciales fijas y datos en tmpfs; `make abajo-test` los apaga.
COMPOSE_TEST := docker compose -f $(CURDIR)/compose.test.yml
# Base de los commits nuevos que revisa gitleaks en G5; la integración continua pasa la del PR.
BASE ?= origin/master
# Argumentos extra de pytest en G1 (la integración continua añade --junitxml para el check trace).
PYTEST_EXTRA ?=
# Lista de dependencias exportada para pip-audit en G5; se sobrescribe en cada corrida.
REQ_AUDITORIA ?= /tmp/secopilot-auditoria-req.txt

# pytest devuelve 5 cuando no recoge pruebas: el nivel termina en verde y lo indica.
define pytest_tolerante
	cd $(BACKEND) && { $(1) || { rc=$$?; if [ $$rc -eq 5 ]; then echo "AVISO: el nivel no tiene pruebas todavía"; else exit $$rc; fi; }; }
endef

.PHONY: setup test gate estatico unitarias integracion e2e contrato auditoria herramientas abajo-test up down humo humo-persistencia up-observabilidad humo-observabilidad proteger-gold spike-extraccion spike-secop spike-memoria spike-ocr

setup:
	cd $(BACKEND) && uv sync --locked
	cd $(BACKEND) && $(UV) pre-commit install

test: estatico unitarias contrato herramientas

gate: test integracion e2e auditoria

estatico:
	cd $(BACKEND) && $(UV) ruff check .
	cd $(BACKEND) && $(UV) ruff format --check .
	cd $(BACKEND) && $(UV) mypy
	cd $(BACKEND) && $(UV) lint-imports
	cd $(BACKEND) && uv lock --check
	cd $(BACKEND) && $(UV) ruff check ../tools ../.claude/hooks
	cd $(BACKEND) && $(UV) ruff format --check ../tools ../.claude/hooks
	cd $(BACKEND) && $(UV) mypy ../tools ../.claude/hooks

unitarias:
	$(call pytest_tolerante,$(UV) coverage run -m pytest tests/aceptacion tests/unitarias --disable-socket --allow-unix-socket $(PYTEST_EXTRA))
	cd $(BACKEND) && $(UV) coverage report --include="src/secopilot/dominio/*" --fail-under=100
	cd $(BACKEND) && $(UV) coverage report

integracion:
	$(COMPOSE_TEST) up -d --wait
	$(call pytest_tolerante,$(UV) pytest tests/integracion --allow-hosts=127.0.0.1)

# Usa los mismos servicios que G2; `up` no los reinicia si ya están arriba.
e2e:
	$(COMPOSE_TEST) up -d --wait
	$(call pytest_tolerante,$(UV) pytest tests/e2e --allow-hosts=127.0.0.1)

abajo-test:
	$(COMPOSE_TEST) down --volumes

contrato:
	$(call pytest_tolerante,$(UV) pytest tests/contrato --disable-socket --allow-unix-socket)

# G5. Necesita red (base de vulnerabilidades) y gitleaks 8.30.1 en el PATH.
auditoria:
	cd $(BACKEND) && uv export --locked --all-groups --no-emit-project --format requirements-txt -o $(REQ_AUDITORIA) >/dev/null
	uvx pip-audit@2.10.1 -r $(REQ_AUDITORIA) --require-hashes --disable-pip
	gitleaks git --redact --log-opts="$(BASE)..HEAD" .

# Pruebas de los scripts de las compuertas (tools/) y de los hooks de .claude/hooks.
herramientas:
	cd $(BACKEND) && $(UV) pytest -p no:cacheprovider -c /dev/null --rootdir ../tools --confcutdir ../tools ../tools/tests -q

# Aísla la carpeta de SECOPILOT_GOLD_DIR en .claude/settings.local.json: deny y sandbox de Bash (S0-14, V8).
proteger-gold:
	python3 tools/proteger_gold.py

up:
	$(COMPOSE) up -d --wait

# Añade MLflow (perfil `observabilidad`, ADR-009 §4.1), apagado por defecto.
up-observabilidad:
	$(COMPOSE) --profile observabilidad up -d --wait

down:
	$(COMPOSE) --profile observabilidad down

# G6, parte de servicios: S3, MariaDB y Qdrant. La API, el worker y el harness llegan con S1-12 y S1-14.
humo:
	cd $(BACKEND) && $(UV) python ../tools/humo.py

# G6 con MLflow: necesita `make up-observabilidad`.
humo-observabilidad:
	cd $(BACKEND) && $(UV) python ../tools/humo.py --observabilidad

# Tras `make down && make up`: exige que los datos de la corrida anterior de `make humo` sigan ahí.
humo-persistencia:
	cd $(BACKEND) && $(UV) python ../tools/humo.py --verificar-persistencia $(if $(OBSERVABILIDAD),--observabilidad)

# Spike S0-06: Claude Haiku 5.5 sobre las páginas 10-19 del pliego de CO1.NTC.10633812 (SECOPILOT_GOLD_DIR).
# Necesita ANTHROPIC_API_KEY en .env y lo lanza un ingeniero. pdfplumber (ADR-005) solo para el spike.
spike-extraccion:
	cd $(BACKEND) && $(UV) --with pdfplumber==0.11.11 python ../spikes/extraccion/extraer.py

# Spike S0-07: consulta SECOP II (datos.gov.co, p6dx-8zbt) y escribe docs/spikes/secop-ficha.md. Necesita red.
spike-secop:
	cd $(BACKEND) && $(UV) python ../spikes/secop/consultar_ficha.py

# Spike S0-04: memoria del stack completo (contenedores, bge-m3, reranker y OCR). Necesita
# `make up-observabilidad` (incluye MLflow) y SECOPILOT_GOLD_DIR en .env; lo lanza un ingeniero en el Mac.
# Dependencias solo del spike, fuera del lock.
SPIKE_MEMORIA_DEPS := --with torch==2.15.0 --with sentence-transformers==6.3.0 --with transformers==5.24.1 \
	--with psutil==7.2.2 --with pdfplumber==0.11.11
# OCR en un entorno aparte (PaddlePaddle no entra en el lock del backend); necesita llama-server (llama.cpp).
SPIKE_OCR_ENTORNO := uv run --no-project --python 3.12 --with paddlepaddle==3.3.1 \
	--with "paddleocr[doc-parser]==3.8.0" --with pypdfium2==5.15.2
spike-memoria:
	cd $(BACKEND) && $(UV) $(SPIKE_MEMORIA_DEPS) python ../spikes/memoria/medir.py \
		--ocr '$(SPIKE_OCR_ENTORNO) python ../spikes/memoria/ocr_dos_paginas.py'

# Spike S0-05: tiempo y fidelidad del OCR (PaddleOCR-VL 1.6 sobre llama.cpp y Tesseract de referencia). Necesita
# SECOPILOT_GOLD_DIR, llama-server y tesseract; lo lanza un ingeniero en el Mac. Entorno aparte, fuera del lock.
SPIKE_TESSDATA ?= $(HOME)/.cache/secopilot/tessdata_best
spike-ocr:
	SPIKE_TESSDATA=$(SPIKE_TESSDATA) uv run --no-project --python 3.12 --with paddlepaddle==3.3.1 \
		--with "paddleocr[doc-parser]==3.8.0" --with pypdfium2==5.15.2 --with pdfplumber==0.11.11 \
		--with psutil==7.2.2 python spikes/ocr/medir_ocr.py
