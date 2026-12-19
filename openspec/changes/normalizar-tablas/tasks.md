## 1. Tareas

- [ ] 1.1 `lectores/tablas.py`: `normalizar_tabla` y `tabla_desde_html` (100 % de ramas en las reglas)
- [ ] 1.2 `lectores/pdf.py`: celdas por centro de carácter, normalización, continuación entre páginas y tablas giradas
  sin `/Rotate`
- [ ] 1.3 Las tablas del OCR (S2-04) pasan por `tabla_desde_html` y `normalizar_tabla`
- [ ] 1.4 `Bloque.texto_extraccion` (migración en `bloques`) y localizador de fila de tabla; regenerar
  `backend/openapi.json`
- [ ] 1.5 `tabla_sin_estructura` a la calidad de la página (S2-04c)
- [ ] 1.6 La petición de extracción usa `texto_extraccion`; el prompt y su versión no cambian (P24)
- [ ] 1.7 Fábricas `tabla_sint` y las tablas HTML de OCR
- [ ] 1.8 La sesión del run regraba con `make grabar PRUEBA=…` las pruebas afectadas y su cascada (P7), borra las
  huérfanas y comprueba que G1 pasa; G3, en la CI
- [ ] 1.9 Rutina de la fila `S2-04-ocr`: lee los tipos `celda` e `identificador` de `docs/spikes/ocr-comprobaciones.md`
  (los escribe Fabián antes de la ventana HITL-4) y normaliza las tildes
- [ ] 1.10 PR con `## Evaluación local`: `S1-06-extraccion` frente al 16-dic (propuestas por página, % de citas
  verificadas) y fila `S2-04-ocr`; se informa cuántas páginas cumplen la señal de tabla girada

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_normalizar_tablas.py`, con `@pytest.mark.fr("FR-05")` (las de cita,
`fr("FR-07")`) y `@pytest.mark.scenario`. Los PDF salen de `tabla_sint` y `pliego_sint`; el OCR es el determinista y la
extracción usa `ClienteSimulado`.

- `normalizar-tablas:pares-encabezado-y-valor`
- `normalizar-tablas:tabla-leida-por-ocr`
- `normalizar-tablas:columnas-vacias`
- `normalizar-tablas:encabezado-partido`
- `normalizar-tablas:encabezado-en-otra-posicion`
- `normalizar-tablas:tabla-que-continua-en-la-pagina-siguiente`
- `normalizar-tablas:numero-de-fila-junto-a-una-celda`
- `normalizar-tablas:tabla-girada-sin-marca-de-giro`
- `normalizar-tablas:celdas-en-vertical`
- `normalizar-tablas:tabla-sin-estructura`
- `normalizar-tablas:cita-de-una-fila-de-tabla`
- `normalizar-tablas:cita-con-la-etiqueta-del-encabezado`

Unitarias (dev): tabla de casos de `normalizar_tabla` (orientaciones, vacías, partidos, combinadas, sin encabezado,
columnas incoherentes) y de `tabla_desde_html` (`colspan`, `rowspan`, HTML roto). Las pruebas de `leer-pdf` siguen en
verde; si alguna fila de la fábrica de S1 cambia de texto, el PR lo explica.

Integración (G2) y E2E (G3) del dev: en verde con las grabaciones nuevas. Comprobación local (ingeniero):
`S1-06-extraccion` y `S2-04-ocr`.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/ia/extraccion.py`
- `backend/src/secopilot/servicios/**`
- `backend/src/secopilot/dominio/**`
- `backend/src/secopilot/persistencia/**`
- `backend/src/secopilot/contrato/**`
- `backend/src/secopilot/harness/comprobaciones_locales.py`
- `backend/alembic/versions/**`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/grabaciones/**`
- `backend/tests/integracion/**`
- `backend/tests/e2e/**`
- `docs/spikes/ocr-comprobaciones.md`

## Contracts changed

- `Bloque`: campo `texto_extraccion`; localizador de fila de tabla `p. N, tabla T, fila F` y de encabezado
  `p. N, tabla T, encabezado`

## Desviaciones

Ninguna todavía. El PR de la historia anota aquí lo que se aparte de `## Public interface` (L3).
