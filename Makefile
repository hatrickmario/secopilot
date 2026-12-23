# Gate de calidad de ADR-008 §5.2. Único Makefile, en la raíz; entra en backend/ cuando hace falta.
# make test = G0 + G1 + G4: no necesita servicios ni red.
# make up / down / humo levantan y comprueban los servicios de compose.yml (S0-02).
# make gate = G0 a G5 (S0-03). G6 completo (API, worker y harness) llega con S1-12 y S1-14.
# Los objetivos del bloque «Sprint 1» los deja el PR de planning (S1-01, P2): fallan con un aviso claro hasta que
# se fusiona la historia que trae su módulo.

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

.PHONY: setup test gate estatico unitarias integracion e2e contrato auditoria herramientas abajo-test up down humo humo-persistencia up-observabilidad humo-observabilidad proteger-gold cuentas grabar comprobar-local eval frontend-test e2e-navegador spike-extraccion spike-secop spike-memoria spike-ocr ocr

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
# Vulnerabilidades ignoradas, cada una con su issue para quitarla (ADR-008 §5.2):
# - GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940, pillow 13.0.0, ImageMath): sin versión corregida el 23-dic y el código no
#   usa ImageMath (EBI-157). Se quita al subir pillow a la versión que la corrige (EBI-158).
AUDITORIA_IGNORAR := --ignore-vuln GHSA-rr9w-vmjp-9cg9
auditoria:
	cd $(BACKEND) && uv export --locked --all-groups --no-emit-project --format requirements-txt -o $(REQ_AUDITORIA) >/dev/null
	uvx pip-audit@2.10.1 -r $(REQ_AUDITORIA) --require-hashes --disable-pip $(AUDITORIA_IGNORAR)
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

# G6: S3, MariaDB y Qdrant; la API y el worker cuando existe secopilot.trabajos.worker (S1-12a) y el harness
# cuando existe secopilot.harness.eval (S1-14). tools/humo.py decide qué partes corre.
humo:
	cd $(BACKEND) && $(UV) python ../tools/humo.py

# G6 con MLflow: necesita `make up-observabilidad`.
humo-observabilidad:
	cd $(BACKEND) && $(UV) python ../tools/humo.py --observabilidad

# Tras `make down && make up`: exige que los datos de la corrida anterior de `make humo` sigan ahí.
humo-persistencia:
	cd $(BACKEND) && $(UV) python ../tools/humo.py --verificar-persistencia $(if $(OBSERVABILIDAD),--observabilidad)

# --- Sprint 1 (S1-01, P2). Ninguno corre en la CI salvo frontend-test (dentro del check trace). ---

# Comprueba que existe el módulo de la historia que trae el objetivo: $(1) módulo, $(2) historia.
define requiere_modulo
	cd $(BACKEND) && $(UV) python -c "import importlib.util as u, sys; sys.exit(u.find_spec('$(1)') is None)" \
		|| { echo "ERROR: $(1) aún no existe; llega con $(2)"; exit 1; }
endef

# Cuentas de desarrollo admin, SINT-A y SINT-B con las claves de SECOPILOT_CLAVE_* (S1-02). Necesita `make up`.
cuentas:
	$(call requiere_modulo,secopilot.api.crear_cuenta,S1-02)
	cd $(BACKEND) && $(UV) python -m secopilot.api.crear_cuenta --desarrollo

# Graba las respuestas del modelo real para las pruebas `usa_modelo` (ADR-008 §5.3, HITL-4). Lo lanza una persona
# con ANTHROPIC_API_KEY en .env; nunca un agente ni la CI. PRUEBA=<expresión -k> limita las pruebas.
PRUEBA ?=
grabar:
	$(call requiere_modulo,secopilot.ia.modelo,S1-16)
	cd $(BACKEND) && SECOPILOT_CLIENTE_MODELO=grabar $(UV) pytest -m usa_modelo tests/aceptacion $(if $(PRUEBA),-k "$(PRUEBA)")

# Comprobaciones locales de eval/comprobaciones-locales.md contra la API en local (S1-04). Necesita `make up`,
# la API, el worker y `make cuentas`. Lo lanza un ingeniero; la salida va a eval/corridas/.
# RAIZ=<ruta> es la carpeta local del gold set: la da el ingeniero; make no la construye.
RAIZ ?=
comprobar-local:
	@test -n "$(RAIZ)" || { echo "ERROR: falta RAIZ=<carpeta local del gold set>"; exit 1; }
	$(call requiere_modulo,secopilot.harness.comprobaciones_locales,S1-04)
	cd $(BACKEND) && $(UV) python -m secopilot.harness.comprobaciones_locales --raiz "$(RAIZ)" \
		--tabla ../eval/comprobaciones-locales.md --salida ../eval/corridas

