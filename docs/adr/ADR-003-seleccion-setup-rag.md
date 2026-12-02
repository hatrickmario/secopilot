# ADR-003 — Setup RAG que avanza a la siguiente fase (S5, S2, S1, S7 y propuesta local S8/S9)

- **Estado:** Propuesto (para decisión del equipo)
- **Fecha:** 2026-11-30 (actualizado 2026-12-01 con la validación S9 de S8)
- **Naturaleza:** PoC **exploratorio y trazable**. No determina elegibilidad legal real ni está listo para producción.
- **Evidencia:** `results/comparison.md` / `.json` (matriz generada por código), `results/matrices/*.md`,
  `results/runs/*`, `results/traces/*`, Phoenix (`.data/phoenix/phoenix.db`), `results/tdd/*`.
  S9 (test v2): `results/comparison_test_v2.md`, `results/comparison_test_v2base.md`, `results/tuning/s9_changes.json`.

## 1. Contexto
Empresas colombianas necesitan saber si los requisitos de un pliego de SECOP II **les aplican** y si tienen
**evidencia** para acreditarlos. La salida es una matriz requisito–evidencia–cumplimiento con citas
verificables, separando hechos de inferencias y escalando a revisión humana cuando corresponde.
La investigación previa (`../reports/RAG documental SECOP II brechas.md`) recomendó probar S5, S2 y S1, y un
ADR anterior fijó MariaDB como base estructurada.

**Muestra:** 3 procesos reales (licitación ONBASE de la CNSC; dos de mínima cuantía, ARC e ISER), 3 empresas
reales (documentos aportados en otras convocatorias) y entidades sintéticas `SINT-*` rotuladas. 89 documentos,
83 con capa de texto; 6 PDF escaneados excluidos (OCR fuera de alcance). 2.102 chunks indexados (parent-child)
o 1.963 (flat). Para S9 se añadieron 2 procesos y 3 empresas sintéticos; el índice pasó a 105 documentos y 2.142
chunks (`results/indexing.json`; el anterior está en `results/s9_dev/indexing_v1_before_s9.json`).

**Prioridad de decisión del encargo:** 1) calidad de evidencia y citas, 2) latencia; luego costo y operación.

## 2. Alternativas comparadas
Todas comparten contrato, prompt `judgement-v1.1`, política `policy-v1.1`, capa determinista (SQL parametrizado
por categoría y por umbrales, comparaciones de números/fechas/vigencias en código, detección de conflictos) y
verificación de citas por subcadena. Diagramas en `docs/DIAGRAMAS.md`.

| | S5 | S2 | S1 | S7 (4.º, añadido) |
|---|---|---|---|---|
| Chunking | numeral hijo + sección padre + filas de tabla | numeral con breadcrumb, sin padre | = S5 | = S5 |
| Denso | bge-m3 local (MPS) | EmbeddingGemma 2 270M (Ollama) | bge-m3 | bge-m3 |
| Sparse | BM25 nativo Qdrant, Snowball español | FTS LanceDB español | = S5 | FTS LanceDB español |
| Fusión | convexa, alpha=0,2 (dev); RRF k=60 línea base | RRF por defecto LanceDB | RRF k=60 explícito | convexa alpha=0,2 |
| Almacén | Qdrant server 1.20.2 | LanceDB 0.41 en proceso | Qdrant server | LanceDB 0.41 en proceso |
| Reranker | bge-reranker-v2-m3 | ninguno | bge-reranker-v2-m3 | bge-reranker-v2-m3 |
| LLM | Claude Haiku 5.5 (API) | Qwen3.5-9B MLX, sin razonamiento | Gemma 4 12B QAT | Claude Haiku 5.5 (API) |
| Tracing | OTel+OpenInference → Phoenix/SQLite + JSONL | OTel → JSONL | OTel+OpenInference → Phoenix + JSONL | = S5 |

**Por qué se añadió S7.** Dos hallazgos lo justificaron: (a) S5 lideró en calidad de citas y su principal
carga operativa es el servidor Qdrant; (b) en test, con reranker, la fusión convexa y RRF dieron recuperación
idéntica (recall@5 0,789; MRR 0,758 — `results/tuning/s5_fusion_test_comparison.json`), así que la ventaja del
híbrido nativo del servidor pesa poco. S7 aísla el efecto del almacén cambiando solo Qdrant por LanceDB embebido.

