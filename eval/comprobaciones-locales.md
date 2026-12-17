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
  lleva `hitl-approved`. Las del Sprint 1 las dejó el PR de planning (S1-01, decisión P2). La columna «Id» es la clave de la rutina en `secopilot.harness.comprobaciones_locales` (`RUTINAS`); una fila sin rutina sale como «sin rutina, se salta».
- **Columna «Archivo» por completar.** Donde dice `<por completar>`, el ingeniero escribe el nombre exacto antes de
  la primera corrida; el planning no lee la carpeta del gold set.

| Id | Issue | Perfil | Archivo (bajo `$SECOPILOT_GOLD_DIR`) | Orden | Valor esperado |
|---|---|---|---|---|---|
| S1-04-sha | S1-04 · EBI-44 | administración | `CO1.NTC.10633812/1-Pliegos/PLIEGO DE CONDICIONES DEFINITIVO SAMC-014-2026.pdf` | Crear un borrador, adjuntar el archivo y descargar su contenido | El SHA-256 descargado es igual al del archivo |
| S1-05-lectura | S1-05 · EBI-66 | administración | El mismo pliego de S1-04-sha | Esperar a que el documento quede «Procesado» y pedir sus bloques | 68 páginas con bloques, ninguna «requiere OCR»; las filas de tabla de las páginas 18 y 19 salen sin intercalar con el texto |
| S1-06-extraccion | S1-06 · EBI-69 | administración | El mismo pliego de S1-04-sha | Esperar a que termine la extracción | Sin valor esperado: propuestas por página, % con cita verificada, propuestas descartadas y segundos por página (evaluación HITL-4 de S1-06 y S1-07, antes de `make eval`) |
| S1-09a-repositorio | S1-09a · EBI-94 | empresa (`SINT-A`) | `CO1.RPL.4734927/<por completar>` (una carpeta con el certificado de existencia y los certificados de experiencia; se cargan todos sus PDF, sin subcarpetas) | Cargar los documentos en el repositorio y esperar a «Procesado» con la indexación hecha | 23 páginas leídas, 2 marcadas «requiere OCR» |
| S1-09b-indexacion | S1-09b · EBI-131 | empresa (`SINT-A`) | Los documentos de S1-09a-repositorio, con el embebedor real (bge-m3) | Esperar a «Procesado» | Sin valor esperado: fragmentos por documento, páginas sin fragmentos, segundos por página y memoria máxima del embebedor |
| S1-11b-valoracion | S1-11b · EBI-132 | empresa (`SINT-A`) | Los documentos de S1-09a-repositorio | Publicar la licitación del pliego de S1-06-extraccion (administración confirma sus requisitos pendientes), postular, vincular todos los documentos al primer requisito de existencia y representación legal y al primero de la categoría experiencia, confirmar y esperar el resultado | Sin valor esperado: se informan la categoría, la página, el estado, el origen, si la cita de la evidencia se verificó, el motivo y la confianza, por requisito |
