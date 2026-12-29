# Design: normalizar-tablas

## Context

FR-05, FR-07, ADR-005 §21 (solo tablas con bordes en texto nativo), ADR-006, spike S0-05 y su revisión por el autor
(13 y 14-dic), los comentarios de MJ en EBI-135 (16-dic) y la sección «Tablas» de EBI-48. Diseño común en
`backlog/sprints/S2-plan.md` §4.4 (`tabla_sin_estructura`), §4.6 (tablas) y §4.9 (fábricas). Va después de S2-04c y
S2-04.

## Public interface

- **Normalizador.** `secopilot.lectores.tablas`:
  - `Celda = {texto: str, negrita: bool = False, es_th: bool = False}`: `negrita` lo da pdfplumber por la fuente de
    los caracteres; `es_th`, una celda `<th>` del HTML del OCR;
  - `normalizar_tabla(celdas: Sequence[Sequence[Celda]], *, encabezado_previo: Sequence[str] | None = None) ->
    TablaNormalizada | None`, que devuelve `None` si la estructura no se recupera;
  - `TablaNormalizada = {encabezados: list[str], filas: list[list[str]], orientacion: "arriba" | "abajo" | "izquierda"
    | "derecha" | "sin_encabezado"}`;
  - `tabla_desde_html(html: str) -> list[list[Celda]] | None`, para las tablas del OCR (con `colspan` y `rowspan`
    expandidos). Sustituye al parser mínimo de S2-04.
- **`Bloque`** (dominio y contrato) añade `texto_extraccion: str | null`, solo en `fila_tabla`: pares
  `encabezado: valor` separados por ` | `. `GET …/documentos/{d}/bloques` lo devuelve: es el campo con el que el
  harness compara las celdas (S2-10). `texto` sigue siendo el literal de las celdas unidas por ` | `. El localizador de
  una fila de tabla de PDF es `p. N, tabla T, fila F`: T cuenta todas las tablas de la página en orden de lectura,
  nativas y de OCR juntas, y F la fila de datos desde 1, después de transponer. La fila de encabezado no es un bloque
  `fila_tabla`: es un bloque `encabezado` con su texto unido y el localizador `p. N, tabla T, encabezado`. Los bloques ya
  leídos conservan su localizador `p. N` hasta que el documento se vuelva a leer.
- **Calidad.** `calidad_unidad(..., tabla_sin_estructura=True)` (S2-04c) en las páginas con una tabla sin estructura.
- **Extracción.** `peticion_de_pagina` recibe por bloque `texto_extraccion` si existe y `texto` si no. La cita se
  verifica contra `texto` y, si no aparece, contra los pares enviados (Decisions, «Cita con encabezados»).
- **Prompt.** No cambia: ni su texto ni su versión (P24). Solo cambia el contenido de las filas de tabla en la petición.
  Una instrucción sobre los pares iría en EBI-136 (Sprint 3).
- **Fábricas** (`backend/tests/fabricas/pdf.py`): `tabla_sint(variante: VarianteTabla) -> bytes`, con
  `VarianteTabla` en `encabezado_arriba`, `columnas_vacias`, `encabezado_partido`, `encabezado_abajo`,
  `encabezado_izquierda`, `encabezado_derecha`, `continuacion` (dos páginas), `numero_de_fila`, `girada_sin_rotate`,
  `celdas_verticales`; `TABLA_INDICADORES_HTML` (3 filas de 8 celdas, para `tablas_ocr`) y `TABLA_SIN_ESTRUCTURA_HTML`.

## Decisions

- **Encabezado.** Primero se quitan las columnas y filas vacías en toda la tabla. Una fila (o columna) es encabezado si
  todas sus celdas son `es_th`; o si todas van en `negrita` y las de la contigua no; o, si no hay marcas, si todas
  tienen texto no numérico y la contigua tiene al menos una celda numérica. Se prueba arriba, abajo, izquierda y derecha, en ese orden. Un
  encabezado a la izquierda o a la derecha se transpone: cada registro queda en una fila. Sin encabezado reconocible
  la tabla es `sin_encabezado`: sus filas van sin pares (no es deficiente).
