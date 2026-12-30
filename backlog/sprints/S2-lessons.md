# S2 · Lecciones

Lecciones del run del Sprint 2, escritas durante el run (L7 de S1). Se completan en el close.

| # | Lección | Evidencia | Cambio propuesto |
|---|---|---|---|
| L1 | En MariaDB, una lectura sin bloqueo al principio de una transacción de escritura provoca el error 1020 cuando otra confirma antes | G2 de #130 | Regla en ADR-008 §3.7: la primera sentencia es la que bloquea y las lecturas previas van en otra sesión |
| L2 | `make test` no ejecuta G2. Un retorno que pasa de `bool` a enum llega roto a la CI, y un enum siempre es verdadero | `test_cola_mariadb.py` en #130 | Al cambiar el tipo de retorno de un puerto, buscar sus usos en `tests/integracion` |
| L3 | En una refactorización sin cambio de contrato, el rojo solo sale de la interfaz interna | EBI-147 | Que `## Public interface` diga qué fases llama cada flujo |
| L4 | Los designs de interfaz no dicen qué pasa con un formulario abierto cuando otra acción recarga la tabla, ni dónde va el foco | #129 y #131: fallos hallados en Gate 2 | Añadir las dos preguntas a la lectura en frío de los changes de interfaz |
| L5 | Una API falsa que no aplica los límites de la real esconde el fallo que se quiere probar | La tabla larga pasaba en verde con 200 filas (EBI-153) | Que la API falsa aplique los límites y valores por defecto de `openapi.json` |
| L6 | Un design puede llevar código literal o pasos que nadie ha probado | `Config(**_entorno)` no asigna campos (EBI-154); el descarte imposible de EBI-145 | En la DoR, ejecutar las líneas literales y leer las grabaciones que se reutilizan |
| L7 | Un campo decimal se prueba también con más de 28 cifras y como número JSON: el redondeo y el paso por `float` no salen con valores normales | Gate 2 de #137 | Añadirlo a la lista de casos de los campos de importe |
| L8 | Una defensa que va antes de un analizador debe localizar los datos igual que él y fallar cerrada. El recuento propio de registros del ZIP daba 0 con un archivo manipulado que `zipfile` sí abría | Gate 2 de #140 | Preguntarlo en la lectura en frío de los changes con entradas hostiles |
| L9 | El Contact set olvida los consumidores de una firma que cambia: `api/**`, los tipos del frontend y ADR-008 | EBI-81, EBI-46 y EBI-155 | En la DoR, buscar los usos de cada firma de `## Public interface` |
| L10 | Una regla de texto escrita sin mirar un pliego real falla con su vocabulario normal | Hallazgo 17 | Probar la lista con textos típicos en la DoR |
| L11 | Añadir topes contra archivos hostiles rechaza también archivos válidos. La primera corrección de EBI-47 dejó ilegibles un libro con formato hasta la última fila y un DOCX con un logo SVG | Gate 2 de #145, dos rondas | Cada tope lleva dos pruebas: el archivo hostil y uno válido en el límite. Fijar los topes en el design |
| L12 | Una prueba que se salta los datos vacíos da por bueno el dato que se pierde | La celda combinada en vertical de EBI-47 | Que el tester pruebe una mutación por escenario antes de entregar el rojo |
| L13 | Un doble determinista que ignora su entrada esconde que se le manda la equivocada: el OCR de prueba leía los metadatos por número de página, y enviar siempre la imagen de la página 1 pasaba en verde | Gate 2 de #148 | Con cada doble, una prueba de lo que recibe: imagen, tiempo límite y dirección |
| L14 | El plan reservó un `make grabar` que no hacía falta: ninguna grabación sale de una página con tabla | EBI-135 | En la DoR, mirar qué fábricas alimentan las grabaciones antes de reservar una grabación |
| L15 | Unas reglas heurísticas escritas en prosa se contradicen entre sí. El tester lo vio al simularlas | Encabezado partido y continuación en EBI-135 | En la DoR, dar una tabla de casos con su resultado, no solo las reglas |
| L16 | `trace` busca `<change-id>:<slug>` también en los requisitos MODIFIED de otra capacidad, y solo se ve cuando G1 pasa entero | #156: cuatro escenarios de publicar, detectados después de grabar | En la DoR, escribir la lista de pruebas con el id del change |
| L17 | Un simulador que busca palabras en toda la petición también lee el fragmento vecino, y marca como dudoso un requisito que no lo es | EBI-84: dos pruebas en rojo sin fallo en el código | El `ClienteSimulado` mira solo `<propuesta>` |
| L18 | Al corregir un fallo de Gate 2 se arregla el caso descrito y quedan los vecinos | EBI-84: la cadena v1 a v3 y el reemplazo aún sin clasificar salieron en la segunda ronda | Escribir la prueba sobre toda la cadena y todos los estados del trabajo |
| L19 | El 100 % de ramas no prueba las reglas: cinco del design se podían romper con todo en verde | EBI-102, Gate 2 | El dev prueba una mutación por regla del design antes de entregar |
| L20 | Los design con reemplazos no dicen qué pasa cuando parte del contenido no cambia | EBI-84: ZIP por ZIP | En la DoR, añadir ese caso por cada tipo de contenedor |
| L21 | Fusionar con squash la base de una pila hace que el PR siguiente arrastre sus commits y falle `pr-metadata` | #161 y #163; arreglado con #169 | En una pila, fusionar siempre con commit de merge |
| L22 | Un cambio en un lector puede estropear documentos que no tienen el problema que arregla. El texto condensado salía desordenado con todas las pruebas en verde | Gate 2 de #170, dos rondas | Comparar la lectura nueva con la de `master` sobre documentos sin el problema, y variar cómo los dibuja cada generador (por celda, agrupado por fuente, justificado) |
| L23 | Las pruebas de un lector comparaban los bloques esperados y ninguna comprobaba que saliera todo el texto. Tres vueltas de revisión no vieron que se perdía | Evaluación local de #170 | Todo lector lleva una prueba de que ningún carácter de la página se queda fuera |
| L24 | Leer el pliego real sin modelo, y comparar solo recuentos y posiciones, encuentra los fallos del lector gratis y antes de gastar una corrida | #170 y #172 | En un cambio de `lectores/**`, hacer esa lectura antes de `S1-06-extraccion` |
