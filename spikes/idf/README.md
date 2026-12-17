# Spike S1-11b · IDF compartido de Qdrant

Pregunta: ¿cambia el IDF compartido de la colección de Qdrant las evidencias que ve el modelo al valorar un requisito?
Es la opción A que aprobó MJ en el PR #76: datos sintéticos con la evidencia sembrada en páginas conocidas, sin
anotar documentos reales.

## Por qué la pregunta

La rama léxica del índice guarda los términos con `modifier: idf`. Qdrant calcula ese IDF sobre toda la colección,
también cuando la consulta filtra por `owner_id` y `documento_id`. Las pruebas de G1 usan `IndiceFragmentosMemoria`,
cuyo BM25 calcula el IDF solo con los fragmentos de la empresa, así que ninguna prueba ve este efecto. Con muchas
empresas en la colección, el peso de cada palabra de un requisito depende de lo que cargaron las demás.

## Qué hace

`medir_idf.py` genera empresas `SINT-` con sus documentos (existencia, experiencia, financieros, RUP, hojas de vida,
póliza e ISO) a partir de plantillas, con respuestas sembradas para 14 requisitos de `SINT-A`: 10 que repiten las
palabras de la respuesta y 4 parafraseados, que comparten pocas palabras con ella. Indexa a `SINT-A` con la clase del
producto (`IndiceFragmentosQdrant`) en una colección sola y en tres compartidas, y busca cada requisito con las reglas
del producto (`fusionar`, el reordenador y los parámetros de ADR-003 §2.2). Lo repite con `SINT-A` pequeña (23
páginas, como S1-09a) y grande (94 páginas).

## Ejecución

Desde `backend/`:

```bash
# Qdrant en memoria (qdrant-client local) y modelos deterministas: segundos, sin red ni servicios
uv run python ../spikes/idf/medir_idf.py

# Lo que cuenta: Qdrant del stack, bge-m3 y bge-reranker-v2-m3. Lo lanza un ingeniero en el Mac
make up
uv run --extra modelos python ../spikes/idf/medir_idf.py --modelos reales --qdrant-url http://localhost:6333
```

Escribe `docs/spikes/idf-compartido.md`. Con `--qdrant-url` crea colecciones `sint_idf_*` y las borra al terminar;
no toca la del producto. No lee el gold set ni `.env`.

## Resultado con modelos deterministas (17-dic-2026)

La tabla está en la versión anterior de `docs/spikes/idf-compartido.md` (commit `5413fb6`). En resumen:

- Ninguna colección compartida pierde evidencias de forma sistemática. El recall@6 de lo que ve el modelo se mueve en
  un solo requisito de 14, el parafraseado `p-capacidad-juridica`, que está en el límite: con `SINT-A` pequeña la
  colección compartida lo gana (0,86 → 0,93) y con `SINT-A` grande lo pierde (0,93 → 0,86).
- De los 6 fragmentos que ve el modelo, entre el 90 % y el 100 % son los mismos que con la colección sola. El peor
  caso es el esperado: 20 empresas del mismo sector que `SINT-A`.
- Con estos modelos la rama densa no aporta nada (el embebedor determinista es un hash) y el reordenador cuenta
  palabras, así que las diferencias salen solo del IDF. Es una cota de lo que puede mover el IDF, no del recall real.

Límites: texto de plantilla, 14 requisitos y una sola semilla. El IDF de Qdrant en memoria es el del servidor
(`ln(1 + (N − n + 0,5) / (n + 0,5))` sobre toda la colección, comprobado con un caso de 10 puntos), pero la corrida con
el servidor lo confirma.

## Resultado con modelos reales (17-dic-2026)

Corrida en el Mac con Qdrant del stack, bge-m3 y bge-reranker-v2-m3 (170 s). `docs/spikes/idf-compartido.md` tiene la
tabla. **Cumple el criterio de salida**, con poco margen en iguales@6:

- El recall@6 al modelo no baja en ningún escenario compartido: con `SINT-A` pequeña se queda en 1,00 y con `SINT-A`
  grande sube de 0,90 a 0,98.
- iguales@6 es 0,99 o más con `SINT-A` pequeña y 0,90 con `SINT-A` grande en los tres escenarios compartidos (mínimo
  exigido: 0,9). Con la grande cambian tres requisitos: `liquidez`, `poliza` y `p-capacidad-juridica`.
  El 0,90 son 76 de 84 fragmentos (0,905); con uno menos (75, 0,893) no cumpliría.

## Criterio de salida

Con la corrida de modelos reales:

- Si en todos los escenarios compartidos el recall@6 al modelo no baja más de 0,05 frente a «sola» e iguales@6 es al
  menos 0,9, la colección compartida se queda como está (ADR-003 §2.2) y se cierra la pregunta.
- Si no, se abre una historia para que la rama léxica no dependa de otras empresas: guardar los vectores con un peso
  BM25 calculado por empresa (sin `modifier: idf`) o una colección por empresa. Se decide en el planning siguiente.