- **Encabezado partido.** La fila siguiente al encabezado también es encabezado si cumple la misma marca (`es_th` o
  `negrita`) o, sin marcas, si no tiene números y la siguiente sí. Las filas de encabezado consecutivas se unen
  columna a columna con un espacio. Las celdas combinadas repiten su texto en cada columna que abarcan.
- **Continuación.** La primera tabla de una página sin encabezado reconocible, con el mismo número de columnas que la
  última tabla de la página anterior, hereda su encabezado (`encabezado_previo`). Funciona igual en PDF nativo y en
  OCR.
- **Número de fila.** `pdf.py` ya asigna cada carácter por el centro de su caja, así que esa regla no explica la
  página 35. La variante `numero_de_fila` de la fábrica reproduce el caso más probable: una columna de numeración sin
  borde vertical. El dev lo investiga con ella. Si el código actual ya la lee bien, el escenario se justifica en verde
  en el commit del tester y se anota en `## Desviaciones` que la causa real queda sin reproducir.
- **Tabla girada sin `/Rotate`.** Señal de MJ (comentario del 16-dic): todo el texto de fuera de la tabla está girado.
  Solo entonces se lee la tabla en la orientación del texto, y nunca en una página sin texto fuera de la tabla. MJ la midió solo en el pliego de la demo (ninguna página
  la cumple), así que la evaluación local informa cuántas páginas la cumplen en cada pliego que se lea. Las tablas
  derechas con celdas en vertical (#79) no cambian.
- **Estructura no recuperada.** Las filas con un número de columnas que difiere en más de una del más frecuente, o un
  HTML del OCR que no se puede convertir en celdas, dan `None`. La tabla se guarda como bloques `texto`: una por fila
  con las celdas unidas por ` | `, o, si el HTML no da celdas, su texto sin etiquetas. La página lleva
  `tabla_sin_estructura`. Una tabla `sin_encabezado` sí tiene estructura: sus filas son `fila_tabla` con
  `texto_extraccion` nulo.
- **Cita con encabezados** (29-dic, tras la evaluación local de #151). El prompt pide copiar la fila entera y la fila
  llega en pares, así que el modelo los copia; al verificar solo contra `texto`, `S1-06-extraccion` bajó al 87,5 % de
  citas verificadas. Regla nueva, en `dominio`:
  - primero se busca la cita en `texto`, como hasta ahora: si aparece, nada cambia;
  - si no, se busca en los pares enviados, con la misma normalización. La cita tiene que ser uno o varios pares
    completos y seguidos, de una fila o de varias filas seguidas de la página. Un par cortado (`Valor: 1` donde pone
    `Valor: 10`), un encabezado solo, alterado o de otra celda, y una mezcla con texto de fuera de la tabla se descartan;
  - `texto_literal` es el `texto` de la fila entera (o de las filas, unidas por ` | `), que es lo que pide el prompt:
    una celda suelta (`1,5`) no diría qué mide a la validación, a la valoración ni a quien revisa;
  - si la cita no cubre filas enteras, la huella sale del literal y de los pares citados: dos requisitos de una misma
    fila siguen siendo dos. Si las cubre, sale del literal, como en una cita sin encabezados;
  - si los mismos pares están en varios sitios, primero valen los que cubren filas enteras (una fila con una celda vacía
    puede ser parte de otra más larga). Si aun así el `texto` normalizado de las filas es distinto, no se sabe cuál se
    cita y la propuesta se descarta; si es el mismo, vale la primera. El bloque, el localizador y el fragmento son los de
    la primera fila citada;
  - límites: un valor que contiene ` | ` cuenta como varios trozos, y una cita puede acabar en uno de ellos. Dos
    requisitos de una misma fila se ven con el mismo texto, y la validación y la valoración reciben las celdas sin
    encabezados, como antes de este change.
- **Comprobaciones locales** (rutina de la fila `S2-04-ocr`, ampliada aquí). Las escribe Fabián a mano, mirando las
  páginas escaneadas, en la tabla de `docs/spikes/ocr-comprobaciones.md` antes de la ventana HITL-4 de esta historia.
  Usan dos tipos nuevos, con las mismas columnas:
  - `celda`: «Debe aparecer» es el par `encabezado: valor` y «Junto a», el texto que identifica la fila (por ejemplo,
    `SA-MC-032-2025`). Acierta si el par está en el `texto_extraccion` de la fila que contiene ese texto. Se escribe
    una por cada celda de las filas elegidas;
  - `identificador`: «Debe aparecer» es el número y «Junto a», el nombre de lo que identifica. Acierta si los dos
    están en el mismo bloque. Solo se comprueba: no hay campo nuevo;
  - la rutina lee la tabla de ese archivo. Las comparaciones normalizan las tildes y cuentan aparte las añadidas por
    el OCR.
- **Grabaciones.** Cambia la petición de las páginas con tabla. La sesión del run (S2-plan §4.11, P7) regraba con
  `make grabar PRUEBA=…` las pruebas cuyas peticiones cambian (las de páginas con tabla) y, en cascada, las de
  validación y valoración que dependan de esas respuestas. Después borra las grabaciones que ya no reproduce ninguna
  prueba. El commit es `Role: dev` y solo toca `backend/tests/grabaciones/**`. El PR lista las regrabadas y las
  borradas.

## Respuestas de la lectura en frío (DoR, 19-dic)

Responde al informe del lector en frío de EBI-135. Manda sobre lo anterior de este archivo.

1. **`make grabar`.** Lo lanza la sesión del run (modo B) con la autorización de MJ, como en S1 (S2-plan §4.11).
   Commit `Role: dev`, solo en `grabaciones/**`. No cambia `.claude/**`.
2. **Qué se regraba.** El prompt no cambia (P24), así que su versión no invalida las grabaciones. Se regraban las
   peticiones de páginas con tabla y, en cascada, lo que dependa de sus respuestas (validación, valoración y G3). Las
   huérfanas se borran (Decisions, «Grabaciones»).
3. **Versión del prompt.** No hay versión nueva (P24): EBI-136 sigue siendo el prompt v2 del Sprint 3.
4. **Número de fila.** La regla del centro de caja ya existe. La fábrica reproduce una columna de numeración sin
   borde. Si sale bien con el código actual, el escenario se justifica en verde y se anota (Decisions).
5. **Encabezado.** `normalizar_tabla` recibe `Celda(texto, negrita, es_th)` y `tabla_desde_html` devuelve `Celda`;
   la regla del encabezado partido usa esas marcas (Decisions).
6. **Comprobaciones de celda e identificador.** Las escribe Fabián a mano en `docs/spikes/ocr-comprobaciones.md`,
   antes de la ventana HITL-4, con los tipos `celda` e `identificador` de Decisions. La rutina las lee de ahí. El
   archivo entra en el Contact set.
7. **Fila de encabezado.** No es `fila_tabla`: es un bloque `encabezado` (`p. N, tabla T, encabezado`). Los recuentos
   de «Pares encabezado y valor» cuentan solo las filas de datos.
8. **Tabla sin estructura.** Bloques `texto`, uno por fila (o el texto sin etiquetas si el HTML no da celdas), y la
   marca en la página. La prueba afirma `tipo == "texto"`.
9. **Identificadores.** Solo se comprueban; no hay campo nuevo.
10. **Tabla girada.** La señal se aplica solo si todo el texto de fuera de la tabla está girado, y nunca en una
    página sin ese texto. La evaluación local informa de cuántas páginas la cumplen, y MJ lo revisa en HITL-4.
11. **Localizador.** T cuenta todas las tablas de la página en orden, nativas y de OCR juntas. F es la fila de datos
    después de transponer. Los bloques ya leídos conservan `p. N` hasta que se vuelvan a leer.