# Harness v0 (S1-14): mide extracción y validación de PROCESO con el modelo real, en un entorno propio que crea y
# borra. Lo lanza un ingeniero en su máquina con `make up`; nunca en la CI. PLIEGO es la ruta del PDF; el gold (P3,
# opcional) va con GOLD=<ruta> y TRAMO=<desde>-<hasta>. make no construye rutas al gold set.
PROCESO ?=
PLIEGO ?=
GOLD ?=
TRAMO ?=
REPETICIONES ?= 2
# CONJUNTO=dev (S2-10 · EBI-102, S2-01): recorre todos los procesos de esa partición del gold set, que el harness lee
# de la carpeta local de la variable de entorno; make no construye la ruta. No se combina con PROCESO ni PLIEGO, y la
# partición `test` solo se ejecuta en S8-02.
CONJUNTO ?=
eval:
ifneq ($(CONJUNTO),)
	$(call requiere_modulo,secopilot.harness.conjunto,S2-10)
	cd $(BACKEND) && $(UV) python -m secopilot.harness.eval --conjunto "$(CONJUNTO)" --repeticiones $(REPETICIONES) \
		--salida ../eval/corridas
else
	@test -n "$(PROCESO)" -a -n "$(PLIEGO)" || { echo "ERROR: faltan PROCESO=<código> y PLIEGO=<ruta del PDF>, o CONJUNTO=dev"; exit 1; }
	$(call requiere_modulo,secopilot.harness.eval,S1-14)
	cd $(BACKEND) && $(UV) python -m secopilot.harness.eval --proceso "$(PROCESO)" --pliego "$(PLIEGO)" \
		$(if $(GOLD),--gold "$(GOLD)") $(if $(TRAMO),--tramo "$(TRAMO)") --repeticiones $(REPETICIONES) \
		--salida ../eval/corridas
endif

# Interfaz (S1-13a, P5): tipos con tsc, build de Vite y pruebas con Vitest, que no comprueba tipos.
# La CI lo lanza en el check trace. FRONTEND_JUNIT=<ruta> deja el JUnit de Vitest para trace.
FRONTEND_JUNIT ?=
frontend-test:
	@test -f frontend/package-lock.json || { echo "ERROR: frontend/ aún no tiene proyecto; llega con S1-13a"; exit 1; }
	cd frontend && npm ci --no-audit --no-fund
	cd frontend && npx tsc --noEmit
	cd frontend && npx vite build
	cd frontend && npx vitest run $(if $(FRONTEND_JUNIT),--reporter=default --reporter=junit --outputFile.junit=$(FRONTEND_JUNIT))

# e2e de navegador con Playwright (S1-13a y S1-13b) contra la API y el worker en local. Fuera de la CI (P5).
# Necesita `make up`, la API y el worker con SECOPILOT_CLIENTE_MODELO=reproducir y SECOPILOT_CLIENTE_SECOP=reproducir,
# y `make cuentas`. Los PDF SINT- salen de la fábrica a un directorio temporal: el pliego (SINT_PLIEGO) y, como en
# G3, los certificados de existencia y de experiencia de SINT-A (SINT_EXISTENCIA y SINT_EXPERIENCIA).
E2E_PDF_SINT = "import sys; from tests.fabricas import pdf; \
	[open(sys.argv[1] + '/' + n, 'wb').write(f()) for n, f in [('SINT-pliego.pdf', pdf.pliego_sint_s1), \
	('SINT-A-existencia.pdf', pdf.certificado_existencia_sint_a), \
	('SINT-A-experiencia.pdf', pdf.certificado_experiencia_sint_a)]]"
e2e-navegador:
	@test -f frontend/package-lock.json || { echo "ERROR: frontend/ aún no tiene proyecto; llega con S1-13a"; exit 1; }
	tmp=$$(mktemp -d) && cd $(BACKEND) && $(UV) python -c $(E2E_PDF_SINT) "$$tmp" \
		&& cd ../frontend && npm ci --no-audit --no-fund && SINT_PLIEGO="$$tmp/SINT-pliego.pdf" \
		SINT_EXISTENCIA="$$tmp/SINT-A-existencia.pdf" SINT_EXPERIENCIA="$$tmp/SINT-A-experiencia.pdf" npx playwright test

# --- Sprint 2 (S2-01, L1). Ninguno corre en la CI. ---

# Servidor local de OCR (S2-04 · EBI-48, decisiones P2 y P12 de S2-plan.md): PaddleOCR-VL 1.6 en su propio proyecto
# de uv (ocr/), fuera del lock del backend. Necesita llama-server arrancado aparte (SECOPILOT_LLAMA_URL, como el spike
# S0-05). El worker lo usa con SECOPILOT_MOTOR_OCR=http y SECOPILOT_OCR_URL. Lo lanza un ingeniero en el Mac.
OCR_PUERTO ?= 8765
ocr:
	@test -f ocr/pyproject.toml || { echo "ERROR: ocr/ aún no existe; llega con S2-04 · EBI-48"; exit 1; }
	cd ocr && uv run --locked python -m servidor_ocr --puerto $(OCR_PUERTO)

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