## 3. Evidencia (17 casos de test × 3 repeticiones; exploratoria, sin significancia estadística)

| Dimensión | S5 | S7 | S1 | S2 |
|---|---|---|---|---|
| Recall@5 / MRR / nDCG@10 (por spans) | 0,789 / 0,758 / 0,726 | 0,789 / 0,758 / 0,727 | 0,789 / 0,758 / 0,736 | 0,737 / 0,744 / 0,704 |
| Recall de spans en el contexto del LLM | 0,667 | 0,698 | 0,667 | 0,760 |
| **Precisión de citas (verificadas/total)** | **0,994** | **0,994** | 0,714 | 0,697 |
| Cobertura de spans esperados por citas verificadas | 0,573 | 0,552 | 0,479 | 0,469 |
| Afirmaciones sin respaldo que llegaron a la matriz | 0 | 0 | 0 | 0 |
| Exactitud aplicabilidad (rep 0) | 0,941 | 0,941 | 0,882 | 0,824 |
| **Exactitud cumplimiento (acepta alternativas)** | **0,941** | **0,941** | 0,765 | 0,706 |
| Exactitud estricta (etiqueta exacta) | 0,588 | 0,588 | 0,647 | 0,529 |
| **"Cumple" falsos** | **0** | **0** | 1 (T07) | 1 (T14) |
| Abstención: acuerdo / precisión / recall | 0,765 / 0,70 / 0,875 | 0,765 / 0,70 / 0,875 | 0,765 / 0,83 / 0,625 | 0,706 / 0,80 / 0,50 |
| Consistencia de etiquetas entre repeticiones | 0,941 | 0,882 | 1,000 | 0,882 |
| Identificación de requisitos P / R / F1 (4 secciones) | 0,91 / 1,00 / 0,95 | 0,83 / 1,00 / 0,89 | 0,94 / 0,95 / 0,94 | 0,98 / 0,66 / 0,75 |
| JSON válido al primer intento | 1,000 | 1,000 | 1,000 | 0,784 |
| Latencia extremo a extremo p50 / p95 | **14,1 s / 29,8 s** | **13,8 s / 24,1 s** | 44,8 s / 69,1 s | 30,8 s / 125,0 s |
| — generación p50 / reranking p50 / recuperación p50 | 11,4 s / 2,4 s / 16 ms | 11,3 s / 2,4 s / 15 ms | 41,3 s / 3,3 s / 16 ms | 30,7 s / — / 15 ms |
| Arranque en frío (1.ª llamada) | 9,4 s | 16,3 s | 58,3 s | 34,0 s |
| Memoria (estimada por suma de componentes medidos) | ≈ 2–2,5 GB | ≈ 2 GB | ≈ 10 GB | ≈ 10 GB |
| Costo API por requisito / extrapolado a 600 requisitos | USD 0,0025 / 1,49 | USD 0,0025 / 1,50 | 0 (local) | 0 (local) |
| Cómputo local por requisito (e2e) | 14,7 s | 13,9 s | 44,0 s | 49,4 s |
| Juez (1-5): fidelidad / citas / cumplimiento / abstención / utilidad | 4,12 / 3,88 / 4,47 / 4,24 / 4,06 | 4,12 / 3,88 / 4,41 / 4,18 / 4,00 | 3,71 / 3,59 / 3,94 / 3,94 / 3,65 | 3,29 / 3,24 / 3,71 / 3,47 / 2,76 |
| Juez: "inferencia presentada como hecho" (filas) | 8 | 8 | 6 | 11 |
| Servicios a operar | Qdrant, MariaDB, Phoenix, API | MariaDB, Phoenix, API | Qdrant, MariaDB, Phoenix, Ollama | MariaDB, Ollama |

Notas de lectura: la memoria proviene de `results/memory_probe.txt` (el muestreo por RSS no captura la memoria
Metal/MLX). S7 produjo **las mismas etiquetas que S5 en los 17 casos**. La concordancia del juez con la métrica
determinista de cumplimiento fue 0,94 (S5, S2) y 0,88 (S7, S1). Las notas del juez son de la re-ejecución
conjunta de los seis setups (ver § 8); difieren de la primera en ≤ 0,12 y el orden no cambió. Costo total de API
del PoC: ≈ USD 4,5 (generación 0,32 + juez 1,62 en la primera corrida + 2,59 en la re-ejecución + un juicio
parcial interrumpido).

