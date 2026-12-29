## 1. Tareas

- [x] 1.1 `lectores/tablas.py`: `normalizar_tabla` y `tabla_desde_html` (100 % de ramas en las reglas)
- [x] 1.2 `lectores/pdf.py`: celdas por centro de carácter, normalización, continuación entre páginas y tablas giradas
  sin `/Rotate`
- [x] 1.3 Las tablas del OCR (S2-04) pasan por `tabla_desde_html` y `normalizar_tabla`
- [x] 1.4 `Bloque.texto_extraccion` (migración en `bloques`) y localizador de fila de tabla; regenerar
  `backend/openapi.json`
- [x] 1.5 `tabla_sin_estructura` a la calidad de la página (S2-04c)
- [x] 1.6 La petición de extracción usa `texto_extraccion`; el prompt y su versión no cambian (P24)
- [x] 1.7 Fábricas `tabla_sint` y las tablas HTML de OCR
- [x] 1.8 La sesión del run regraba con `make grabar PRUEBA=…` las pruebas afectadas y su cascada (P7), borra las
  huérfanas y comprueba que G1 pasa; G3, en la CI. Cerrada sin regrabar: ninguna grabación sale de una página con
  tabla, así que ninguna petición grabada cambia y no hay huérfanas
- [x] 1.9 Rutina de la fila `S2-04-ocr`: lee los tipos `celda` e `identificador` de `docs/spikes/ocr-comprobaciones.md`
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
- `normalizar-tablas:cita-con-un-encabezado-que-no-es-el-de-la-celda`

Unitarias (dev): tabla de casos de `normalizar_tabla` (orientaciones, vacías, partidos, combinadas, sin encabezado,
columnas incoherentes), de `tabla_desde_html` (`colspan`, `rowspan`, HTML roto) y de la cita con encabezados
(`test_requisitos_dominio.py`). Las pruebas de `leer-pdf` siguen en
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

- **Encabezado partido sin marcas:** las filas de encabezado se evalúan como bloque antes de probar otra posición, y sin
  marcas el bloque tiene como mucho dos filas.
- **Orden de prueba:** las marcas (`<th>` o negrita) en la fila de arriba y en la columna de la izquierda mandan sobre la
  regla de los números; después, arriba, abajo, izquierda y derecha. Un año (`2025`) cuenta como rótulo salvo que la
  celda contigua sea otro año.
- **Negrita:** sin `<th>`, una línea con algún número no es encabezado (un año sí vale en la fila de arriba). Una primera
  columna solo en negrita no gana a unos rótulos de arriba reconocibles por los números; la prioridad de la izquierda
  queda para `<th>` o para cuando arriba no hay encabezado. Una fila de cierre en negrita no es encabezado abajo si la
  primera fila es toda de rótulos.
- **Encabezado abajo sin marcas:** exige dos filas de datos o más y alguna columna con número en todas ellas; si no, la
  tabla es `sin_encabezado` y tampoco se prueban los lados.
- **Continuación:** con un encabezado heredable (mismo número de columnas, contando o sin contar las vacías) se hereda
  antes que cualquier otra regla, salvo que la primera fila vaya marcada como encabezado (`<th>` o negrita sin números)
  o repita el heredado. Límite: una tabla nueva sin marcas, del mismo ancho, al principio de la página siguiente toma
  el encabezado anterior. Solo la primera tabla con texto o sin estructura de la página siguiente inmediata; un recuadro
  vacío no cuenta. No se hereda el encabezado de una tabla transpuesta. Si la continuación trae una columna vacía, sus
  rótulos salen por los índices que quedan, y a la página que la sigue solo pasan esos.
- **Límite conocido, dos filas sin marcas:** `Indicador|Valor`, `Liquidez|No aplica`, `Endeudamiento|0,5` une las dos
  primeras como encabezado partido. El design lo pide y la aceptación lo fija (`encabezado_partido`); no hay evidencia
  que distinga los dos casos.
- **Tabla girada:** `_giro_de_tabla` exige además que la mayoría del texto de dentro de las tablas vaya girado igual que
  el de fuera.
- **Tabla anidada en el HTML del OCR:** la que lleva otra dentro queda sin estructura, con todo su texto en un bloque.
- **Encabezado a un lado sin marcas:** no se une más de una columna, y no se transpone si la primera fila no tiene ningún
  número, si la tabla tiene una sola fila o si la columna contigua es toda de números (una lista de nombres y cifras sin
  encabezado se queda como está).
- **Bloque `encabezado`:** une sus celdas con ` | `. Los registros transpuestos salen de izquierda a derecha.
- **Columnas y filas vacías:** desaparecen también de `texto`.
- **Celdas combinadas en PDF:** solo en horizontal, y repiten su texto en las filas de encabezado, no en las de datos
  (su literal no se duplica). En HTML se expanden `colspan` y `rowspan` en todas las filas.
- **Número de fila:** una celda que abarca columnas sin borde se parte por la columna si sus textos quedan a los dos lados
  con un hueco mayor que la letra y ningún carácter la cruza. La causa real de la página 35 queda sin reproducir.
- **Celdas sin texto:** no dan par en `texto_extraccion`. Unos pares de más de 2 millones de caracteres en una tabla la
  dejan sin estructura.
- **Continuación de OCR a texto nativo:** el texto nativo se lee antes que el OCR, así que una página con texto no
  hereda el encabezado de una escaneada. Al revés sí.
- **Índice:** el bloque `encabezado` de una tabla es un fragmento suelto, como cuando era una fila más.
- **Interfaz:** `TablaNormalizada` añade `registros`, `lineas_encabezado` y `campos` (de qué fila o columna sale cada
  cosa), y `lectores.pdf.paginas_con_tabla_girada` cuenta las páginas con la señal para la evaluación local.
- **Comprobaciones locales:** un `identificador` sin «Junto a» (la n.º 14 de S0-05) se sigue contando con las de S0-05.
- **Cita con encabezados, filas sin alinear:** los pares se alinean con las celdas partiendo `texto` y
  `texto_extraccion` por ` | `. Si no casan, o si un par sin encabezado no es el primero (no se distingue del resto de un
  valor con ` | `), la fila se cita y se guarda entera; en esa fila una cita que solo toque un encabezado no se descarta.
- **Cita con encabezados, valores repetidos:** la huella sale del literal, así que el mismo valor citado en dos filas de
  una página es un solo requisito, con el localizador del primero que se propone.
- **Contact set:** se actualiza también `docs/adr/ADR-008-backend-api.md`.
