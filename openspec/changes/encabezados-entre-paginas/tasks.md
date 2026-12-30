## 1. Tareas

- [x] 1.1 Antes del rojo: contrastar este `design.md` con el diagnóstico de EBI-159 (páginas 4 y 25 a 30). Si no encaja, se
  para y se corrige el design
- [x] 1.2 `lectores/pdf.py`: continuación por posición de columnas y sin texto en medio
- [x] 1.3 Encabezado solo al final de una página y filas cortadas
- [x] 1.4 `lectores/tablas.py`: título aparte, en PDF y en el HTML del OCR
- [x] 1.5 Rótulo por la celda que cada valor tiene encima
- [x] 1.6 Fábrica `tabla_entre_paginas_sint`; regenerar `backend/openapi.json` si cambia la descripción del localizador
- [ ] 1.7 PR con `## Evaluación local`: `S1-06-extraccion` frente a la medición de EBI-159, y las páginas 4, 18, 19, 25 a 30 y 32
  revisadas a mano

## 2. Lista de pruebas

Aceptación en `backend/tests/aceptacion/test_encabezados_entre_paginas.py`, con `@pytest.mark.fr("FR-05")` y
`@pytest.mark.scenario`. Todos los PDF son sintéticos.

- `encabezados-entre-paginas:encabezado-solo-al-final-de-la-pagina`
- `encabezados-entre-paginas:tabla-independiente-en-la-pagina-siguiente`
- `encabezados-entre-paginas:fila-cortada-por-el-salto-de-pagina`
- `encabezados-entre-paginas:titulo-en-una-celda-combinada`
- `encabezados-entre-paginas:fila-de-total-con-celdas-combinadas`
- `encabezados-entre-paginas:lineas-verticales-que-no-coinciden`

Unitarias (dev): cabecera y pie repetidos que no cuentan como texto en medio; una tabla de una fila que no continúa (no se
toma por encabezado de nada); un encabezado con una celda que abarca parte de las columnas; título con `colspan` en el
OCR. Las pruebas de `normalizar-tablas` siguen en verde.

## Contact set

- `backend/src/secopilot/lectores/**`
- `backend/src/secopilot/dominio/fragmentos.py`
- `backend/src/secopilot/servicios/ocr.py`
- `backend/src/secopilot/contrato/documentos.py`
- `backend/openapi.json`
- `backend/tests/fabricas/**`
- `backend/tests/unitarias/**`
- `docs/adr/ADR-008-backend-api.md`

## Contracts changed

- `Bloque`: localizador de título de tabla `p. N, tabla T, título`

## Desviaciones

`## Public interface` se cumple como está escrito. Precisiones sobre lo que `design.md` (protegido) dejaba abierto:

- **Título al final de página:** un título y una fila de rótulos al pie pasan a la página siguiente sin una tercera fila.
  El título solo se aparta si la tabla continúa; si no, las dos filas quedan como antes.
- **Columnas por desfase:** solo se unen las verticales a 6 pt o menos sin texto entre ellas. Por encima pueden quedar
  celdas vacías.
- **«Más ancho en común»:** el rótulo de la columna solo se cambia por el de la siguiente cuando la celda empieza dentro
  de un rótulo y comparte con él menos de su mitad y menos de lo que pasa al siguiente. Aplicarlo a toda celda quitaba su
  rótulo a celdas combinadas bajo un encabezado partido (respuesta 9).
- **Continuación que repite título y rótulos:** emite su `título` y su `encabezado` también en esa página.
- **Fila de rótulos sola:** además de lo que dice el design, todas sus celdas llevan la misma negrita (si no, es un
  «campo: valor»), y no pasa si la tabla siguiente trae otro encabezado marcado.
- **Fila sola que puede ser el resto de una tabla (Gate 2):** no pasa la primera tabla de una página si la anterior tenía
  tablas y alguna tiene sus mismas columnas, o la página no trae texto propio encima. Esto cubre la respuesta 1.