## 3 bis. 5.º setup: S8, 100 % local (añadido; detalle en `docs/PROPUESTA-S8.md`)
Objetivo del encargo: una arquitectura **solo local** en el M5 Pro de 48 GB, con el LLM usando < 50 % de la
memoria (< 24 GB), que iguale o supere a S5. Diseño: recuperación de S7 sin cambios + **citas por referencia**
(el LLM devuelve alias de fragmento y números de frase; el código copia el texto exacto) + LLM MLX más capaz
elegido **solo con dev** entre cuatro candidatos: `qwen3.8:27b-mlx` (NVFP4, 22 GB en `ollama ps`) con
razonamiento (`think=true`). Criterios de éxito fijados antes de test; ablación S8F (`think=false`) declarada
antes de test.

| Test (17 × 3) | S8 (congelado) | S8F (ablación) | S5 |
|---|---|---|---|
| Exactitud cumplimiento rep 0 (umbral ≥ 0,88) | **0,765** | 0,882 | 0,941 |
| "Cumple" falsos | 0 | 0 | 0 |
| Precisión de citas / citas alteradas | 1,000 / 0 % | 1,000 / 0 % | 0,994 / 0,6 % |
| Cobertura de spans por citas verificadas | **0,677** | 0,656 | 0,573 |
| Juez: cumplimiento / calidad de citas / utilidad | 4,12 / 3,65 / 3,47 | 4,35 / 4,00 / 3,47 | 4,47 / 3,88 / 4,06 |
| Consistencia entre repeticiones | 0,765 | 0,882 | 0,941 |
| Identificación de requisitos F1 | 0,85 | 0,75 | 0,95 |
| Latencia e2e p50 / p95 | 176 s / 410 s | 66 s / 93 s | 14 s / 30 s |
| Memoria LLM / memoria libre mínima del sistema | 22 GB / 4,2 GB | 22 GB / 4,7 GB | API / 19,9 GB |

**Resultado:** S8 congelado **no cumple** los criterios (exactitud y juez de cumplimiento bajo umbral; el
razonamiento que ganó en 6 casos dev no generalizó). S8F cumple todos los criterios bloqueantes, pero no puede
elegirse con este mismo test y sigue por debajo de S5 en exactitud, utilidad, abstención, identificación de
requisitos y latencia (~4,7×). Hallazgo transferible: **las citas por referencia eliminaron las citas alteradas
y dieron la mayor cobertura de spans del PoC**, sin depender del LLM.

**Validación S9 (`docs/PROPUESTA-S9.md`).** Sobre el diagnóstico de S8 (el LLM local trataba lo desconocido como
negativo) se implementaron: un conjunto de evaluación nuevo (v2: 25 dev, 36 test), guardas epistémicas en la
política (`policy-v1.2`), nulos explícitos y reglas de mundo abierto en el prompt (`judgement-v1.2`) y un canal de
recuperación de exenciones. En dev (regla fijada antes de medir) se adoptaron las guardas y los nulos y se
rechazó el canal de exenciones (+2 casos en S8, −2 en S5). Test v2 con la configuración congelada (36 × 3):

| Test v2 (36 × 3) | S8 + cambios | S5 + cambios | S5 sin cambios | Umbral S9 para S8 |
|---|---|---|---|---|
| Exactitud conjunta aplicabilidad + cumplimiento (rep 0) | 32/36 | 34/36 | 34/36 | ≥ 33/36 ❌ |
| Exactitud cumplimiento, todas las repeticiones | 0,944 | 0,981 | 0,954 | — |
| Exactitud estricta (rep 0) | **0,667** | 0,556 | 0,556 | ≥ S5 ✅ |
| "Cumple" falsos | 0 | 0 | 0 | 0 ✅ |
| Abstención recall / precisión | 0,933 / **0,667** | 1,0 / 0,577 | 1,0 / 0,577 | ≥ 0,80 / ≥ 0,65 ✅ |
| Precisión de citas / cobertura de spans | **1,000 / 0,886** | 0,997 / 0,829 | 0,991 / 0,819 | ≥ 0,95 / ≥ S5 ✅ |
| Juez: fidelidad / cumplimiento / calidad de citas | 4,08 / 4,50 / 4,44 | 4,28 / 4,44 / 4,53 | 4,25 / 4,42 / 4,53 | ≥ S5 − 0,2 ✅ (fidelidad por 0,006) |
| Identificación de requisitos (recall)* | 0,858 | 0,95 | 0,908 | ≥ 0,95 ❌ |
| Consistencia entre repeticiones | 0,806 | 0,889 | 0,917 | ≥ 0,88 ❌ |
| Latencia e2e p50 / p95 | 121 s / 246 s | 11 s / 19 s | 10 s / 19 s | ≤ 40 s / ≤ 60 s ❌ (no bloqueante) |
| Memoria LLM / memoria libre mínima | 21 GB / 7,7 GB | API / 9,7 GB** | API / 9,3 GB | < 24 GB ✅ / ≥ 10 GB ❌ (no bloqueante) |

