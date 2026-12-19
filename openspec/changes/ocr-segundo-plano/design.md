# Design: ocr-segundo-plano

## Context

FR-05, ADR-006 (PaddleOCR-VL 1.6), ADR-008 §3.7 (etapas, latido), §3.10 (semáforo de OCR) y §3.11 (OCR detrás de una
interfaz con implementación determinista), spike S0-05 (`docs/spikes/ocr.md`). Diseño común en
`backlog/sprints/S2-plan.md` §4.4 (calidad), §4.5 (OCR, P2, P12) y §4.9 (fábricas).

## Public interface

- **Motor.** `secopilot.lectores.ocr`:
  - `EntradaOcr = {imagen_png: bytes, numero_pagina: int, documento: bytes}`: la página renderizada a 300 DPI con
    pypdfium2, su número y el PDF original (solo lo usa el determinista);
  - `PaginaOcr = {bloques: list[BloqueOcr], tablas: list[TablaOcr]}`, `BloqueOcr = {texto: str, caja: Caja}`,
    `TablaOcr = {html: str, caja: Caja}`, con las cajas en puntos PDF y el origen arriba a la izquierda;
  - `class MotorOcr(Protocol)`: `version: str` y `reconocer(entrada: EntradaOcr) -> PaginaOcr`;
  - `MotorOcrDeterminista(pausa_tras: int | None = None, continuar: threading.Event | None = None)`, con
    `version = "determinista-1"`: devuelve el texto que la fábrica guardó para esa página en los metadatos del PDF
    (sin metadatos, una página vacía). Con `pausa_tras=N`, después de reconocer N páginas espera a `continuar.set()`;
    así una prueba ve el estado intermedio corriendo `procesar_siguiente` del worker en un hilo;
  - `MotorOcrHttp(url: str, timeout_s: float = 120, intentos: int = 2, espera_s: float = 2)`: `POST {url}/ocr` con
    el PNG. Ante un error de red, de tiempo o un 5xx reintenta dentro de la llamada (`intentos` en total) y, si se
    agotan, lanza `OcrNoDisponible`. La etapa `lectura` lo convierte en `EtapaFallida("lectura:ocr_no_disponible")`.
- **Configuración.** `SECOPILOT_MOTOR_OCR`: `ninguno` (por defecto), `determinista` o `http`. `SECOPILOT_OCR_URL`
  (por defecto `http://127.0.0.1:8765`). `Contenedor.en_memoria(motor_ocr: MotorOcr | None = None)`: sin motor, las
  páginas sin texto quedan como hasta ahora (`requiere_ocr`, sin bloques), así que las pruebas de `leer-pdf` no cambian.
- **`Documento`** (contrato) añade `paginas_ocr: {hechas: int, total: int} | null`, el avance del OCR: `null` si el
  documento no tiene páginas que requieran OCR o no hay motor. `paginas_requieren_ocr` no cambia de significado: son
  las páginas sin capa de texto, que se leen por OCR, y siguen en la lista después de leerse. El harness (S2-10)
  clasifica una página como OCR si está en ella.
- **`Ejecucion`** (contrato del registro) añade `ocr_segundos_por_pagina: float | null` (media de las páginas leídas
  por OCR en la ejecución) y `ocr_paginas_en_paralelo: int | null` (el máximo de páginas en OCR a la vez); `null` si la
  ejecución no hizo OCR. Una página servida desde la caché no cuenta.
- **Causa de fallo** nueva: `lectura:ocr_no_disponible` (estado `error_lectura`). Es un fallo de datos de la etapa
  (`EtapaFallida`), sin reintento de la cola: el motor ya reintentó. El worker no cambia.
- **Bloques de OCR.** Tipo `texto` y, por cada fila de una tabla que devuelve el motor, `fila_tabla` con sus celdas
  unidas por ` | ` (EBI-135 lo normaliza). Localizador `p. N` y caja (zona).
