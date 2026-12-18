# ADR-003 — Arquitectura RAG para la siguiente fase: S5 con Qdrant server

| Campo | Valor |
|---|---|
| Estado | **Aceptado** (decisión del equipo, 2026-12-03) |
| Decisión | Arquitectura **S5** con **Qdrant server** como base de datos vectorial. Alternativa local definida: **LanceDB embebido** (variante S7). |
| Fechas | Mediciones 2026-11-30 (test v1) y 2026-12-01 (test v2, validación S9). Revisión del ADR 2026-12-03. Revisión 2026-12-12 (S0-14): correspondencia con los estados del PRD, regla de la confianza y valores de referencia (§ 2.4). Revisión 2026-12-18 (close del Sprint 1): índice implementado y su medida (§ 2.2). |
| Alcance | PoC **exploratorio y trazable**. No determina elegibilidad legal real y no está listo para producción. |
| Equipo de medición | MacBook M5 Pro, 48 GB de memoria unificada. No se midió en el equipo de 32 GB del encargo. |

## 0. Resumen ejecutivo

**Qué se decide.** La siguiente fase se construye sobre S5:
- recuperación híbrida local (embeddings bge-m3 + BM25 en español) almacenada en **Qdrant server**;
- reranker local bge-reranker-v2-m3;
- reglas deterministas sobre MariaDB;
- **Claude Haiku 5.5 por API** con salida JSON estricta;
- verificación de cada cita contra el texto fuente.

**Por qué Qdrant y no la base local.** En el PoC, Qdrant y LanceDB dieron **la misma calidad de recuperación** (recall@5 0,789 en ambos; diferencia de latencia de recuperación 1 ms). La elección no depende de la calidad medida. Depende de lo que exige la siguiente fase:
- más empresas y más documentos;
- acceso concurrente de varios usuarios;
- aislamiento por empresa;
- soporte del proveedor.

Qdrant es un servidor con API de red, filtros por empresa ya usados en el PoC, modo distribuido y oferta de soporte comercial. LanceDB es una biblioteca dentro del proceso de la aplicación. Esas capacidades de producto vienen de la documentación de cada proveedor: **el PoC no las probó** (§ 2.3).

**Valor para el negocio (medido en el PoC, extrapolado donde se indica).**

| Indicador | Resultado S5 | Por qué importa |
|---|---|---|
| "Cumple" falsos (declarar que la empresa acredita un requisito cuando no) | **0 en 159 ejecuciones** (51 test v1 + 108 test v2) | Es el error más costoso: lleva a presentar una oferta que será rechazada. |
| Citas verificadas sobre citas emitidas | **0,994** (v1) / **0,997** (v2) | Cada fila de la matriz se puede auditar contra el documento original. |
| Exactitud de cumplimiento (acepta escalamiento a humano como válido) | **0,941** (v1, 17 casos) / **0,944** (v2, 36 casos) | Proporción de requisitos con el estado correcto o escalado correctamente. |
| Latencia por requisito (p50 / p95) | **14,1 s / 29,8 s** (v1) | Unas 2,3 h por pliego de 600 requisitos en serie (extrapolación; no se midió en paralelo). |
| Costo de API por pliego de 600 requisitos | **≈ USD 1,5** (extrapolado de 51 ejecuciones) | El costo variable es despreciable frente al tiempo del analista. |
| Memoria en el equipo | ≈ 2–2,5 GB (suma de componentes medidos) | Cabe en el equipo de 32 GB del encargo (estimado, no medido allí). |

**Qué no se afirma.**
- Las muestras son pequeñas (17 y 36 casos de test), así que no hay significancia estadística.
- La salida es una ayuda para un revisor humano, no un dictamen jurídico.
- Los documentos y el contexto recuperado salen del equipo hacia la API de Anthropic (§ 6).

## 1. Contexto y problema de negocio

Una empresa colombiana que evalúa presentarse a un proceso de SECOP II necesita responder, requisito por requisito, dos preguntas:
1. ¿Este requisito del pliego **le aplica**?
2. ¿Tiene **evidencia documental** para acreditarlo?

Hoy esa revisión es manual. Un pliego tiene del orden de 500–700 requisitos, que se cruzan con los documentos de la empresa: RUT, certificados de existencia, estados financieros, experiencia y similares.

El sistema produce una **matriz requisito–evidencia–cumplimiento**. Cada fila tiene:
- un estado de aplicabilidad;
- un estado de cumplimiento;
- citas textuales verificadas contra el documento fuente;
- separación entre hechos e inferencias;
- escalamiento a revisión humana cuando la evidencia falta o se contradice.

**Orden de prioridad fijado por el encargo:** 1) calidad de la evidencia y de las citas; 2) latencia; 3) costo y operación.

**Estados de salida**
- **Aplicabilidad:** `aplica`, `no_aplica`, `requiere_revision`.
- **Cumplimiento:** `cumple`, `no_cumple`, `evidencia_insuficiente`, `requiere_revision_humana`.
- **Regla de seguridad:** el LLM propone y una política en código decide. Ningún `cumple` o `no_aplica` llega a la matriz sin una cita verificada que lo respalde.

**Muestra del PoC**
- **Procesos reales:**
  - licitación ONBASE de la CNSC;
  - mínima cuantía de ARC;
  - mínima cuantía de ISER.