\* Se mide sobre las mismas 4 secciones de pliego que en v1, no sobre los casos nuevos.
\*\* El modelo local de la fase dev seguía cargado en memoria durante esta corrida (S5 no lo usa).

**Resultado S9:** S8 **sigue sin cumplir** (3 criterios bloqueantes). Supera a S5 en exactitud estricta,
precisión de abstención y citas, y la brecha de cumplimiento baja de 0,18 (v1) a 0,056 (v2; tests distintos, no
directamente comparables). Los cambios no perjudican a S5 (diferencias de 1–3 filas de 108, dentro del ruido).
Un error de S8 (NT32) lo causó la guarda (b) al depender de las etiquetas `supports` del LLM (ver § 7).
S8F (`think=false`) no se volvió a medir en v2.

## 4. Decisión propuesta
**Avanza la arquitectura S5**: recuperación local (bge-m3 + BM25 en español + reranker bge-reranker-v2-m3),
capa determinista sobre MariaDB y Claude Haiku 5.5 por API con salida estructurada estricta y verificación de
citas. **Para la siguiente fase se recomienda desplegarla en su variante S7 (LanceDB embebido en lugar de Qdrant
server)**, porque en esta muestra iguala a S5 en todas las métricas de decisión y elimina un servicio.
El 5.º setup, S8 (100 % local), **no cambia esta decisión**: queda como respaldo local si la API no pudiera
usarse (§ 3 bis). Qué variante (S8 con razonamiento o S8F sin él) debe confirmarse en un test nuevo: S8F cumplió
en v1 pero no se midió en v2, y S8 con los cambios S9 no cumple en v2.
La validación S9 (guardas epistémicas y nulos explícitos, test v2 de 36 casos) acercó S8 a S5 (cumplimiento
0,889 frente a 0,944; sin "cumple" falsos; mejor exactitud estricta, abstención y citas), pero **S8 sigue sin
cumplir**: falla exactitud conjunta (−2 casos frente a −1 permitido), recall de identificación de requisitos
(0,858) y consistencia (0,806); latencia p50 121 s. Detalle: § 3 bis y `docs/PROPUESTA-S9.md` § 8.

### 4.1 Arquitectura medida: S5 (igual al diagrama de `docs/DIAGRAMAS.md`)

```mermaid
flowchart TD
    Q["Requisito del pliego + empresa + proceso"] --> R["Ruteo por categoría: reglas"]
    R --> DB[("MariaDB 12.3: SQL parametrizado, usuario solo lectura")]
    R --> E["bge-m3 local: embedding de la consulta"]
    E --> D["Qdrant 1.20: rama densa, filtro owner_id"]
    R --> S["Qdrant 1.20: BM25 nativo Snowball español, filtro owner_id"]
    D --> F["Fusión convexa alpha ajustado en dev; RRF k60 como línea base"]
    S --> F
    F --> RR["bge-reranker-v2-m3 local en MPS"]
    RR --> P["Expansión a sección padre en ámbito del proceso"]
    DB --> C["Comprobaciones deterministas y detección de conflictos"]
    P --> L["Claude Haiku 5.5 por API: JSON Schema estricto"]
    C --> L
    L --> V["Verificación de citas por subcadena"]
    V --> PO["Política de abstención y control de afirmaciones sin respaldo"]
    PO --> M["Fila de la matriz con evidencia tipada"]
    M --> T["OTel + OpenInference: Phoenix SQLite y JSONL; juez y métricas"]
```

### 4.2 Arquitectura recomendada para la siguiente fase: S5 desplegado con LanceDB (variante S7)