- **Servidor** `ocr/servidor_ocr.py` (proyecto de uv propio en `ocr/`):
  - `POST /ocr`: el cuerpo es un PNG y devuelve el JSON de `PaginaOcr`, con las cajas en píxeles a 300 DPI y
    `"dpi": 300`; el worker las convierte a puntos.
  - `GET /salud`: `{"estado": "ok", "version": "paddleocr-vl-1.6"}`.
  - Lo arranca `make ocr` (`cd ocr && uv run --locked python -m servidor_ocr --puerto $(OCR_PUERTO)`, con
    `OCR_PUERTO ?= 8765`). Lee la URL de llama-server de `SECOPILOT_LLAMA_URL` (por defecto `http://127.0.0.1:8080`);
    llama-server se arranca aparte, como en el spike.
- **Fábrica.** `pliego_sint(..., paginas_sin_texto=(...), texto_ocr: Mapping[int, str] | None = None, tablas_ocr:
  Mapping[int, str] | None = None)` en `backend/tests/fabricas/pdf.py` guarda en el campo `Keywords` de los metadatos
  del PDF (`canvas.setKeywords`, el único campo libre de reportlab) el texto `SINT-OCR:` seguido del JSON por página
  en base64, con el texto y las tablas en HTML que devolverá `MotorOcrDeterminista`. El motor lo lee con pypdfium2.
  `ocr_respuesta_sint() -> dict` en `backend/tests/fabricas/ocr.py`: un ejemplo del JSON del servidor, para probar
  `MotorOcrHttp` con `httpx.MockTransport`.

## Decisions

- **El OCR va dentro de `lectura`** (§4.5): no hay etapa nueva. La lectura nativa decide qué páginas requieren OCR (sin
  ningún carácter imprimible, como en S1-05). Las páginas con capa de texto degradada no se pasan por OCR: S2-04c las
  marca.
- **Semáforo** `OCR_CONCURRENCIA_MAX` por proceso de worker, compartido por sus hilos. `ocr_paginas_en_paralelo` es el
  máximo de páginas en OCR a la vez que se dio en la ejecución.
- **Avance.** Tabla nueva `progreso_ocr` (`documento_id`, `owner_id`, `hechas`, `total`). Al empezar la fase de OCR,
  una transacción corta escribe `total` (las páginas que requieren OCR) y `hechas = 0`. Tras cada página, otra
  transacción corta suma 1 a `hechas` (como el latido). La API lee `paginas_ocr` de esa tabla. El resultado (los
  bloques) sigue escribiéndolo `cerrar` de una vez con el token (ADR-008 §3.7).
- **Tiempos.** `lecturas` añade `ocr_segundos` (suma de las páginas reconocidas por el motor), `ocr_paginas` (cuántas,
  sin las de la caché) y `ocr_paralelo` (el máximo a la vez). Los escribe `cerrar` con `ResultadoLectura`, y
  `Ejecucion` los agrega al leer (`ocr_segundos_por_pagina` = suma de segundos / suma de páginas).
- **Caché** en la tabla `ocr_paginas` (`owner_id`, `huella_sha256`, `pagina`, `version_motor`, resultado JSON). Se
  consulta antes de llamar al motor y se escribe tras cada página, así que un reintento no repite las páginas hechas.
  Cambiar de motor (otra `version`) invalida la caché.
- **Fallos.** `MotorOcrHttp` reintenta dentro de la etapa. Agotados sus intentos, la etapa lanza
  `EtapaFallida("lectura:ocr_no_disponible")` y el documento queda `error_lectura` con esa causa. No se cambia el
  worker, que convierte en `infraestructura:<Clase>` cualquier otra excepción.
- **Tablas antes de EBI-135.** Cada `<tr>` de una tabla del motor es un bloque `fila_tabla`, con sus celdas unidas por
  ` | ` (un parser mínimo con html5lib, que llega con S2-03) y la caja de la tabla entera. EBI-135 lo sustituye por
  `tabla_desde_html`.
