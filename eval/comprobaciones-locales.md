# Comprobaciones locales

Único mecanismo para comprobar algo sobre documentos reales (S1-04, EBI-44). Cada fila es una comprobación contra la
API levantada en local, con la cuenta de administración (o la de empresa que diga la fila) de `make cuentas`.

- **Quién la lanza.** Un ingeniero, en su máquina, con `make comprobar-local RAIZ=<carpeta local del gold set>`. No es una prueba de pytest, no corre
  en la CI y los agentes no la lanzan ni leen sus archivos.
- **Archivo.** Ruta relativa a la carpeta local del gold set (`$SECOPILOT_GOLD_DIR`). Los documentos nunca entran en
  el repositorio.
- **Resultado.** `eval/corridas/comprobaciones-<fecha>.md`, solo con valores agregados (páginas, recuentos,
  huellas iguales o no), nunca texto de los documentos. El ingeniero pega la salida en el PR de la historia
  (`## Evaluación local`, si es HITL-4) y en el close.
- **Filas nuevas.** Cada historia añade las suyas en su PR; esta tabla es ruta protegida (`eval/**`), así que ese PR
  lleva `hitl-approved`. Las del Sprint 1 las dejó el PR de planning (S1-01, decisión P2), y las del Sprint 2, el suyo (S2-01, L1). La columna «Id» es la clave de la rutina en `secopilot.harness.comprobaciones_locales` (`RUTINAS`); una fila sin rutina sale como «sin rutina, se salta».
- **Columna «Archivo» por completar.** Donde dice `<por completar>`, el ingeniero escribe el nombre exacto antes de
  la primera corrida; el planning no lee la carpeta del gold set.

| Id | Issue | Perfil | Archivo (bajo `$SECOPILOT_GOLD_DIR`) | Orden | Valor esperado |
|---|---|---|---|---|---|
| S1-04-sha | S1-04 · EBI-44 | administración | `CO1.NTC.10633812/1-Pliegos/PLIEGO DE CONDICIONES DEFINITIVO SAMC-014-2026.pdf` | Crear un borrador, adjuntar el archivo y descargar su contenido | El SHA-256 descargado es igual al del archivo |
| S1-05-lectura | S1-05 · EBI-66 | administración | El mismo pliego de S1-04-sha | Esperar a que el documento quede «Procesado» y pedir sus bloques | 68 páginas con bloques, ninguna «requiere OCR»; las filas de tabla de las páginas 18 y 19 salen sin intercalar con el texto |
| S1-06-extraccion | S1-06 · EBI-69 | administración | El mismo pliego de S1-04-sha | Esperar a que termine la extracción | Sin valor esperado: propuestas por página, % con cita verificada, propuestas descartadas y segundos por página (evaluación HITL-4 de S1-06 y S1-07, antes de `make eval`) |
| S1-09a-repositorio | S1-09a · EBI-94 | empresa (`SINT-A`) | `CO1.RPL.4734927/evidencias` | Cargar los documentos en el repositorio y esperar a «Procesado» con la indexación hecha | 32 páginas leídas, 2 marcadas «requiere OCR» |
| S1-09b-indexacion | S1-09b · EBI-131 | empresa (`SINT-A`) | Los documentos de S1-09a-repositorio, con el embebedor real (bge-m3) | Esperar a «Procesado» | Sin valor esperado: fragmentos por documento, páginas sin fragmentos, segundos por página y memoria máxima del embebedor |
| S1-11b-valoracion | S1-11b · EBI-132 | empresa (`SINT-A`) | Los documentos de S1-09a-repositorio | Publicar la licitación del pliego de S1-06-extraccion (administración confirma sus requisitos pendientes), postular, vincular todos los documentos al primer requisito de existencia y representación legal y al primero de la categoría experiencia, confirmar y esperar el resultado | Sin valor esperado: se informan la categoría, la página, el estado, el origen, si la cita de la evidencia se verificó, el motivo y la confianza, por requisito |
| S2-02-zip | S2-02 · EBI-46 | administración y empresa (`SINT-A`) | `CO1.NTC.10040840/1-Pliegos/07. Cotizaciones.zip` y `CO1.NTC.10040840/1-Pliegos/FORMATOS.zip` | Adjuntar los dos ZIP a un borrador y cargarlos en el repositorio de `SINT-A`; esperar a que se expandan | `07. Cotizaciones.zip`: 15 documentos con su ruta interna (dos ZIP anidados); `desktop.ini` se ignora sin contar como rechazo. `FORMATOS.zip`: antes de S2-03, sus 8 archivos salen rechazados por `formato_no_admitido`; desde S2-03, 7 DOCX y 1 XLSX. Mismo resultado en los dos orígenes |
| S2-04c-calidad | S2-04c · EBI-155 | administración | El pliego de S1-04-sha y, desde S2-04, `CO1.NTC.10633812/1-Pliegos/FIJACION DE INDICADORES.pdf` | Adjuntar y esperar a que termine la `lectura`; no hace falta esperar a la extracción | Sin valor esperado: calidad por página (mínima, mediana y páginas bajo el umbral) por documento, para recalibrar `calidad_lectura_umbral` en el close. Antes de S2-04, las páginas escaneadas salen con calidad nula |
| S2-03-formatos | S2-03 · EBI-47 | administración | `CO1.NTC.8064830/1-Pliegos/ANEXO 001 PLIEGO DE CONDICIONES DEFINITIVO.docx`, `CO1.NTC.10040840/1-Pliegos/06. Estudio de Mercado.xlsx` y `CO1.NTC.10633812/1-Pliegos/Index.html` | Adjuntar y pedir los bloques | La rutina informa de los bloques por tipo y de que ninguno queda sin localizador. Después, el ingeniero abre cada archivo, elige 3 fragmentos y comprueba a mano que su bloque lleva el localizador correcto; anota en el PR solo «3 de 3» por archivo, sin texto del documento |
| S2-04-ocr | S2-04 · EBI-48 | administración | `CO1.NTC.10633812/1-Pliegos/FIJACION DE INDICADORES.pdf`, con el motor real (`make ocr`) en el Mac de referencia | Adjuntar y esperar a «Procesado» | Las comprobaciones de `docs/spikes/ocr-comprobaciones.md`, con las de celda (valor, fila y encabezado) e identificador (número y nombre). Se informan los segundos por página y las páginas en paralelo |
| S2-05-clasificacion | S2-05 · EBI-78 | administración | Los 12 archivos de `CO1.NTC.10633812/1-Pliegos/` (11 PDF e `Index.html`) | Adjuntarlos a un borrador y esperar a que termine la clasificación (llama al modelo) | `PROYECTO PLIEGO DE CONDICIONES SAMC-014-2026.pdf`: pliego, proyecto; `PLIEGO DE CONDICIONES DEFINITIVO SAMC-014-2026.pdf`: pliego, definitivo; `Index.html`: cuestionario. Se informa el rol y la versión de los demás |