Se mantiene todo el flujo de S5; solo el índice vectorial cambia de Qdrant server a LanceDB embebido en el
proceso. En esta muestra S7 dio las mismas etiquetas que S5 en los 17 casos de test v1 y opera un servicio menos.
S8 (100 % local) queda fuera del flujo principal, como respaldo si la API no pudiera usarse.

```mermaid
flowchart TD
    subgraph ARQ["Arquitectura S5 (recomendada)"]
        direction TB
        IDX_OLD[("Qdrant server<br/>medido en S5")] -. "se sustituye por" .-> IDX_NEW[("LanceDB embebido<br/>despliegue S7")]
        IDX_NEW --> RET["Recuperación híbrida local<br/>bge-m3 + BM25 español, fusión convexa alpha 0,2"]
        RET --> RR["Reranker local<br/>bge-reranker-v2-m3"]
        RR --> LLM["Claude Haiku 5.5 por API<br/>JSON Schema estricto"]
        DB[("MariaDB<br/>hechos deterministas")] --> LLM
        LLM --> VER["Verificación de citas<br/>+ política de abstención"]
        DB --> VER
        VER --> OUT["Matriz requisito–evidencia–cumplimiento<br/>con citas verificadas"]
    end
    S8["Respaldo: S8 / S8F 100 % local<br/>qwen3.8 27B MLX, sin API<br/>solo si la API no puede usarse"] -. "sustituye al LLM" .-> LLM

    classDef rec fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef old fill:#F1EFE8,stroke:#888780,color:#444441,stroke-dasharray: 4 3
    classDef alt fill:#FAECE7,stroke:#993C1D,color:#712B13,stroke-dasharray: 4 3
    class IDX_NEW rec
    class IDX_OLD old
    class S8 alt
```

| Componente | S5 (medido) | Despliegue recomendado (S7) |
|---|---|---|
| Índice vectorial y léxico | Qdrant server 1.20 (BM25 nativo, Snowball español) | LanceDB 0.41 embebido (FTS español con stemming) |
| Embeddings, fusión, reranker | bge-m3, convexa alpha 0,2, bge-reranker-v2-m3 | Iguales |
| LLM | Claude Haiku 5.5 por API | Igual |
| Verificación de citas, política, MariaDB | Iguales | Iguales |
| Servicios a operar | Qdrant, MariaDB, Phoenix, API | MariaDB, Phoenix, API |
| Cuándo volver a Qdrant | — | Concurrencia multiusuario, volúmenes muy superiores o filtrado multitenant en servidor (§ 5) |

Justificación según la prioridad pedida:
1. **Calidad de evidencia y citas.** S5/S7 tienen 0,994 de precisión de citas frente a ~0,70 de los setups
   locales; 0 "cumple" falsos; mayor exactitud de aplicabilidad (0,94) y cumplimiento (0,94); mejor puntuación
   del juez en fidelidad, citas, cumplimiento y utilidad. La recuperación es prácticamente igual entre S5, S7 y
   S1, de modo que la diferencia la explica el generador.
2. **Latencia.** S5/S7 son ~3 veces más rápidos que S1 en p50 (14 s vs 45 s) y tienen el p95 más bajo; S2 tiene
   colas de hasta 125 s por reintentos de esquema.

## 5. Por qué los otros no son la primera opción
- **S1 (local integral):** misma recuperación que S5, pero Gemma 4 12B alteró o inventó el 29 % de las citas
  (todas atrapadas por el verificador), dio un "cumple" falso (T07: requisito no aplicable en mínima cuantía),
  referenció IDs de hechos inexistentes (18 de 51 ejecuciones) y tarda ~45 s por requisito (≈ 7,5 h por pliego de 600 requisitos
  en serie; extrapolación). Su ventaja es la privacidad: nada sale del equipo, y fue el más consistente entre
  repeticiones. **Cambiaría la decisión:** una restricción de residencia o confidencialidad que prohíba enviar
  documentos a una API, o un generador local que alcance precisión de citas ≥ 0,95 con latencia aceptable
  (ambas vías se probaron en S8: las citas por frase resolvieron la precisión de citas, pero ningún LLM local
  ≤ 24 GB igualó todavía la exactitud y la latencia de S5).