- **Empresas reales:** 3, con documentos aportados en otras convocatorias.
- **Datos de prueba:** entidades sintéticas rotuladas `SINT-*`, que no describen empresas reales.
- **Corpus de la evaluación v1:**
  - 89 documentos, de los que 83 tienen capa de texto;
  - 6 PDF escaneados excluidos, porque el OCR queda fuera de alcance;
  - 2.102 fragmentos indexados.
- **Validación S9:** se añadieron 2 procesos y 3 empresas sintéticos; el índice pasó a 105 documentos y 2.142 fragmentos.
- **Base estructurada:** MariaDB, fijada por un ADR anterior. Contiene los hechos tabulados de las empresas: indicadores financieros, fechas y vigencias.

## 2. Decisión

### 2.1 Arquitectura decidida: S5 con Qdrant server

El sistema tiene dos flujos.
- **Indexación:** se ejecuta por lote cuando se cargan documentos de un proceso o de una empresa.
- **Consulta:** se ejecuta por cada requisito del pliego.

La base de datos vectorial (Qdrant) es el punto donde ambos flujos se encuentran.

```mermaid
flowchart TD
    subgraph ING["Indexación (por lote, al cargar documentos)"]
        direction TB
        DOCS["Documentos con capa de texto<br/>pliegos del proceso y documentos de la empresa"] --> CH["Fragmentación parent-child<br/>numeral hijo + sección padre + filas de tabla"]
        CH --> EMB_I["bge-m3 local en MPS<br/>vector denso de 1.024 dimensiones"]
        CH --> MAP["Mapa de fragmentos en memoria<br/>texto completo de hijos y padres"]
    end

    EMB_I -- "upsert: vector + texto + owner_id" --> QD
    QD[("BASE DE DATOS VECTORIAL<br/>Qdrant server 1.20.2 en contenedor<br/>colección de fragmentos:<br/>· vector denso, distancia coseno<br/>· índice full-text BM25, Snowball español<br/>· índices de payload: owner_id, owner_type, level, doc_id")]
    DB[("MariaDB 12.3<br/>hechos tabulados de la empresa<br/>usuario de solo lectura")]

    subgraph QRY["Consulta (por requisito)"]
        direction TB
        Q["Requisito del pliego + empresa + proceso"] --> RT["Ruteo por categoría<br/>reglas"]
        RT --> EMB_Q["bge-m3: vector de la consulta"]
        EMB_Q -- "búsqueda densa<br/>filtro owner_id, 30 candidatos" --> QD
        RT -- "búsqueda BM25<br/>filtro owner_id, 30 candidatos" --> QD
        QD --> FU["Fusión convexa<br/>0,2 denso + 0,8 BM25, 20 candidatos"]
        FU --> RR["Reranker bge-reranker-v2-m3 local<br/>6 fragmentos empresa + 3 del proceso"]
        RR --> PX["Expansión a sección padre<br/>solo fragmentos del proceso, máx. 2.500 caracteres"]
        MAP --> PX
        RT -- "SQL parametrizado" --> DB
        DB --> DET["Comprobaciones deterministas en código<br/>números, fechas, vigencias, conflictos"]
        PX --> LLM["Claude Haiku 5.5 por API<br/>JSON Schema estricto"]
        DET --> LLM
        LLM --> VER["Verificación de citas por subcadena<br/>contra el texto fuente"]
        MAP --> VER
        VER --> POL["Política de abstención<br/>el código decide el estado final"]
        DET --> POL
        POL --> OUT["Fila de la matriz<br/>estado + evidencia tipada + citas verificadas"]
    end

    OUT --> TR["Trazas OTel + OpenInference<br/>Phoenix sobre SQLite y JSONL"]

    classDef vdb fill:#E1F5EE,stroke:#0F6E56,stroke-width:3px,color:#085041
    classDef sdb fill:#E6F1FB,stroke:#185FA5,color:#0C447C
    classDef api fill:#FAEEDA,stroke:#854F0B,color:#633806
    class QD vdb
    class DB sdb
    class LLM api
```

### 2.2 Componentes y parámetros congelados

Los valores de esta tabla son los que se midieron en test. Cambiar cualquiera de ellos exige volver a medir.

| Componente | Elección | Parámetros |
|---|---|---|
| Base de datos vectorial | **Qdrant server 1.20.2** (imagen `qdrant/qdrant:v1.20.2`, un nodo) | Una colección; vector `dense` de 1.024 dimensiones con distancia coseno; índice full-text con tokenizer `word`, minúsculas, ASCII folding, stopwords y stemmer Snowball en español, con `scoring=True` (BM25 en el servidor); índices de payload `owner_id`, `owner_type`, `level`, `doc_id` |
| Aislamiento por empresa / proceso | Filtro `owner_id` en cada búsqueda | Ninguna búsqueda devuelve fragmentos de otra empresa |
| Fragmentación | Parent-child | Numeral hijo, sección padre y filas de tabla como fragmentos propios |
| Embeddings | BAAI/bge-m3 (licencia MIT), local en MPS | Sin prefijos |
| Recuperación híbrida | Dos búsquedas en Qdrant y fusión convexa en código | 30 candidatos por rama; peso denso alpha = 0,2, ajustado solo con dev; 20 candidatos tras la fusión |
| Reranker | bge-reranker-v2-m3, local | 6 fragmentos de la empresa y 3 del proceso pasan al LLM |
| Contexto del proceso | Expansión a la sección padre | Máximo 2.500 caracteres por padre |
| Hechos estructurados | MariaDB 12.3 | SQL parametrizado por categoría y umbral; usuario de solo lectura |
| Generación | **Claude Haiku 5.5 por API** (`claude-haiku-5-5`) | Salida estricta con JSON Schema; esfuerzo `medium`; 1 reintento si el JSON es inválido; prompt `judgement-v1.2` |
| Control | Verificación de citas por subcadena y política `policy-v1.2` | Una cita cuyo texto no aparece en el fragmento se descarta |
| Trazabilidad | OpenTelemetry + OpenInference | Phoenix (SQLite) y JSONL por ejecución |

