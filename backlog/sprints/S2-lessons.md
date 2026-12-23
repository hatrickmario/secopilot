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