- **S8 / S8F (local con LLM de 27B y citas por referencia):** mejor setup local medido y el de mejores citas,
  pero S8 congelado no alcanzó los criterios en v1, y S8F (que sí) es de 4 a 5 veces más lento que S5 y menos
  útil según el juez. Con los cambios S9, S8 se acercó a S5 en test v2 (cumplimiento 0,889 frente a 0,944; mejor
  exactitud estricta, abstención y citas), pero falla exactitud conjunta, identificación de requisitos y
  consistencia, y tarda ~11 veces más (121 s p50). Deja entre 4 y 8 GB libres en 48 GB, así que no cabe en el
  equipo de 32 GB del encargo.
  **Cambiaría la decisión:** una restricción de confidencialidad que prohíba la API; entonces S8/S8F con los
  cambios S9 es el respaldo, previa confirmación en un test nuevo.
- **S2 (embebido mínimo):** el más simple de operar, pero el de peor calidad (citas 0,697, exactitud 0,706,
  recall de abstención 0,50, un "cumple" falso en T14), 22 % de respuestas con JSON inválido al primer
  intento y colas de latencia de 125 s. Su almacén embebido sí resultó adecuado (confirmado por S7).
  **Cambiaría la decisión:** si el uso fuese solo de preclasificación sin citas, o con un generador local más
  capaz manteniendo LanceDB.
- **S5 con Qdrant server (frente a S7):** no es inferior; se prefiere S7 solo por tener un servicio menos.
  **Cambiaría la decisión:** concurrencia multiusuario o multiproceso, volúmenes muy superiores a la muestra,
  o necesidad de filtrado multitenant en servidor; entonces Qdrant vuelve a ser la opción.

## 6. Consecuencias
- Los documentos y el contexto recuperado salen del equipo hacia la API de Anthropic. Las empresas aportan
  datos personales (cédulas, nombres de representantes): antes de producción hay que evaluar Ley 1581 de 2012,
  la política de retención y la disponibilidad de retención cero para el modelo (**no verificada en este PoC**).
- Costo operativo bajo y lineal: ≈ USD 1,5 por pliego de 600 requisitos (extrapolación de 51 ejecuciones;
  incluye tokens de razonamiento de Haiku, ~2.700 de salida por requisito).
- La calidad depende de la capa determinista común (reglas, SQL y política), que es un activo independiente
  del setup y debe mantenerse con pruebas.

## 7. Riesgos y limitaciones observadas
1. **Muestra pequeña** (17 casos de test): sin significancia estadística; los empates S5/S7 pueden no
   mantenerse a escala.
2. **Detección de conflictos no acotada al requisito** (hallazgo en test, T12): marcó el conflicto de liquidez en
   un requisito de endeudamiento y convirtió un `no_cumple` correcto en revisión humana en todos los setups. No
   se corrigió en esta medición para no ajustar contra test.
3. **Sobreabstención de S5** (10 abstenciones vs 8 esperadas; exactitud estricta 0,588): seguro pero costoso
   para el revisor humano.
4. **Hechos frente a inferencias:** el juez marcó filas con inferencias rotuladas como hecho en todos los
   setups (S5: 8); la política actual valida la base solo por fila, no por afirmación.
5. **Truncamiento de secciones padre** a 2.500 caracteres: S5 deja fuera spans relevantes (recall de spans en
   contexto 0,667 vs 0,760 en S2).
6. **Tablas e imágenes:** los umbrales financieros del pliego ONBASE están en una tabla-imagen; el sistema solo
   pudo escalar (T17). Seis PDF escaneados quedaron fuera.
7. **Español:** el BM25 con Snowball español (Qdrant) y el FTS en español (LanceDB) funcionan (pruebas de
   stemming en verde); los modelos locales alteran tildes y mayúsculas al citar, lo que el verificador rechaza.
8. **Hardware:** se midió en un M5 Pro de 48 GB, no en el M5 de 32 GB del encargo; las huellas estimadas
   (≈ 10 GB local, ≈ 2 GB S5/S7) sugieren que caben en 32 GB, pero no se midió en ese equipo.
9. **Juez de la misma familia** que el generador de S5/S7 (Claude): posible sesgo; mitigado porque las
   métricas principales son deterministas y la concordancia juez–métrica fue alta en todos los setups.