**Lo que implementó el Sprint 1 (S1-09b, #70; medido en #89).** El índice se aparta de esta tabla en cuatro puntos, aprobados por los ingenieros al revisar #70 (16-dic):

- La rama léxica es un vector disperso `lexico` calculado en el cliente (términos en minúsculas y sin tildes, hash estable) con `modifier: idf` en Qdrant, en vez del índice full-text del servidor. No usa stemmer ni stopwords.
- El vector denso se llama `denso` y el payload usa `documento_id`, no `dense` y `doc_id`, por la convención de nombres de ADR-008 §3.6.
- El padre de un fragmento es la página, no la sección: los hijos son grupos de líneas de hasta 800 caracteres y cada fila de tabla.
- Hay una sola colección para todas las empresas, con filtro por `owner_id` en cada consulta, así que el IDF de la rama léxica se comparte entre empresas.

Como cambiar un parámetro congelado exige volver a medir, el spike de #89 lo midió con bge-m3, el reranker y Qdrant real sobre datos sintéticos: cumple el criterio de salida de `spikes/idf/README.md` con poco margen (iguales@6 = 0,905). La colección compartida se queda (MJ, 17-dic). Si la evaluación con el gold set de S2-11 en adelante baja de ese criterio, se reabre con una colección por empresa o con el full-text del servidor.

**Por qué salida JSON estricta.** Se usa por formato, no por rendimiento: el código necesita leer campos fijos de la respuesta (estados, citas con fragmento y texto, IDs de hechos) para verificar citas y aplicar la política de forma determinista. "Estricta" significa que la API restringe la generación al JSON Schema del contrato. En S5 dio JSON válido al primer intento en el 100 % de las ejecuciones, sin reintentos; S2, sin esa garantía, tuvo 22 % de JSON inválido. El esquema garantiza la forma de la respuesta, no que su contenido sea correcto; eso lo controlan la verificación de citas y la política.

`policy-v1.2` y `judgement-v1.2` son los cambios S9 adoptados. Se describen en § 4.3 y en test v2 no empeoraron a S5.

### 2.3 Por qué Qdrant server es la base de datos vectorial

**Lo que el PoC midió.** Qdrant no tiene desventaja de calidad frente a LanceDB:

| Medida (test v1, 17 casos × 3 repeticiones) | Qdrant (S5) | LanceDB (S7) |
|---|---|---|
| Recall@5 / MRR / nDCG@10 | 0,789 / 0,758 / 0,726 | 0,789 / 0,758 / 0,727 |
| Latencia de recuperación p50 | 16 ms | 15 ms |
| Exactitud de cumplimiento, repetición 0 / todas las repeticiones | 0,941 / 0,941 | 0,941 / 0,922 |
| Consistencia de etiquetas entre repeticiones | 0,941 | 0,882 |
| Precisión de citas | 0,994 | 0,994 |
| Tiempo de indexación (2.142 fragmentos, embeddings incluidos) | 117 s | 134 s |
| Memoria del almacén | 359 MiB (contenedor) | dentro del proceso de la aplicación |
| Servicios que operar | Qdrant, MariaDB, Phoenix, API | MariaDB, Phoenix, API |

Las diferencias en exactitud y consistencia entre repeticiones vienen del LLM, no del almacén: la recuperación es idéntica. Están dentro del ruido de una muestra de 17 casos.

**Lo que la siguiente fase requiere y Qdrant ofrece.** Esto sale de la documentación de Qdrant. **No se probó en el PoC:**

1. **Escala en documentos.**
   - Modo distribuido con fragmentación de colecciones (sharding) y réplicas.
   - Snapshots para respaldo y restauración.
   - El índice crece sin cambiar el código de la aplicación.
2. **Escala en empresas.**
   - El aislamiento por `owner_id` ya funciona en el PoC.
   - Qdrant documenta un índice de payload marcado como tenant para optimizar colecciones con muchos inquilinos.
   - También documenta sharding definido por el usuario, para separar inquilinos grandes.
3. **Varios usuarios y procesos.** Es un servicio con API REST y gRPC: varias instancias de la aplicación leen y escriben el mismo índice sin compartir archivos.
4. **Soporte.** Qdrant ofrece servicio gestionado y soporte comercial. LanceDB también tiene oferta comercial, pero **no se evaluó**; lo medido fue LanceDB OSS embebido.

**Orden de magnitud del almacenamiento (cálculo, no medición).**
- Un vector de 1.024 dimensiones en float32 ocupa 4 KiB.
- 2.142 fragmentos ≈ 8,4 MiB de vectores.
- 1 millón de fragmentos ≈ 3,9 GiB de vectores, sin contar el índice HNSW, el payload ni el índice full-text.

**Costo de esta elección frente a la alternativa local.** Hay que operar un servicio más: contenedor, volumen persistente, actualizaciones y respaldo. Al nivel de calidad medido, ese es el único costo.

### 2.4 Estados del producto, confianza y valores de referencia (revisión S0-14)

Los estados de este ADR son los del PoC. El producto usa los del PRD §5.2, y si discrepan, manda el PRD. La política en código traduce los primeros a los segundos.

**Cumplimiento**

| PoC (este ADR) | PRD §5.2 | Cómo se decide |
|---|---|---|
| `cumple` | Cumple | Igual que en el PoC: necesita una cita verificada de la evidencia y del requisito |
| `no_cumple` | No cumple | Hay evidencia con cita verificada y contradice el requisito |
| `evidencia_insuficiente` | **Insuficiente** | Hay al menos un fragmento pertinente con cita verificada, pero no acredita todo el requisito: vencido, parcial u otro titular |
| `evidencia_insuficiente` | **Sin evidencia** | La recuperación no trae ningún fragmento pertinente, o ninguna cita se verifica. El PoC juntaba los dos casos; el producto los separa porque piden acciones distintas al usuario |
| `requiere_revision_humana` | Incierto | Más el eje de revisión en «Pendiente» |
| — | No analizado | Lo pone el código cuando el análisis falla o no se ha ejecutado; el modelo nunca lo emite |

**Aplicabilidad**

| PoC (este ADR) | PRD §5.2 | Cómo se decide |
|---|---|---|
| `aplica` | Aplica | — |
| `no_aplica` | No aplica | Necesita cita verificada, como en el PoC |
| `requiere_revision` | Por determinar | Su cumplimiento queda «Incierto» |
| — | No valorable, con su motivo | Lo asigna la extracción con los cinco motivos del PRD. Esos requisitos no se valoran ni entran en ningún denominador |

Los **ponderables** (Obtenible, Parcial, No obtenible, Incierto, No analizado) y el **eje de revisión** (Sin revisión requerida, Pendiente, Confirmado, Corregido, Revisar de nuevo) no existían en el PoC. Se rigen solo por el PRD.

**Confianza** (PRD §6). Regla aceptada por el autor el 8 de diciembre:

1. El modelo declara la confianza, de 0 a 1, en el JSON estricto de cada valoración. Las reglas deterministas no llevan confianza: muestran la operación.
2. S7-04 calibra esa confianza con los procesos de la partición de desarrollo y fija las tres bandas (alta, media, baja) y el umbral de abstención. Por debajo del umbral, el estado es «Incierto».
3. Si el error de calibración no baja de **0,10**, la valoración se repite solo en la banda media y se combinan las dos respuestas. La forma de combinarlas se decide en S7-04.
4. Las bandas y el umbral se verifican con la partición de prueba, sin volver a ajustarlos.

**Valores de referencia.** La repetibilidad medida en este PoC (consistencia entre repeticiones de **0,889 a 0,941**) y el resto de sus cifras son **referencias**, no metas. La meta de repetibilidad es la del PRD §7.2: **≥ 0,95** de coincidencia entre dos ejecuciones idénticas. Se mide durante la implementación y se revisa al final de cada sprint.

## 3. Alternativa de base de datos local: LanceDB embebido (variante S7)

### 3.1 Qué es y qué cambia

S7 es **la misma arquitectura S5 con un único cambio**: Qdrant server se reemplaza por LanceDB 0.41 embebido. LanceDB es una biblioteca dentro del proceso Python de la aplicación que guarda el índice en archivos Lance en el disco local. No hay servicio de red.

Todo lo demás es idéntico:
- fragmentos;
- bge-m3;
- peso denso 0,2;
- reranker;
- expansión a padre;
- MariaDB;
- prompt;
- política;
- Claude Haiku 5.5.

```mermaid
flowchart TD
    subgraph APP["Proceso de la aplicación (Python, un solo equipo)"]
        direction TB
        CH["Fragmentación parent-child"] --> EMB["bge-m3 local en MPS"]
        EMB -- "add: vector + texto + owner_id" --> LDB
        LDB[("BASE DE DATOS VECTORIAL LOCAL<br/>LanceDB 0.41 embebido<br/>archivos Lance en disco local<br/>· vector denso<br/>· índice FTS, español con stemming<br/>· filtro owner_id")]
        Q["Requisito + empresa + proceso"] --> EMBQ["bge-m3: vector de la consulta"]
        EMBQ -- "búsqueda densa" --> LDB
        Q -- "búsqueda FTS" --> LDB
        LDB --> FU["Fusión convexa 0,2 / 0,8"]
        FU --> RR["Reranker bge-reranker-v2-m3"]
        RR --> PX["Expansión a sección padre"]
    end
    DB[("MariaDB 12.3<br/>hechos tabulados")] --> DET["Comprobaciones deterministas"]
    PX --> LLM["Claude Haiku 5.5 por API"]
    DET --> LLM
    LLM --> VER["Verificación de citas + política"]
    VER --> OUT["Fila de la matriz"]
    QDX[("Qdrant server<br/>no se despliega")]

    classDef vdb fill:#E1F5EE,stroke:#0F6E56,stroke-width:3px,color:#085041
    classDef sdb fill:#E6F1FB,stroke:#185FA5,color:#0C447C
    classDef api fill:#FAEEDA,stroke:#854F0B,color:#633806
    classDef off fill:#F1EFE8,stroke:#888780,color:#444441,stroke-dasharray: 4 3
    class LDB vdb
    class DB sdb
    class LLM api
    class QDX off
```

### 3.2 Cuándo usar la alternativa local

Se usa LanceDB **solo si se cumplen las cuatro condiciones**. Si falla una, se usa Qdrant.

```mermaid
flowchart TD
    A{"¿Una sola instancia de la aplicación<br/>lee y escribe el índice?"} -- No --> QD["Qdrant server"]
    A -- Sí --> B{"¿Un solo usuario a la vez<br/>(sin acceso concurrente)?"}
    B -- No --> QD
    B -- Sí --> C{"¿Volumen ≤ 2.142 fragmentos medidos,<br/>o se re-midió recuperación y latencia<br/>con el volumen real?"}
    C -- No --> QD
    C -- Sí --> D{"¿Se acepta operar sin<br/>soporte del proveedor del almacén?"}
    D -- No --> QD
    D -- Sí --> L["LanceDB embebido (S7)"]

    classDef q fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef l fill:#E6F1FB,stroke:#185FA5,color:#0C447C
    class QD q
    class L l
```

Casos típicos que cumplen las cuatro condiciones:
- un analista que trabaja en su portátil;
- una demostración sin conexión a servicios internos;
- un entorno sin Docker.

### 3.3 Qué se gana y qué se pierde

| | Qdrant server (decidido) | LanceDB embebido (alternativa) |
|---|---|---|
| Calidad de recuperación medida | Igual | Igual |
| Servicios a operar | +1 (contenedor Qdrant) | 0 adicionales |
| Varios usuarios o procesos sobre el mismo índice | Sí, por API de red | No previsto en el modo embebido; exige almacenamiento compartido y coordinar escrituras (no probado) |
| Escalado horizontal | Modo distribuido documentado (no probado) | No aplica al modo embebido |
| Aislamiento por empresa | Filtro `owner_id` en el servidor (probado); índice tenant documentado | Filtro `owner_id` en la consulta (probado) |
| BM25 en español | Nativo, Snowball español (probado) | FTS en español con stemming (probado) |
| Soporte | Comercial disponible | OSS medido; oferta comercial no evaluada |

### 3.4 Costo de cambiar entre ambas

- El código ya tiene los dos almacenes detrás de la misma interfaz: búsqueda densa, búsqueda léxica y filtro por propietario.
- Elegir uno u otro es un parámetro de configuración (`store_kind = qdrant | lance`).
- Cambiar de almacén exige **reindexar**: 117–134 s para 2.142 fragmentos en el equipo medido.
- No hay migración de datos entre formatos, porque el índice se reconstruye desde los documentos.

## 4. Alternativas evaluadas y por qué no se eligen

### 4.1 Setups comparados

Todos los setups comparten:
- el contrato de salida;
- la capa determinista (SQL parametrizado; comparación de números, fechas y vigencias en código; detección de conflictos);
- la verificación de citas por subcadena.

S1, S2, S5 y S7 se midieron con `judgement-v1.1` y `policy-v1.1`.

| | S5 (decidido) | S7 (alternativa local de BD) | S1 | S2 | S8 / S8F |
|---|---|---|---|---|---|
| Base de datos vectorial | Qdrant server | LanceDB embebido | Qdrant server | LanceDB embebido | LanceDB embebido |
| Fragmentación | parent-child | = S5 | = S5 | numeral con ruta de títulos, sin padre | = S5 |
| Embedding | bge-m3 | bge-m3 | bge-m3 | EmbeddingGemma 2 270M | bge-m3 |
| Léxico | BM25 Qdrant, español | FTS LanceDB, español | = S5 | FTS LanceDB, español | = S7 |
| Fusión | convexa 0,2 | convexa 0,2 | RRF k=60 | RRF por defecto de LanceDB | convexa 0,2 |
| Reranker | bge-reranker-v2-m3 | = S5 | = S5 | ninguno | = S5 |
| LLM | Claude Haiku 5.5 API | = S5 | Gemma 4 12B QAT local | Qwen3.5-9B MLX local | qwen3.8 27B MLX local (S8 con razonamiento; S8F sin él) |
| Citas | por texto | por texto | por texto | por texto | por referencia: el LLM da fragmento y número de frase, y el código copia el texto |

### 4.2 Evidencia principal (test v1: 17 casos × 3 repeticiones)

| Dimensión | S5 | S7 | S1 | S2 |
|---|---|---|---|---|
| Recall@5 / MRR / nDCG@10 | 0,789 / 0,758 / 0,726 | 0,789 / 0,758 / 0,727 | 0,789 / 0,758 / 0,736 | 0,737 / 0,744 / 0,704 |
| **Precisión de citas** | **0,994** | **0,994** | 0,714 | 0,697 |
| Cobertura de spans esperados por citas verificadas | 0,573 | 0,552 | 0,479 | 0,469 |
| Exactitud de aplicabilidad (rep. 0) | 0,941 | 0,941 | 0,882 | 0,824 |
| **Exactitud de cumplimiento (rep. 0)** | **0,941** | **0,941** | 0,765 | 0,706 |
| Exactitud estricta (etiqueta exacta) | 0,588 | 0,588 | 0,647 | 0,529 |
| **"Cumple" falsos** | **0** | **0** | 1 (T07) | 1 (T14) |
| Abstención: precisión / recall | 0,70 / 0,875 | 0,70 / 0,875 | 0,83 / 0,625 | 0,80 / 0,50 |
| Consistencia entre repeticiones | 0,941 | 0,882 | 1,000 | 0,882 |
| Identificación de requisitos F1 | 0,95 | 0,89 | 0,94 | 0,75 |
| JSON válido al primer intento | 1,000 | 1,000 | 1,000 | 0,784 |
| Latencia e2e p50 / p95 | **14,1 s / 29,8 s** | **13,8 s / 24,1 s** | 44,8 s / 69,1 s | 30,8 s / 125,0 s |
| Tiempo por pliego de 600 requisitos en serie (extrapolación de p50) | ≈ 2,3 h | ≈ 2,3 h | ≈ 7,5 h | ≈ 5,1 h |
| Costo API por pliego de 600 requisitos | ≈ USD 1,5 | ≈ USD 1,5 | 0 | 0 |
| Memoria estimada | ≈ 2–2,5 GB | ≈ 2 GB | ≈ 10 GB | ≈ 10 GB |
| Juez (1–5): fidelidad / citas / cumplimiento / utilidad | 4,12 / 3,88 / 4,47 / 4,06 | 4,12 / 3,88 / 4,41 / 4,00 | 3,71 / 3,59 / 3,94 / 3,65 | 3,29 / 3,24 / 3,71 / 2,76 |

**Conclusión de la tabla.** S5, S7 y S1 tienen la misma recuperación, así que la diferencia de calidad la explica el generador. El LLM por API:
- cita bien 99,4 % de las veces, frente a ~70 % de los LLM locales;
- no dio ningún "cumple" falso;
- es ~3 veces más rápido.

### 4.3 Setup 100 % local (S8) y su validación S9

**Objetivo.** S8 buscaba una arquitectura sin API en el equipo de 48 GB, con un LLM de menos de 24 GB, que igualara a S5.

**Diseño**
- Recuperación de S7.
- Citas por referencia.
- `qwen3.8:27b-mlx`, que ocupa 22 GB según `ollama ps`.
- El modelo se eligió solo con dev, entre cuatro candidatos.

**Resultado en test v1**

| Medida | S8 | S8F | S5 |
|---|---|---|---|
| Exactitud de cumplimiento | 0,765 | 0,882 | 0,941 |
| Latencia p50 | 176 s | 66 s | 14 s |
| Precisión de citas | 1,000 | 1,000 | 0,994 |

- S8 no cumplió los criterios fijados antes de test.
- S8F cumplió los criterios bloqueantes, pero se eligió después de ver test.

**Cambios S9.** El diagnóstico fue que el LLM local trataba un dato desconocido como un dato negativo. Se probaron cuatro cambios, ajustados solo con dev:
1. **Conjunto de evaluación v2:** 25 casos de dev y 36 de test, con datos `SINT-*`.
2. **Guardas epistémicas (`policy-v1.2`):**
   - (a) un `no_aplica` exige una cita verificada de aplicabilidad y no puede apoyarse en un dato ausente, salvo que haya lenguaje explícito de exclusión;
   - (b) un `no_cumple` sin comprobación determinista fallida y sin cita de incumplimiento pasa a `evidencia_insuficiente`;
   - (c) una aplicabilidad dudosa lleva el cumplimiento a `requiere_revision_humana`.
3. **Nulos explícitos (`judgement-v1.2`):** el dato ausente se muestra como "NO CONSTA", con reglas de mundo abierto.
4. **Canal de exenciones:** una segunda búsqueda de lenguaje de exclusión.

Se adoptaron 2 y 3. Se rechazó 4, que dio +2 casos en S8 y −2 en S5 en dev.

**Resultado en test v2 (36 casos × 3 repeticiones, configuración congelada)**

| Medida | S8 + cambios | S5 + cambios | S5 sin cambios | Criterio para S8 |
|---|---|---|---|---|
| Exactitud conjunta aplicabilidad + cumplimiento (rep. 0) | 32/36 | 34/36 | 34/36 | ≥ 33/36 ❌ |
| Exactitud de cumplimiento, todas las repeticiones | 0,944 | 0,981 | 0,954 | — |
| "Cumple" falsos | 0 | 0 | 0 | 0 ✅ |
| Precisión de citas / cobertura de spans | 1,000 / 0,886 | 0,997 / 0,829 | 0,991 / 0,819 | ≥ 0,95 / ≥ S5 ✅ |
| Identificación de requisitos (recall)¹ | 0,858 | 0,95 | 0,908 | ≥ 0,95 ❌ |
| Consistencia entre repeticiones | 0,806 | 0,889 | 0,917 | ≥ 0,88 ❌ |
| Latencia e2e p50 / p95 | 121 s / 246 s | 11 s / 19 s | 10 s / 19 s | ≤ 40 s / ≤ 60 s ❌ |
| Memoria del LLM / memoria libre mínima | 21 GB / 7,7 GB | API / 9,7 GB² | API / 9,3 GB | < 24 GB ✅ / ≥ 10 GB ❌ |

¹ Se mide sobre las mismas 4 secciones de pliego que en v1.
² El modelo local de la fase dev seguía cargado durante esta corrida; S5 no lo usa.

**Conclusión.** S8 sigue sin cumplir tres criterios bloqueantes y tarda unas 11 veces más que S5 (≈ 20 h por pliego de 600 requisitos en serie). Deja menos de 8 GB libres en 48 GB, así que no cabe en el equipo de 32 GB del encargo.

S8 queda como **contingencia** únicamente si una restricción de confidencialidad prohíbe usar la API. Esa contingencia es independiente de la elección de base de datos: S8 funciona igual sobre Qdrant o sobre LanceDB.

### 4.4 Por qué no se eligen

- **S7 (LanceDB):** iguala a S5 en calidad. No es la opción principal por lo explicado en § 2.3. Es la alternativa local definida en § 3.
- **S1 (todo local con Gemma 4 12B):**
  - 29 % de citas alteradas o inventadas (el verificador las descartó todas);
  - un "cumple" falso (T07);
  - referencias a IDs de hechos inexistentes en 18 de 51 ejecuciones;
  - ~45 s por requisito.
- **S2 (embebido mínimo):**
  - peor calidad (citas 0,697, cumplimiento 0,706);
  - un "cumple" falso (T14);
  - 22 % de JSON inválido al primer intento;
  - colas de 125 s.
- **S8 / S8F (local con LLM de 27B):** ver § 4.3.

## 5. Condiciones que revocan esta decisión

| Si ocurre… | Entonces… |
|---|---|
| Una norma o un contrato prohíbe enviar documentos a una API externa | Cambiar el LLM a S8 o S8F, tras confirmarlo en un test nuevo (v3). La base de datos sigue siendo Qdrant. |
| El despliegue es de un solo usuario, una sola instancia y sin Docker | Usar LanceDB embebido (§ 3.2). |
| El volumen real degrada recall o latencia frente a lo medido | Re-medir con el volumen real antes de escalar. Ajustar el sharding o el índice tenant de Qdrant. |
| Anthropic retira o cambia de forma sustancial Claude Haiku 5.5 | Volver a medir con el modelo sucesor en dev y en test nuevo. |

## 6. Consecuencias

**Para el negocio**
- La matriz es auditable: el 99,4–99,7 % de las citas se verificaron literalmente contra el documento.
- No se observó ningún "cumple" falso en 159 ejecuciones de S5.
- El sistema prefiere escalar a un humano antes que afirmar sin evidencia. El costo de esa prudencia es la sobreabstención: en test v2, S5 se abstuvo 77 veces donde se esperaban 45 abstenciones, con precisión de abstención 0,58. Ese trabajo recae en el revisor.
- Costo variable ≈ USD 1,5 por pliego de 600 requisitos. Incluye unos 2.700 tokens de salida por requisito, contando el razonamiento de Haiku.
- Tiempo ≈ 2,3 h por pliego en serie. No se midió con llamadas concurrentes.

**Para la operación**
- Servicios a operar:
  - Qdrant (contenedor y volumen persistente);
  - MariaDB;
  - Phoenix;
  - la clave de API, que se guarda en un archivo `.env` no versionado y nunca en código ni en trazas.
- La calidad depende de la capa determinista (reglas, SQL y política), que es común a todos los setups y debe mantenerse con pruebas.

**Para datos personales.** Los documentos de las empresas incluyen cédulas y nombres de representantes, y salen del equipo hacia la API de Anthropic. Antes de producción hay que evaluar:
- la Ley 1581 de 2012;
- la política de retención;
- la disponibilidad de retención cero para el modelo.

**Ninguno de estos tres puntos se verificó en el PoC.**

## 7. Riesgos y limitaciones observadas

1. **Muestra pequeña:** 17 casos en v1 y 36 en v2, sin significancia estadística. Además, test v1 y test v2 ya se usaron: cualquier cambio nuevo exige un test v3.
2. **Capacidades de escala de Qdrant no probadas.** El modo distribuido, el índice tenant y la concurrencia multiusuario vienen de la documentación del producto. El PoC usó un solo nodo, con un solo proceso cliente y 2.142 fragmentos.
3. **Detección de conflictos no acotada al requisito** (caso T12):
   - un conflicto de liquidez se aplicó a un requisito de endeudamiento;
   - eso convirtió un `no_cumple` correcto en revisión humana, en todos los setups.
4. **Sobreabstención de S5**: exactitud estricta 0,556–0,588. Es seguro, pero es trabajo para el revisor.
5. **Inferencias rotuladas como hechos**: el juez marcó 8 filas en S5. La política valida la base por fila, no por afirmación.
6. **Truncamiento de padres a 2.500 caracteres**: el recall de spans en el contexto fue 0,667 en S5, frente a 0,760 en S2, que no trunca.
7. **Tablas-imagen y PDF escaneados fuera de alcance:**
   - los umbrales financieros del pliego ONBASE están en una imagen y el sistema solo pudo escalar (T17);
   - 6 PDF escaneados no se indexaron.
8. **Hardware:** todo se midió en un equipo de 48 GB, no en el de 32 GB.
9. **Juez de la misma familia que el generador (Claude):** posible sesgo. Se mitiga porque las métricas principales son deterministas y la concordancia entre juez y métrica fue de 0,88 a 0,94.
10. **Dependencia de proveedor del LLM:** disponibilidad, cambios de modelo y precio.
11. **Guarda (b) dependiente de etiquetas del LLM** (caso NT32): si el LLM etiqueta sus citas como `contexto`, un `no_cumple` correcto pasa a `evidencia_insuficiente`. Lo que se verifica es el texto de la cita, no su etiqueta.
    - Ejemplo: el certificado de la empresa se expidió 50 días antes del cierre y el pliego exige 30 días o menos.

## 8. Incidencias metodológicas (transparencia)

- **Primera corrida de test abortada.**
  - Se detuvo al tercer caso por un bug de política.
  - Se archivó sin usar, se corrigió con TDD y la depuración continuó solo en dev.
  - Test se ejecutó una sola vez con la configuración congelada.
- **Correcciones en dev, todas con TDD:**
  - consultas SQL guiadas por umbrales;
  - comprobación de vigencia documental;
  - tope de generación de Ollama tras una generación sin fin de 10 minutos;
  - reglas 8–10 del prompt v1.1.
- **Juez de S8 sobrescrito.**
  - El juez se sobrescribió al juzgar solo S8 y S8F.
  - Se corrigió el script y se re-juzgaron los seis setups juntos.
  - Las notas variaron ≤ 0,12 y el orden no cambió.
- **Ajustes de S9 solo en dev.**
  - Se corrigieron con TDD dos errores del canal de exenciones.
  - Se ajustó la guarda (a) para aceptar lenguaje explícito de exclusión.
- **Pruebas al cierre de S9:**
  - 99 pruebas unitarias;
  - las de integración de S5 y S8 sobre v2;
  - ninguna prueba omitida.
- **Costo total de API del PoC:** ≈ USD 4,5. La generación costó 0,32; el resto fue el juez.

## 9. Próximos pasos con criterio de aceptación

| # | Paso | Criterio de aceptación |
|---|---|---|
| 1 | Desplegar Qdrant con volumen persistente, snapshots programados y el índice `owner_id` configurado como índice tenant | Restaurar un snapshot reproduce recall@5 = 0,789 en test v1 |
| 2 | Prueba de carga de Qdrant con el volumen objetivo (número de empresas y de pliegos a definir por negocio) y con usuarios concurrentes | Recall@5 sin caída mayor de 0,02 y recuperación p95 ≤ 100 ms |
| 3 | Adoptar en S5 las citas por referencia de S8 | En test v3: cobertura de spans ≥ 0,886 y precisión de citas ≥ 0,997 |
| 4 | Acotar la detección de conflictos al requisito (T12) y que la guarda (b) no dependa de las etiquetas del LLM (NT32) | Ambos casos correctos en test v3, sin nuevos "cumple" falsos |
| 5 | Medir un pliego completo con llamadas concurrentes a la API | Tiempo por pliego de 600 requisitos medido, no extrapolado |
| 6 | Ampliar la evaluación a ≥ 100 casos anotados por expertos del dominio, con evaluación humana ciega | Intervalos de confianza para exactitud de cumplimiento y para "cumple" falsos |
| 7 | Revisión jurídica de datos personales (Ley 1581 de 2012) y de la retención en la API | Dictamen escrito antes de usar datos reales en producción |
| 8 | Repetir la medición con el stack completo en la máquina de referencia (Mac M5 Pro de 48 GB desde el 12 de diciembre; hecho en S0-04, `docs/spikes/memoria-32gb.md`) | Memoria libre mínima ≥ 10 GB con S5 |

## Anexo A. Glosario de métricas

- **Recall@5 / MRR / nDCG@10:** calidad de la recuperación, medida contra fragmentos anotados como relevantes.
- **Precisión de citas:** citas cuyo texto aparece literalmente en el fragmento citado, dividido por las citas emitidas.
- **Cobertura de spans:** proporción de los pasajes de evidencia esperados que quedaron cubiertos por citas verificadas.
- **Exactitud de cumplimiento:** estado correcto. Acepta `requiere_revision_humana` cuando el caso lo admite como alternativa.
- **Exactitud estricta:** coincidencia exacta con la etiqueta esperada.
- **"Cumple" falso:** `cumple` emitido cuando lo esperado es otro estado.
- **Consistencia:** casos con la misma etiqueta en las 3 repeticiones.
- **Abstención: precisión y recall.**
  - Precisión: de las veces que el sistema escaló, cuántas debían escalarse.
  - Recall: de los casos que debían escalarse, cuántos escaló.
- **Juez:** Claude puntúa de 1 a 5 contra una rúbrica fija. Es un apoyo, no la métrica principal.
- **Rep. 0:** primera de las tres repeticiones de cada caso.

## Anexo B. Índice de evidencia (rutas en el repositorio del PoC)

| Tema | Ruta |
|---|---|
| Matriz comparativa test v1 | `results/comparison.md`, `results/comparison.json` |
| Test v2 (S9) | `results/comparison_test_v2.md`, `results/comparison_test_v2base.md`, `results/tuning/s9_changes.json` |
| Fusión e indexación | `results/tuning/s5_alpha.json`, `results/tuning/s5_fusion_test_comparison.json`, `results/indexing.json` |
| Memoria | `results/memory_probe.txt` |
| Ejecuciones, trazas y matrices | `results/runs/*`, `results/traces/*`, `results/matrices*/*`, `.data/phoenix/phoenix.db` |
| Pruebas (TDD) | `results/tdd/*` |
| Implementación de los almacenes | `src/secop_poc/stores/qdrant_store.py`, `src/secop_poc/stores/lance_store.py`, `docker-compose.yml` |