- **Fila cortada abierta (Gate 2):** el texto entre los bordes, mientras siguen todas las verticales, no cuenta como texto
  en medio. Sale como `texto`, no como fila, y no lleva rótulos.
- **Filas marcadas en una continuación (Gate 2):** una primera fila con un solo texto, o con celdas vacías y algún
  número, no sustituye al encabezado heredado. Solo en el texto nativo.
- **Título en el margen (Gate 2):** un texto en negrita del 10 % superior cuenta como texto en medio.
- **Valor sin rótulo (Gate 2):** toma el de la única celda de encabezado que cubre más de la mitad de su ancho, si no la
  comparte con otro valor de la fila ni el valor cubre entera otra celda de encabezado. Una celda vacía de menos de la
  mitad del ancho de la rotulada no cuenta (es una franja por desfase). No cambia rótulos que ya existen.
- **Internos nuevos:** `TablaNormalizada.linea_titulo`, el parámetro `continua` de `normalizar_tabla`, el parámetro
  `rotulos` de `bloques_de_tabla` y `Unidad.geometria`.
- **Efecto de «más ancho en común»:** cambia rótulos solo cuando las verticales de los datos quedan a la izquierda de las
  del encabezado, y da uno a valores que no lo tenían; no toca las tablas alineadas.
- **Tabla repetida:** solo cuenta como cabecera o pie si alguna fila tiene algo más que cifras.
- **Fila cortada y filas solas:** la regla de «sin marca no es encabezado» vale también si la tabla anterior no tenía
  encabezado.

Límites conocidos (entre paréntesis, cómo lo leía EBI-159):

- Una continuación cuyas filas son todas combinadas y no llevan alguna vertical de la anterior (una sola fila de total
  en la segunda página) no hereda (la heredaba si coincidía el número de columnas).
- Dos tablas sin encabezado marcado, en páginas seguidas, sin texto en medio y con las mismas columnas: la segunda se
  toma por continuación y no reconoce su encabezado por los números (EBI-159 lo reconocía).
- Un texto propio de la página entre las dos tablas, aunque sea un recuadro o una firma, impide heredar (EBI-159
  heredaba).
- Una tabla igual en dos páginas seguidas en la misma posición, salvo sus cifras, se toma por cabecera y no hereda
  (EBI-159 heredaba).
- Una fila de datos sola, sin números ni celdas vacías, al final de una página se toma por encabezado si la tabla
  siguiente la continúa sin marca (EBI-159 la dejaba como fila). Es la regla «Encabezado al final» del design. La
  protección del Gate 2 no la evita si la fila es de otra tabla con columnas propias y texto encima.
- La protección también alcanza a encabezados de verdad: una fila de rótulos sola que es la primera tabla de su página,
  con las columnas de una tabla de la anterior o sin texto propio encima, queda como fila y la siguiente sin rótulos.
- Una página que solo trae la fila de total (todas sus celdas combinadas respecto a alguna vertical) no hereda.
- Una nota al pie de varias líneas que sube del 10 % inferior impide heredar (EBI-159 heredaba).
- Una cabecera en negrita que cambia de una página a otra, en el 10 % superior, impide heredar (EBI-159 heredaba).
- En una continuación, una fila cortada con dos o más celdas en negrita, todas de texto, vuelve a tomarse por
  encabezado (como en EBI-159).
- En una continuación, un encabezado nuevo con celdas vacías y un año o un número, o con un solo texto, no sustituye al
  heredado (EBI-159 lo reconocía).
- Un valor combinado sobre una columna sin rótulo de menos de la mitad del ancho de la vecina (una columna «No.»
  estrecha) toma el rótulo de la vecina (EBI-159 lo dejaba sin rótulo).
- Una fila de rótulos con un año, un número o una celda vacía, o seguida de una página leída por OCR, no pasa (igual).
- Si la segunda tabla tiene una vertical más (p. 27 a 28 del pliego), no hereda (EBI-159 tampoco, por el número).