- **Dependencias.** `pypdfium2==5.15.2` pasa a ser dependencia directa del backend (hoy llega con pdfplumber).
- **Calidad.** Se calcula con `calidad_unidad` de S2-04c sobre el texto del OCR, igual que el texto nativo.
- **Servidor.** `http.server.ThreadingHTTPServer` de la biblioteca estándar, sin framework. PaddleOCR-VL con
  PP-DocLayoutV3 y `use_ocr_for_image_block=True` (hallazgo principal del spike). Las versiones son las del spike:
  paddlepaddle 3.3.1, `paddleocr[doc-parser]` 3.8.0 y Python 3.12. No tiene pruebas en la CI: lo comprueba la
  fila `S2-04-ocr`. `MotorOcrHttp` sí se prueba en G1 contra `httpx.MockTransport`.
- **G2 y G3** usan el motor determinista. En G3 se fija en el código de `tests/e2e/worker_determinista.py`, como el
  embebedor; no se toca `.github/**` ni `compose*.yml`.
- **`ocr/uv.lock`.** Lo crea el dev con `uv lock --directory ocr` (red, P21), con las versiones del spike, y parte de
  `spikes/ocr/medir_ocr.py` para el uso de PaddleOCR-VL. El servidor no lo arranca ningún agente: lo arranca el
  ingeniero en la ventana HITL-4 (fila `S2-04-ocr`).

## Respuestas de la lectura en frío (DoR, 19-dic)

Responde al informe del lector en frío de EBI-48. Manda sobre lo anterior de este archivo.

1. **Avance.** Tabla nueva `progreso_ocr`: `total` al empezar la fase de OCR y `hechas` en una transacción corta por
   página. La API lee de ahí `paginas_ocr` (Decisions, «Avance»).
2. **Tiempos.** Columnas `ocr_segundos`, `ocr_paginas` y `ocr_paralelo` en `lecturas`, que escribe `cerrar`;
   `Ejecucion` las agrega al leer. Con el motor determinista, la prueba afirma que los dos valores no son nulos,
   que los segundos son ≥ 0 y que `ocr_paginas_en_paralelo == OCR_CONCURRENCIA_MAX` (1).
3. **`lectura:ocr_no_disponible`.** `MotorOcrHttp` reintenta dentro de la etapa (2 intentos con espera). Agotados,
   la etapa lanza `EtapaFallida` con esa causa. El worker no cambia. El escenario «Fallo del motor de OCR» se ajusta
   a esto.
4. **Estado intermedio.** `MotorOcrDeterminista(pausa_tras=N, continuar=Event)`. La prueba corre
   `procesar_siguiente` en un hilo con el escaneado y, mientras espera, drena el otro documento en el hilo principal
   y consulta el avance.
5. **`ocr/uv.lock`.** Lo crea el dev con `uv lock` y las versiones del spike, partiendo de `spikes/ocr/medir_ocr.py`.
   El servidor lo arranca el ingeniero en HITL-4.
6. **Tablas antes de EBI-135.** Un `fila_tabla` por cada `<tr>`, con las celdas unidas por ` | ` (parser mínimo con
   html5lib) y la caja de la tabla. EBI-135 lo sustituye.
7. **pypdfium2.** Pasa a ser dependencia directa (`5.15.2`). `backend/pyproject.toml` y `backend/uv.lock` entran en el
   Contact set.
8. **API.** `backend/src/secopilot/api/**` entra en el Contact set (`Documento.desde_dominio` con `paginas_ocr`).
9. **Interfaz del motor.** Manda este design: `reconocer(entrada: EntradaOcr)`, no la firma corta de S2-plan §4.5. La
   clave `SINT-OCR` va en `Keywords` con `canvas.setKeywords`, y la versión del determinista es `determinista-1`.
10. **G3.** El motor determinista se fija en el código de `worker_determinista.py`.
11. **Evaluación HITL-4 de S2-04.** Informa solo de las comprobaciones de S0-05 y de los tiempos. Las de celda e
    identificador llegan con EBI-135.