10. **Dependencia de proveedor** para S5/S7 (disponibilidad, cambios de modelo y precio).
11. **Guarda (b) de `policy-v1.2` dependiente de etiquetas del LLM** (hallazgo S9, NT32): exige que alguna cita
    verificada esté etiquetada `incumplimiento` (o `cumplimiento` de la empresa); si el LLM etiqueta sus citas como
    `contexto`, un `no_cumple` correcto pasa a `evidencia_insuficiente`. El texto de la cita se verifica; la
    etiqueta no. No se corrigió para no ajustar contra test.
12. **Conjunto de test reutilizado:** test v1 y test v2 ya se han visto; cualquier cambio adicional (incluido S8F
    o el canal de exenciones solo para S8) necesita un test v3.

## 8. Incidencias metodológicas (transparencia)
- Una primera corrida de test se **abortó** al tercer caso por un bug de política (la regla de abstención
  anulaba la regla documentada de comprobaciones deterministas). Se archivó sin usar
  (`results/discarded/`), se corrigió con TDD (`results/tdd/04*`, `05*`) y la depuración continuó solo en dev.
- En dev se detectaron y corrigieron con TDD: consultas SQL guiadas por umbrales (`06*`, `07*`), comprobación de
  vigencia documental (`08*`, `09*`), tope `num_predict` de Ollama tras una generación sin fin de 10 minutos y
  el prompt v1.1 (reglas 8–10). Dev v1.0 y v1.1 quedan archivados en `results/runs/*_dev*`.
- Test se ejecutó una sola vez con la configuración congelada.
- **S8:** el juez se sobrescribió al juzgar solo S8/S8F (script en modo escritura). Se corrigió el script
  (archiva antes de escribir) y se re-juzgaron los seis setups juntos; evidencia en
  `results/discarded/judge_incidente_20261130/`. La selección del modelo de S8 usó solo dev
  (`results/tuning/s8_model.json`); S8 añadió 13 pruebas unitarias (76 en total) y 1 de integración.
- **S9:** los cambios se ajustaron solo en dev (replay de la política sin LLM, `results/s9_dev/`; selección con
  `scripts/select_s9.py`) y test v2 se ejecutó una sola vez. En dev se corrigieron con TDD dos errores del canal
  de exenciones (padre nulo y padre truncado, `results/tdd/22*`–`25*`) y la guarda (a) para aceptar lenguaje
  explícito de exclusión (`26*`, `27*`). El canal de exenciones quedó implementado pero desactivado.
- **Pruebas:** al cierre de S9 pasan 99 unitarias y las de integración de S5 y S8 sobre v2
  (`results/tdd/27_green_guard_a_exclusion_language.txt`, `28_integration_s5_s8_v2.txt`); al cierre de la fase
  S1/S2/S5/S7 pasaban 63 unitarias y 5 de integración (`results/tdd/10_final_unit.txt`,
  `11_final_integration.txt`); ninguna omitida. Las pruebas de búsqueda (LanceDB/Qdrant) se escribieron antes que
  los almacenes, en el mismo paso, y pasaron en su primera ejecución, así que no hay salida de fase roja propia
  para ellas.

## 9. Próximos pasos
0. Adoptar las **citas por referencia** de S8 (frases numeradas + alias de fragmento) en S5/S7 y medirlo, junto
   con S8F, en un test nuevo (v3). **Pendiente:** S9 no lo hizo (S5 sigue citando por texto). S9 sí implementó y
   midió los cambios 0–3 de `docs/PROPUESTA-S9.md` (§ 3 bis). Para S8, en orden: que la guarda (b) acepte citas
   verificadas de la empresa con fechas o cifras comparables sin depender de `supports`; el canal de exenciones
   solo en S8; S8F con los cambios S9; votación de 3 muestras si la consistencia sigue < 0,88.
1. Acotar la detección de conflictos a las métricas o documentos del requisito y medirlo en un nuevo conjunto
   de test.
2. Validar la base de cada riesgo y recomendación por afirmación (que cite un ID de evidencia) en lugar de
   por fila.
3. Medir latencia por pliego completo con concurrencia de API y esfuerzo `low` vs `medium`; reducir el costo del
   reranker (2,4 s/requisito) con menos candidatos.
4. Ampliar el conjunto de evaluación (≥ 100 casos, más procesos y empresas) con anotación por expertos del
   dominio y evaluación humana ciega.
5. Evaluar la extracción de requisitos a escala (500–700 por pliego) y el tratamiento de tablas-imagen.
6. Revisión jurídica de tratamiento de datos personales y de la retención en la API; repetir la medición en un
   equipo de 32 GB.
