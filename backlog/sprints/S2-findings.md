# S2 · Hallazgos

Hallazgos del Sprint 2, de los agentes del run y de Gate 2. No bloquearon la fusión. Las propuestas que cambian el
backlog, el PRD o un contrato las aceptan los ingenieros (HITL-2).

| # | Origen | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|
| 1 | EBI-147 | Faltan pruebas: el id del documento ganador en la carrera de subida, un lote de dos archivos en el que falla el segundo y el fallo de `ejecuciones.abrir` en el repositorio | Gate 2 de #128 | Añadirlas con la siguiente historia que toque `servicios/subida.py` (S2-02) |
| 2 | EBI-153 | Si se confirma el descarte de una propuesta y se abre el de otra antes de la respuesta, se cierra el segundo formulario. Es anterior a la historia | `DetalleLicitacion.tsx`, `confirmarDescarte`; #129 | Corregirlo en S2-09, que toca esa pantalla |
| 3 | EBI-153 | No hay prueba de un descarte rechazado por la API (409 o 422) | Gate 2 de #129 | Añadirla en S2-09 |
| 4 | EBI-141 | Si la publicación gana a una subida y además falla el borrado que la compensa, o cae la API en ese momento, el documento queda en la licitación publicada, sin trabajo de lectura | `servicios/subida.py`, `deshacer`; #130 | Decidir si S2-08 inserta el documento en la transacción que bloquea la licitación, como hace `decidir` |
| 5 | EBI-141 | Un reintento de extracción sobre una licitación publicada vuelve a llamar al modelo, aunque su resultado se descarte. Al agotar intentos, `reencolar_vencidos` cierra sin evento ni log | #130, Desviaciones | Revisarlo con la observabilidad |
| 6 | EBI-141 | `borrar_decisiones` está en el puerto y no lo usa nadie | #130, Desviaciones | Quitarlo si S2-08 no lo necesita |
| 7 | EBI-141 | Quedan dos lecturas sin bloqueo dentro de transacciones que después escriben (`PostulacionRepositorio.confirmar` y el cierre `fallido`). Pueden dar el error 1020 en una ventana muy estrecha | Lectura del código; no se ha reproducido | Revisarlas en EBI-142, que toca `confirmar`, o abrir una historia |
| 8 | EBI-154 | «Confirmar pendientes» sigue activo mientras la tabla carga o está filtrada por otro estado, y confirma propuestas que no están a la vista | #131 | Decidir si se desactiva o pide confirmación con el número |
| 9 | EBI-154 | La paginación por desplazamiento no detecta un alta y una baja simultáneas que dejen igual el total | #131, Desviaciones | Cursor en la API (S3-07) |
| 10 | EBI-145 | El design pedía descartar el requisito sembrado, pero la validación grabada lo deja validado y la API responde 409 | #133, Desviaciones | Aplicarlo al design en el close (L3) |
| 11 | EBI-142 | La pantalla de la postulación deshabilita «Confirmar» si hay un documento fallido y no ofrece quitarlo. La API ya lo permite, pero en la interfaz la empresa sigue bloqueada | `frontend/src/pantallas/Postulacion.tsx`; #134 | Historia de interfaz para quitar evidencias y señalar las ilegibles |
| 12 | EBI-142 | `confirmar_postulacion` abre la ejecución antes de la transacción. Si las evidencias cambian y reintenta, queda una ejecución sin trabajos. Es anterior a la historia | `servicios/postulaciones.py`; #134 | Abrirla dentro de la confirmación |
| 13 | EBI-142 | Un documento `sin_clasificar` o con `extraccion_fallida` se comunica como `evidencias-en-proceso`. Si dos pestañas guardan, el PUT gana la última escritura | Gate 2 de #134 | Resolver lo primero en S2-05 |
| 14 | EBI-149 | La prueba del documento retirado parchea `documentos.listar` en vez de `nombres`, y `recorrer` no comprueba el id del requisito | Gate 2 de #138 | Ajustarlas con la siguiente historia que toque esas pruebas |
| 15 | EBI-46 | `origen_zip_id` no tiene clave foránea y retirar un ZIP no retira sus hijos. Si el worker muere entre subir los hijos y cerrar, sus objetos quedan en S3. La interfaz no muestra los rechazados ni traduce las causas `zip_*` | `tasks.md` de `descomprimir-zip`; #140 | S2-08 retira los hijos; S2-09 muestra los rechazados; barrido de huérfanos en una historia posterior |
| 16 | EBI-140 | Todo texto nativo entre 15 y 75 grados sale como marca de agua. Unas cabeceras de tabla a 45 grados o un sello no llegan al modelo ni al índice, y el documento no lo avisa | Gate 2 de #141, reproducido | Decidir si se afina la regla (tamaño de letra o solape con texto recto) o si se avisa en el documento |
| 17 | EBI-155 | La lista del design da por ilegibles `y/o`, `10:00`, `SMMLV`, `1º`, `b)`, las palabras con guion, los correos, las comillas tipográficas y las viñetas de Word. Una página limpia puede bajar de 0,80 y sus propuestas se quedan sin validar | Gate 2 de #142: una lista de tres documentos con viñetas da 0,571 | Mirar la fila `S2-04c-calidad` con el pliego real y ampliar la lista antes de bajar el umbral |
| 18 | EBI-155 | En `eval/comprobaciones-locales.md`, `S1-11b-valoracion` va antes que `S2-04c-calidad` y publica la licitación, así que el segundo archivo ya no se puede adjuntar | Gate 2 de #142 La rutina ya no falla: informa del pliego y lo dice | Mover la fila antes de `S1-11b-valoracion` (ruta protegida) |
| 19 | EBI-140 | Una página que requiere OCR puede tener ya bloques `marca_agua`: si el OCR numera desde 0, choca con la clave única de `orden` | `dominio/bloques.py`; #141 | Que S2-04 numere después de los existentes |
| 20 | EBI-140 | Los documentos ya leídos conservan las letras de la marca hasta que se vuelvan a leer | Gate 2 de #141 | Reextraer (S2-08b) |
