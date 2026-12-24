## 1. Tareas

- [x] 1.1 `lectores/ocr.py`: `MotorOcr`, `MotorOcrDeterminista` (con pausa), `MotorOcrHttp` (con reintentos) y la
  conversión de píxeles a puntos; `uv add pypdfium2==5.15.2`
- [x] 1.2 Configuración `SECOPILOT_MOTOR_OCR` y `SECOPILOT_OCR_URL`; `Contenedor.en_memoria(motor_ocr=None)` y
  `desde_config`
- [x] 1.3 La etapa `lectura` renderiza y lee por OCR las páginas sin texto, con el semáforo, el avance por página y la
  calidad de S2-04c
- [x] 1.4 Migración: tablas `ocr_paginas` y `progreso_ocr`; columnas `ocr_segundos`, `ocr_paginas` y `ocr_paralelo`
  en `lecturas`
- [x] 1.5 `Documento.paginas_ocr`, `Ejecucion.ocr_segundos_por_pagina` y `Ejecucion.ocr_paginas_en_paralelo`; regenerar `backend/openapi.json`
- [x] 1.6 Fábricas: `texto_ocr` y `tablas_ocr` en `pliego_sint`; `backend/tests/fabricas/ocr.py`
- [x] 1.7 `tests/e2e/worker_determinista.py` con `SECOPILOT_MOTOR_OCR=determinista`
- [x] 1.8 Proyecto `ocr/`: `pyproject.toml`, `uv.lock` (`uv lock` con las versiones del spike) y `servidor_ocr.py` con
  `POST /ocr` y `GET /salud`, a partir de `spikes/ocr/medir_ocr.py`; README con cómo arrancar llama-server
- [x] 1.9 Rutina `S2-04-ocr` en `harness/comprobaciones_locales.py`: lee `FIJACION DE INDICADORES.pdf` de
  CO1.NTC.10633812 con el motor real y da los segundos por página, las páginas en paralelo y la calidad por página
  (las comprobaciones de celda e identificador son de EBI-135)
- [ ] 1.10 PR con `## Evaluación local`: fila `S2-04-ocr` en el Mac de referencia y `S1-06-extraccion` sin regresión

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_ocr_segundo_plano.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Usan `Contenedor.en_memoria(motor_ocr=MotorOcrDeterminista())` (o un motor de prueba que
falla, o el determinista con `pausa_tras=N`, con `procesar_siguiente` en un hilo) y `ClienteSimulado`; la lectura se dispara adjuntando y drenando la cola.

- `ocr-segundo-plano:pdf-con-cuatro-paginas-imagen`
- `ocr-segundo-plano:pagina-escaneada-degradada`
- `ocr-segundo-plano:requisitos-de-una-pagina-escaneada`
- `ocr-segundo-plano:otros-documentos-sin-esperar`
- `ocr-segundo-plano:avance-del-ocr`
- `ocr-segundo-plano:fallo-del-motor-de-ocr`
- `ocr-segundo-plano:mismo-documento-en-otra-licitacion`
- `ocr-segundo-plano:mismo-documento-en-dos-empresas`
- `ocr-segundo-plano:tiempos-registrados`
- `ocr-segundo-plano:pdf-escaneado-de-la-empresa`

Unitarias (dev): `MotorOcrHttp` con `httpx.MockTransport` (respuesta, 5xx y tiempo agotado); conversión de cajas de
píxeles a puntos; el semáforo no deja pasar más de `OCR_CONCURRENCIA_MAX`. Las pruebas de `leer-pdf` siguen en verde
sin tocarlas.

Integración (G2, dev): el OCR determinista como trabajo en la cola real, con los dos orígenes y la caché en MariaDB.
E2E (G3): el flujo de administración con una página imagen. Comprobación local (ingeniero): fila `S2-04-ocr`, con
`make ocr` y llama-server.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/trabajos/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/api/**`
- `backend/src/secopilot/config.py`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/pyproject.toml`
- `backend/uv.lock`
- `backend/tests/fabricas/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `ocr/**`

## Contracts changed

- `Documento`: campo `paginas_ocr`
- `Ejecucion`: campos `ocr_segundos_por_pagina` y `ocr_paginas_en_paralelo`
- Causa de fallo `lectura:ocr_no_disponible`

## Desviaciones

- **Avance:** `progreso_ocr.hechas` se fija con las páginas hechas de la lectura en curso, en lugar de sumar 1: un worker
  que perdió el token no puede pasar `hechas` de `total`.
- **Página demasiado grande** (más de 40 Mpx a 300 DPI): no falla el documento; la página queda sin bloques, con
  calidad 0 y la marca, y cuenta como hecha. El diseño no lo cubría.
- **Motor HTTP:** su `version` es la constante `paddleocr-vl-1.6` (no consulta `/salud`); ignora los proxies del
  entorno. Un 4xx o una respuesta mal formada son `ocr_no_disponible` sin reintento.
- **Paralelismo:** las páginas de un documento se leen una tras otra; con `OCR_CONCURRENCIA_MAX` mayor que 1, el
  paralelismo sale de leer varios documentos a la vez. El servidor de `ocr/` atiende una página cada vez.
- **Fuera del Contact set:** `docs/adr/ADR-008-backend-api.md` (campos, tablas y OCR en la lectura) y
  `backend/tests/unitarias/**`.
- **Textos del contrato:** además de los campos nuevos, cambian las descripciones de `paginas_requieren_ocr`,
  `calidad`, `causa_fallo` y `Bloque.orden` en `openapi.json`. El frontend no cambia.
- **G3:** el flujo de administración añade un PDF de una página imagen sin texto incrustado, así no pide
  grabaciones nuevas.
- **S2-04-ocr:** informa de los aciertos de las comprobaciones de S0-05 sobre el archivo de la fila; las de celda e
  identificador son de EBI-135.
