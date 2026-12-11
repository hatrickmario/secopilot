# ADR-009: Observabilidad con OpenTelemetry — trazas, spans, ciclo de vida de los prompts y alertas locales

- **Estado:** Propuesto
- **Fecha:** 2026-12-11
- **Responsables de la decisión:** el equipo del proyecto, formado por dos ingenieros

> Leyenda: **[Hecho]** dato del producto o de su entorno · **[Doc]** documentación oficial consultada el 2026-12-11 (URL en §11) · **[Sup]** supuesto o valoración propia, sin medir. Ninguna herramienta de este ADR se ha instalado ni probado: es una decisión de escritorio.

## 1. Contexto

### 1.1 Qué hay que observar

SECOPilot procesa los documentos de un proceso de contratación pública colombiano y los documentos de una empresa. Extrae requisitos y busca evidencias. A cada requisito le asigna un estado explicado y citado, y de ahí deriva por reglas una recomendación **[Hecho]**. El trabajo largo no lo hace la API. Lo hace un worker que toma trabajos de una cola en una tabla de MariaDB, con un trabajo por etapa y unidad: `lectura` y `clasificacion` de cada documento, `extraccion` de cada documento del proceso, `valoracion` de cada requisito y `resumen` del análisis **[Hecho]**. Un proceso tiene de 36 a 680 páginas y de 80 a 350 requisitos. Una prueba de concepto midió unos 14 s por requisito con el modelo, en serie **[Hecho]**.

El backend está en Python 3.12, con una API FastAPI y un worker que ejecuta los trabajos en hilos. El modelo es Claude Haiku por API, con el SDK oficial `anthropic` y salida JSON Schema estricta. Toda llamada pasa por una única interfaz, `ClienteModelo` **[Hecho]**. Las pruebas no usan red ni clave de la API **[Hecho]**. Cada llamada al modelo ya guarda en la tabla `llamadas_modelo` sus tokens, coste, duración y reintentos, y se agregan por análisis **[Hecho]**.

Hasta ahora el stack preveía `opentelemetry-sdk` 1.45.3, la instrumentación `openinference-instrumentation-anthropic` 3.4.0 y Arize Phoenix como visor local. No consta una comparación con alternativas **[Hecho]**. Este ADR hace esa comparación y fija qué se observa, con qué herramientas y cómo. **Sustituye lo anterior:** sube OpenTelemetry a 1.46.1, quita OpenInference y cambia Phoenix por OpenObserve (§2).

### 1.2 Requisitos que la observabilidad debe cumplir

| Requisito | Origen |
|---|---|
| Medir por análisis la duración, los errores, los reintentos, los tokens y el coste | Requisito no funcional del producto **[Hecho]** |
| Registrar en cada análisis y en cada evaluación los modelos, los prompts, los parámetros y la versión del código | Requisito no funcional del producto **[Hecho]** |
| Prompts, umbrales y reglas versionados en git y separados del código de aplicación. **Git es la fuente de la verdad** de cada prompt | Requisito del producto y decisión del equipo **[Hecho]** |
| Los documentos reales del gold set tienen datos personales y solo se guardan en local: nunca en el repositorio, la integración continua ni servicios compartidos. Al repositorio solo llegan métricas agregadas y resultados con identificadores opacos, sin texto | Decisión del autor **[Hecho]** |
| Las trazas que puedan llevar texto de esos documentos no salen de la máquina. La telemetría de uso de cada herramienta se puede apagar | Consecuencia de la fila anterior **[Hecho]** |
| Alertas **solo locales**: visibles en la herramienta o en la máquina, sin canal externo | Decisión del equipo (2026-12-11) |
| Software **open source**, con licencia aprobada por la OSI, en Docker sobre el Mac Apple Silicon de 32 GB (M5 Pro) y junto al resto del stack | Decisión del equipo (2026-12-11) |
| **La observabilidad entera no supera 2 GB de memoria**. El stack de recuperación necesita dejar al menos 10 GB libres, y en la misma máquina corren MariaDB, Qdrant, el almacén S3, los embeddings, el reranker y el OCR | Límite: decisión del equipo (2026-12-11). Memoria libre: medición del stack de recuperación **[Hecho]** |

### 1.3 Qué significa «run» en este ADR

Una ejecución se describe con el modelo de datos de OpenTelemetry. Una **traza** es el árbol de una unidad de trabajo. Un **span** es cada operación de ese árbol, con su inicio, su fin y su estado. Los **atributos** son los pares clave-valor de un span o del recurso que lo emite. Los **eventos** son hechos con marca de tiempo dentro de un span. La §3 fija qué trazas, spans, atributos y eventos emite SECOPilot.

### 1.4 Criterios de decisión

En este orden:
- **(C1) Privacidad:** los datos quedan en local, la telemetría de la herramienta se puede apagar y el contenido no se registra por defecto.
- **(C2) Encaje:** caben en 2 GB y en Docker arm64. Ningún candidato publica su consumo de memoria, así que este criterio se comprueba midiendo (§9).
- **(C3) Licencia OSI.**
- **(C4) Cobertura:** trazas con vista de tokens, y alertas locales en la edición open source.
- **(C5) Superficie mínima:** pocos servicios y pocas dependencias que revisar.
- **(C6) Neutralidad:** convenciones estándar, para poder cambiar de backend sin tocar el código.

## 2. Decisión (resumen)

1. **Instrumentación con OpenTelemetry estándar y sin bibliotecas de terceros para el modelo.** El SDK `anthropic` emite sus propios spans OpenTelemetry desde la versión 1.14.0, con las convenciones semánticas GenAI (`gen_ai.*`). Por defecto **no** registran el contenido de los mensajes **[Doc]**. Se quita la instrumentación OpenInference. El resto lo emite el código de SECOPilot con `opentelemetry-sdk`: spans de API, trabajos y etapas, atributos propios y eventos.
2. **Backend: OpenObserve v1.2.0, edición open source (AGPL-3.0), en un solo contenedor** limitado a 2 GB. Recibe las trazas por OTLP y su documentación describe columnas de tokens desde atributos `gen_ai.*` y alertas sobre trazas con historial en su interfaz **[Doc]**. Falta confirmar en la §9 qué parte de eso funciona en la edición open source con los spans de SECOPilot; si no funciona, se aplica la §8.
3. **Git manda sobre los prompts.** Ninguna herramienta gestiona prompts. Cada span lleva el nombre y la versión del prompt y el hash del directorio de prompts, y la comparación formal entre versiones la sigue haciendo el harness con su manifiesto.
4. **Coste calculado por la aplicación.** No hay atributo estándar de coste **[Doc]**. SECOPilot lo calcula con una tabla de precios versionada en git, lo guarda en `llamadas_modelo` y lo pone como atributo del span.
5. **Contenido desactivado por defecto en todo entorno.** Activarlo es un acto local y explícito de una persona (§4.3).

```mermaid
flowchart LR
    API[API FastAPI] -- "OTLP/HTTP, solo 127.0.0.1" --> OO[(OpenObserve OSS<br/>1 contenedor, ≤ 2 GB)]
    W[Worker] -- OTLP/HTTP --> OO
    H[Harness] -- "HTTP con secopilot.corrida.id" --> API
    API -- "traceparent en la fila" --> Q[[tabla trabajos]]
    W -- "SKIP LOCKED + link al traceparent" --> Q
    W --> SDK["SDK anthropic<br/>span nativo gen_ai.*"]
    SDK -. "mismo TracerProvider" .-> W
    OO --> AL[Alertas locales<br/>historial en la interfaz]
    W --> DB[(MariaDB:<br/>llamadas_modelo)]
```

## 3. Modelo de trazas

### 3.1 Recurso: atributos de cada proceso

| Atributo | Valor |
|---|---|
| `service.name` | `secopilot-api`, `secopilot-worker` o `secopilot-harness` |
| `service.version` | commit corto del código |
| `deployment.environment.name` | `desarrollo`, `evaluacion` o `demo` |
| `secopilot.prompts.sha256` | hash del directorio de prompts versionado al arrancar el proceso |

### 3.2 Trazas

| Traza | Raíz | Cómo se enlaza |
|---|---|---|
| Petición a la API | span SERVER de FastAPI, por la instrumentación oficial | — |
| Ejecución de un trabajo | span `trabajo {etapa}` del worker, uno por ejecución (un reintento es otra traza) | Al encolar, la API guarda el `traceparent` W3C en la fila del trabajo. El worker lo extrae y crea el span raíz con un **link** a ese contexto, que es la correlación por defecto de las convenciones de mensajería **[Doc]**. Con un link, un trabajo reintentado no produce trazas gigantes ni colgantes |
| Corrida del harness | span `corrida` del harness | El harness llama a la API con la cabecera `traceparent`. El `secopilot.corrida.id` se guarda en el análisis y pasa a los atributos de sus trabajos |

### 3.3 Spans dentro de un trabajo

| Span | Lo emite | Atributos propios |
|---|---|---|
| `trabajo {etapa}` | worker | `secopilot.analisis.id`, `secopilot.analisis.version`, `secopilot.trabajo.id`, `secopilot.trabajo.etapa`, `secopilot.trabajo.intento`, `secopilot.owner.id`, `secopilot.corrida.id` (si la hay) |
| `lectura documento` | lectores | `secopilot.documento.id`, `secopilot.documento.formato`, `secopilot.documento.paginas` |
| `ocr pagina` | lectores | `secopilot.documento.id`, `secopilot.pagina`, `secopilot.ocr.calidad` |
| `recuperacion` | ia | `secopilot.recuperacion.candidatos`, `secopilot.recuperacion.k` |
| `anthropic.messages.create` | **SDK `anthropic`, sin código propio** | Los del SDK: `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens`, `anthropic.message.stop_reason`, `http.request.resend_count` y `error.type` **[Doc]**. Un solo span cubre la petición con todos sus reintentos **[Doc]** |
| `llamada modelo` | `ClienteModelo` (padre del span del SDK) | `gen_ai.prompt.name`, `gen_ai.prompt.version`, `secopilot.llm.coste_usd`, `secopilot.llm.respuestas` (1 o 2, por el reintento de esquema) |
| `validacion salida` | `ClienteModelo` | `secopilot.citas.total`, `secopilot.citas.descartadas` |

Las reglas del dominio son funciones puras sin E/S y no emiten spans. Su resultado queda en los atributos y eventos del trabajo.

**Atributos de correlación en todos los spans.** `secopilot.analisis.id`, `secopilot.corrida.id`, `secopilot.owner.id` y `secopilot.trabajo.etapa` se copian a **cada** span que empieza dentro de un trabajo, incluido el span nativo del SDK. Lo hace un `SpanProcessor` propio en `on_start`, que los lee del contexto de OpenTelemetry. Sin ellos no se podría agrupar el coste por análisis ni comparar versiones de prompt por corrida, porque una consulta sobre spans solo ve los atributos del propio span.

### 3.4 Eventos de span

| Evento | Span | Atributos |
|---|---|---|
| `secopilot.esquema_invalido` | `llamada modelo` | `secopilot.intento` |
| `secopilot.cita_descartada` | `validacion salida` | `secopilot.fragmento.id` (nunca el texto) |
| `secopilot.lectura_deficiente` | `ocr pagina` | `secopilot.pagina` |
| `secopilot.no_analizado` | `trabajo valoracion` | `secopilot.requisito.id`, `secopilot.causa` (código, no texto libre) |
| `secopilot.trabajo_reencolado` | `trabajo {etapa}` | `secopilot.causa` (`latido_vencido` o `infraestructura`) |

Si un trabajo falla, su span queda con estado `ERROR` y `error.type`.

### 3.5 Reglas de los atributos

- **Nunca llevan texto de documentos, prompts ni respuestas.** Solo identificadores opacos, recuentos, códigos y hashes. Una prueba unitaria lo comprueba con un exportador en memoria (§6).
- **Excepciones:** no se usa `record_exception` con el mensaje de la excepción, que puede llevar texto (un error de lectura, un nombre de archivo, un error de validación). Un fallo pone el estado `ERROR`, `error.type` con el nombre de la clase y, como descripción, un código de causa.
- **Rutas de la API:** las rutas solo llevan identificadores, nunca nombres de archivo. La instrumentación de FastAPI excluye `/api/v1/salud`.
- Los nombres propios van con el prefijo `secopilot.`. Cuando existe una convención GenAI, se usa la suya (`gen_ai.prompt.name` y `gen_ai.prompt.version`), aunque siga en estado Development **[Doc]**.
- Muestreo: se guardan todas las trazas. El volumen local es pequeño **[Sup]**.

## 4. Decisiones

### 4.1 Instrumentación

| Paquete | Versión | Uso |
|---|---|---|
| `opentelemetry-sdk` y `opentelemetry-api` | 1.46.1 **[Doc]** | TracerProvider, spans propios, propagación W3C |
| `opentelemetry-exporter-otlp-proto-http` | 1.46.1 **[Doc]** | Exportación a OpenObserve por OTLP/HTTP |
| `opentelemetry-instrumentation-fastapi` | 0.67b1 **[Doc]** | Span SERVER por petición |
| `opentelemetry-instrumentation-logging` | 0.67b1 **[Doc]** | `trace_id` y `span_id` en los logs JSON, para pasar de un log a su traza |
| SDK `anthropic` | la versión que fije el backend, desde 1.14.0 **[Doc]** | Span nativo de cada llamada. Se configura con el TracerProvider de la aplicación |

**Descartadas:**
- **`openinference-instrumentation-anthropic` (3.4.2).** Usa su propia convención (`llm.*`), no la GenAI, y registra el contenido por defecto **[Doc]**. Además duplicaría el span del SDK: la propia documentación de Phoenix manda crear el cliente con `open_telemetry=False` para no contar dos veces tokens y coste **[Doc]**.
- **OpenLLMetry (`opentelemetry-instrumentation-anthropic` 0.64.0).** Usa `gen_ai.*`, pero también registra el contenido por defecto **[Doc]**. Previsiblemente duplicaría el span del SDK, como las otras dos **[Sup]**.
- **`opentelemetry-instrumentation-genai-anthropic` (1.3b0), la oficial de OpenTelemetry.** Está en beta, en un repositorio aparte, y su `py.typed` no está confirmado **[Doc]**. El span del SDK ya da lo mismo sin otra dependencia.
- **`opentelemetry-instrumentation-sqlalchemy` y `-httpx`.** El worker reclama trabajos y actualiza el latido cada 15 s, así que la instrumentación de SQL llenaría las trazas de spans sin valor **[Sup]**. La de httpx duplicaría la llamada al modelo. Si hace falta ver una consulta concreta, se crea un span propio.
- **Métricas OTel.** El producto pide los datos por análisis, y esos datos ya están en `llamadas_modelo`. OpenObserve agrega desde las trazas. Emitir métricas añadiría código y una convención de tokens que sigue en Development **[Doc]**.

### 4.2 Backend: OpenObserve

| | |
|---|---|
| **Decisión** | `openobserve/openobserve:v1.2.0`, la última estable, del 24-11-2026 **[Doc]**. No se usa la v1.3.0-rc1, aunque GitHub la marque como «Latest» **[Doc]**. Un solo contenedor con almacenamiento en disco local. Volumen con nombre, fuera del repositorio. Puertos publicados solo en `127.0.0.1`. `mem_limit: 2g` en Compose. `ZO_TELEMETRY=false` **[Doc]** |
| **Por qué** | Es el candidato que, según su documentación, reúne cinco cosas: licencia OSI (AGPL-3.0), un solo contenedor (arm64 confirmado en la v1.3.0-rc1; en la v1.2.0, pendiente), columnas de tokens desde atributos `gen_ai.*`, alertas sobre trazas con historial en su interfaz, y logs y métricas por si se necesitan después **[Doc]**. La documentación no distingue qué alertas son de la edición open source ni enumera todos los `gen_ai.*` que lee: ambas cosas se comprueban en la §9 |
| **Coste** | OpenObserve calcula el coste por modelo con un catálogo de precios, cuya página de gestión es de las ediciones Enterprise y Cloud **[Doc]**. Las notas de la v1.3.0-rc1 incluyen un cambio que rechaza escribir precios en la edición open source; en la v1.2.0 no se ha verificado **[Doc]**. Por eso el coste lo pone la aplicación (§4.4) y el ADR no depende del cálculo de OpenObserve |
| **Credenciales** | El usuario y la clave iniciales de OpenObserve y la cabecera de autenticación del exportador OTLP viven en el `.env` local, no versionado |
| **Retención y disco** | Retención de 30 días y un tope de disco para el volumen **[Sup]**: las trazas sirven para depurar y no son un registro permanente. Lo que debe durar, como la comparación formal entre versiones de prompt, está en el manifiesto de cada corrida del harness. Los parámetros de OpenObserve que fijan la retención y su memoria interna se eligen en la §9 |
| **AGPL** | La AGPL obliga a publicar el código si se modifica y se ofrece como servicio en red. SECOPilot no modifica OpenObserve ni lo ofrece a terceros: solo lo ejecuta en local **[Sup]** |

### 4.3 Contenido de prompts y respuestas

- El SDK `anthropic` trabaja por defecto en modo `metadata_only`. El modo `content` añade al span `gen_ai.system_instructions`, `gen_ai.input.messages` y `gen_ai.output.messages`, que en SECOPilot son fragmentos de documentos **[Doc]**.
- **Decisión:** `metadata_only` en todos los entornos, incluida la evaluación con el gold set.
- Una persona puede activar `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` en su `.env` local para depurar un caso, solo con documentos públicos o sintéticos `SINT-`. Ninguna configuración versionada lo activa.
- **Barrera:** el proceso se niega a arrancar si el entorno es `evaluacion`, el que usa el gold set, y el modo es `content`. Así la regla no depende solo de la disciplina de quien lo ejecuta.
- Para ver qué recibió y qué respondió el modelo en un caso concreto, la fuente es la grabación de pruebas o la propia base de datos, no la traza.

### 4.4 Coste por llamada

- No existe un atributo ni una métrica estándar de coste. Las convenciones GenAI dicen que los contadores de tokens sirven como aproximación, y hay propuestas para un atributo de coste **[Doc]**.
- **Decisión:** el coste se calcula en `ClienteModelo` con una tabla de precios por modelo y tipo de token, también los de caché, versionada en el directorio de prompts y umbrales. El resultado se guarda en `llamadas_modelo` y en el atributo `secopilot.llm.coste_usd` del span `llamada modelo`.
- **Por qué:** el dato del producto (`llamadas_modelo`) y el de la observabilidad salen del mismo cálculo, y no dependen de un catálogo de precios externo ni de una función de pago.

### 4.5 Ciclo de vida de los prompts

Git es la fuente de la verdad. La observabilidad solo deja rastro de qué versión actuó en cada etapa:

| Etapa | Dónde vive | Qué deja la observabilidad |
|---|---|---|
| Borrador | rama de git; las pruebas usan respuestas grabadas | nada: en las pruebas el SDK de OpenTelemetry está desactivado |
| Grabación | una persona ejecuta la grabación con su clave | trazas con `gen_ai.prompt.version` nueva y `deployment.environment.name=desarrollo` |
| Evaluación en desarrollo | corrida del harness | trazas con `secopilot.corrida.id`. Se comparan latencia, tokens, coste y fallos entre versiones filtrando por `gen_ai.prompt.version` |
| Fusión | `master` | `service.version` y `secopilot.prompts.sha256` nuevos |
| Corrida de prueba | corrida única del harness | trazas de la corrida. Las métricas de calidad salen del manifiesto del harness, no de las trazas |

**Descartado:** el registro de prompts de una herramienta (Phoenix, Langfuse, Opik, MLflow). Su enlace oficial entre traza y prompt exige cargar el prompt desde su registro, lo que convierte la herramienta en la fuente **[Doc]**.

### 4.6 Alertas locales

Las reglas se definen en OpenObserve sobre las trazas. Según su documentación, su estado y su historial se consultan en su interfaz **[Doc]**; falta confirmarlo en la edición open source (§9). Sus definiciones se exportan a un archivo versionado en git y se cargan al levantar el entorno, para que git siga mandando **[Sup]**: falta comprobar la API de importación (§9). Valores iniciales **[Sup]**:

| Alerta | Condición |
|---|---|
| Reintentos del SDK | 10 o más spans del SDK con `http.request.resend_count > 0` en 10 min. Un 429 o un 5xx recuperado por el SDK no deja `error.type`, así que esta es la señal temprana |
| Límite de la API agotado | algún span del SDK con `error.type = rate_limit_error`, es decir, un 429 que agotó los reintentos |
| Trabajos fallidos | algún span `trabajo` en `ERROR` en los últimos 15 min |
| Coste de un análisis | la suma de `secopilot.llm.coste_usd` por `secopilot.analisis.id` supera el umbral versionado |
| Latencia del modelo | p95 de `llamada modelo` por encima de 60 s en 30 min (el timeout es de 120 s) |
| Salida inválida | eventos `secopilot.esquema_invalido` en más del 10 % de las llamadas de 30 min |
| Citas descartadas | `secopilot.citas.descartadas / secopilot.citas.total` por encima del 20 % en 30 min |
| Trabajos reencolados | algún evento `secopilot.trabajo_reencolado` en 15 min: un worker murió o falló la infraestructura |

Sin canal externo. **Cómo se entera una persona:** quien lanza una grabación o una corrida del harness revisa el historial de alertas al terminar, y el informe de la corrida anota si hubo alguna **[Sup]**. Si la edición open source exige un destino para guardar una alerta, el destino es un webhook a `host.docker.internal`, porque `127.0.0.1` dentro del contenedor es el propio contenedor. Ese webhook necesita un receptor mínimo que escriba una línea en un log local. Sería un proceso más, con su memoria, y se decide en la §9 **[Sup]**.

**Límites asumidos:**
- OpenObserve no ve lo que no llega como traza. Un worker caído no emite spans: lo detecta la cola con el latido, y la alerta de trabajos reencolados lo hace visible después.
- Si OpenObserve cae, el SDK de OpenTelemetry descarta los spans y lo escribe en el log del proceso. Se pierden trazas, pero `llamadas_modelo` conserva los datos del producto.

## 5. Opciones consideradas

### 5.1 Backends candidatos de un solo contenedor (ninguno con memoria medida)

| | **A. OpenObserve OSS (elegida)** | B. Grafana `otel-lgtm` | C. Jaeger v2 + alertas en SQL | D. Arize Phoenix | E. MLflow |
|---|---|---|---|---|---|
| Licencia | AGPL-3.0 (OSI) | Apache-2.0 la imagen; Grafana, Tempo y Loki AGPL-3.0 (OSI) | Apache-2.0 (OSI) | **ELv2, no OSI** | Apache-2.0 (OSI) |
| Última versión | v1.2.0 (24-11-2026) | 0.43.0 (11-12-2026) | 2.23.0 (05-11-2026) | 22.3.0 (09-12-2026) | 3.18.1 (09-12-2026) |
| Contenedores | 1 | 1, que incluye Collector, Prometheus, Tempo, Loki y Grafana | 1, más código propio de alertas | 1, con SQLite | 1, con SQLite |
| Memoria | sin dato oficial; hay que medirla | 1 GB «insuficiente», 2 GB por defecto **[Doc]**: justo en el límite. El fabricante la presenta para desarrollo, demos y pruebas **[Doc]** | baja **[Sup]**; sin dato oficial | sin dato oficial | sin dato oficial |
| Vista de LLM (tokens) | sí, columnas `gen_ai_usage_*` | no; paneles a mano | no | sí, la mejor de la lista | sí |
| Alertas locales | documentadas, con historial en la interfaz; edición open source sin confirmar | Grafana alerting, con el estado de cada regla en la interfaz; edición open source sin confirmar | no; hay que programarlas | no documentadas | no documentadas |
| Telemetría al fabricante | sí; `ZO_TELEMETRY=false` | Grafana: `reporting_enabled=false` y `check_for_updates=false`. La imagen no documenta cómo pasarlo, y Tempo, Loki y Prometheus no se consultaron | no documentada | sí; `PHOENIX_TELEMETRY_ENABLED=false` | sí; `MLFLOW_DISABLE_TELEMETRY=true` |

- **B** es la alternativa si OpenObserve falla en la medición o en las alertas (§8). Pierde la vista de tokens, queda justo en el límite de memoria sin margen y su telemetría está peor documentada.
- **C** es la opción mínima: trazas sin vista de LLM ni alertas. Las alertas serían consultas propias sobre `llamadas_modelo` y `trabajos`.
- **D** es lo que estaba previsto. Su vista de LLM, sus datasets y sus experimentos son los más completos, pero su licencia no es OSI y su documentación no describe alertas **[Doc]**. Si el equipo acepta licencias source-available, sería la primera alternativa para depurar prompts, con las alertas resueltas como en C.
- **E** gira en torno a su registro de prompts y sus experimentos. Acepta OTLP solo por HTTP, documenta las convenciones GenAI y su documentación no describe alertas **[Doc]**.

### 5.2 Plataformas descartadas por memoria o complejidad

| Plataforma | Licencia | Motivo del descarte |
|---|---|---|
| Langfuse 4.97.0 | MIT + `ee/` | Postgres, ClickHouse, Redis y S3. El Compose pide 4 CPU y 16 GiB **[Doc]** |
| Opik 2.4.18 | Apache-2.0 | MySQL, Redis, ClickHouse, ZooKeeper y MinIO. Imagen arm64 no confirmada **[Doc]** |
| SigNoz 0.154.0 | MIT + `ee/` | Cinco contenedores con ClickHouse. Pide al menos 4 GB para Docker **[Doc]** |
| Uptrace 2.2.0 | AGPL-3.0 | ClickHouse, Postgres y Redis **[Doc]** |
| ClickStack 2.48.0 | MIT (licencias de sus componentes sin verificar) | Recomienda 4 GB y 2 núcleos **[Doc]** |
| Laminar 0.3.5 | Apache-2.0; alertas Enterprise | Postgres, ClickHouse y Quickwit. Las alertas son de pago **[Doc]** |
| OpenLIT 2.2.0 | Apache-2.0 | ClickHouse y NATS. Los destinos de alerta son Enterprise. Imagen arm64 no confirmada **[Doc]** |
| Agenta 0.133.3 | MIT + `ee/` | Su producto se ha reorientado a construir agentes **[Doc]** |

### 5.3 OpenTelemetry Collector

No entra en el MVP. Serviría para enviar a varios destinos **[Sup]** y para redactar atributos o escribir JSONL **[Doc]**. Con un solo backend y sin contenido en los spans, sería un contenedor más sin función. Su procesador de redacción está en beta para trazas y su exportador a archivo, en alpha **[Doc]**.

## 6. Pruebas

- En los niveles sin servicios, `OTEL_SDK_DISABLED=true` y `ANTHROPIC_OPEN_TELEMETRY=false`. Ninguna prueba exporta a la red. Esas variables solo afectan a la configuración automática.
- Una prueba unitaria construye su propio `TracerProvider` con un exportador en memoria, ejecuta un trabajo con un `ClienteSimulado` y un documento `SINT-`, y comprueba cuatro cosas:
  - el árbol de spans de la §3, con sus atributos y eventos;
  - el link al `traceparent` guardado en la fila;
  - los atributos de correlación en todos los spans del trabajo;
  - que ningún atributo, evento, descripción de estado ni evento `exception` contiene una subcadena del texto del documento ni del prompt.
- Una prueba de configuración comprueba que el proceso no arranca si `deployment.environment.name=evaluacion` y el modo de contenido del SDK es `content`.
- El span nativo del SDK no se prueba: en las pruebas no hay llamada real.

## 7. Consecuencias

**A favor:**
- Un solo contenedor de observabilidad y una dependencia menos: desaparece la instrumentación de terceros para el modelo.
- Toda la telemetría usa OpenTelemetry y convenciones GenAI, así que cambiar a B, C o D solo cambia el destino OTLP.
- El contenido no sale del proceso por defecto.
- El coste y los tokens del producto y los de las trazas salen del mismo cálculo.

**En contra:**
- **Convenciones en Development:** los atributos `gen_ai.*` y los spans del SDK, en beta, pueden cambiar de nombre **[Doc]**. Se fija la versión del SDK con el lockfile y se revisa al actualizarlo.
- **AGPL:** obliga a revisar la licencia si algún día se ofrece OpenObserve a terceros como servicio.
- **Memoria sin dato oficial:** el límite de 2 GB se impone con `mem_limit`, pero no se sabe si OpenObserve trabaja bien con él.
- **Dos visores:** los logs siguen en la salida estándar. Se pasa del log a la traza por el `trace_id`.

**A revisar:**
- El catálogo de precios cuando cambien las tarifas del modelo.
- Los umbrales de alerta tras la primera corrida real.

## 8. Condiciones que revocan esta decisión

| Condición | Acción |
|---|---|
| Al ingerir la valoración de un proceso de 350 requisitos, el pico de OpenObserve en `docker stats` supera el 80 % del límite (1,6 GB) o el contenedor sufre algún OOM-kill. Con `mem_limit` el kernel mata el contenedor en vez de dejarlo crecer | Pasar a B con `LGTM_CONTAINER_MEMORY=2G`. Tiene el mismo techo y ningún margen, así que si tampoco cabe se pasa a C. Subir el límite de 2 GB exige una decisión nueva del equipo |
| Las columnas de tokens no aparecen con el span del SDK `anthropic` | Consultar los atributos `gen_ai_usage_*` con SQL en OpenObserve; si no se pueden consultar, reevaluar B y C |
| No existe imagen arm64 de la v1.2.0 | Fijar la primera versión estable posterior que la tenga |
| La edición open source no permite crear alertas sobre trazas, o no sin un destino | Con destino obligatorio: webhook a `host.docker.internal` (§4.6). Sin alertas en la edición open source: alertas en SQL sobre `llamadas_modelo` y `trabajos`, como en C |
| El equipo acepta licencias source-available | Reevaluar D, con alertas como en C |
| El span nativo del SDK `anthropic` deja de emitir tokens o reintentos | Añadir los atributos en el span `llamada modelo` desde la respuesta del SDK |
| Se necesita registrar contenido de forma habitual | Añadir un Collector con redacción y un ADR nuevo sobre datos personales |

## 9. Acciones

1. [ ] Aprobar este ADR y las dependencias de la §4.1 en el PR (los dos ingenieros).
2. [ ] Añadir OpenObserve v1.2.0 a `compose.yml`, fijado por digest, con `mem_limit: 2g`, volumen con nombre, puertos en `127.0.0.1` y `ZO_TELEMETRY=false`.
3. [ ] Medir con `docker stats` la memoria de OpenObserve en reposo y al ingerir un proceso real. Anotar el pico y aplicar la §8 si pasa de 2 GB.
4. [ ] Comprobar en la edición open source:
   - el endpoint OTLP/HTTP y su autenticación;
   - que las columnas de tokens aparecen con los spans del SDK `anthropic`;
   - que una alerta sobre trazas se guarda y deja historial sin destino externo;
   - la API para importar alertas desde un archivo;
   - que existe imagen arm64 de la v1.2.0;
   - los parámetros de retención, tope de disco y memoria interna compatibles con 2 GB.
5. [ ] Implementar el TracerProvider, el `SpanProcessor` de atributos de correlación, la propagación del `traceparent` por la tabla de trabajos y los spans y eventos de la §3, y conectar el TracerProvider al SDK `anthropic`.
6. [ ] Versionar la tabla de precios del modelo y escribir `secopilot.llm.coste_usd`.
7. [ ] Escribir la prueba de la §6.
8. [ ] Comprobar que `mypy --strict` pasa con los paquetes de la §4.1.

## 10. Qué no se afirma

- No se ha instalado ninguna herramienta ni se ha medido su memoria. Las versiones y funciones se tomaron de la documentación, los repositorios y PyPI el 2026-12-11.
- No se sabe la memoria que usa OpenObserve con la carga de SECOPilot.
- No se ha comprobado que la edición open source de OpenObserve muestre el coste cuando lo trae el span, ni qué alertas incluye, ni que guarde una alerta sin destino.
- No se ha comprobado que OpenObserve muestre como columnas los tokens del span del SDK `anthropic`, incluidos los de caché. Su documentación solo pone como ejemplo la instrumentación de OpenAI.
- No se ha comprobado que la v1.2.0 tenga imagen arm64; consta para la v1.3.0-rc1.
- Ninguna de las cinco opciones de la §5.1 tiene un consumo de memoria publicado: que quepan en 2 GB es una hipótesis que se mide en la §9.
- No se ha verificado si el catálogo de precios de OpenObserve incluye modelos Claude. Esta decisión no depende de ello.
- No se ha comprobado que los paquetes de la §4.1 publiquen tipos compatibles con `mypy --strict` más allá del SDK, el exportador HTTP y la instrumentación de FastAPI **[Doc]**.

## 11. Referencias

1. SDK `anthropic`, OpenTelemetry nativo (beta), modos de contenido y cómo desactivarlo: https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk
2. Atributos de los spans del SDK `anthropic`: un span por petición, reintentos incluidos, `http.request.resend_count`, `gen_ai.usage.*`: https://platform.claude.com/docs/en/api/opentelemetry/spans
3. CHANGELOG del SDK `anthropic`; 1.14.0 añade el tracing OpenTelemetry nativo: https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/CHANGELOG.md
4. Convenciones semánticas GenAI, estado Development, atributos de tokens y ausencia de atributo de coste: https://github.com/open-telemetry/semantic-conventions-genai
5. Convenciones de mensajería: links como correlación por defecto entre productor y consumidor: https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/
6. Propagación W3C en Python: https://opentelemetry.io/docs/languages/python/propagation/
7. Versiones en PyPI: https://pypi.org/project/opentelemetry-sdk/ · https://pypi.org/project/opentelemetry-exporter-otlp-proto-http/ · https://pypi.org/project/opentelemetry-instrumentation-fastapi/ · https://pypi.org/project/opentelemetry-instrumentation-logging/ · https://pypi.org/project/openinference-instrumentation-anthropic/ · https://pypi.org/project/opentelemetry-instrumentation-anthropic/ · https://pypi.org/project/opentelemetry-instrumentation-genai-anthropic/
8. OpenInference, contenido registrado por defecto y variables `OPENINFERENCE_HIDE_*`: https://raw.githubusercontent.com/Arize-ai/openinference/main/python/openinference-instrumentation/src/openinference/instrumentation/config.py
9. Phoenix y el span duplicado del SDK (`open_telemetry=False`): https://arize.com/docs/phoenix/integrations/llm-providers/anthropic/anthropic-tracing
10. Licencia de Phoenix (ELv2): https://raw.githubusercontent.com/Arize-ai/phoenix/main/LICENSE
11. OpenObserve: licencia https://raw.githubusercontent.com/openobserve/openobserve/main/LICENSE · versiones https://github.com/openobserve/openobserve/releases · alertas e historial https://openobserve.ai/docs/user-guide/alerts/ y https://openobserve.ai/docs/user-guide/analytics/alerts/alert-history/ · LLM https://openobserve.ai/docs/integration/ai/llm-applications/ · precios de modelos https://openobserve.ai/docs/integration/ai/model-pricing/ · telemetría https://openobserve.ai/docs/telemetry/
12. Grafana `otel-lgtm`: https://github.com/grafana/docker-otel-lgtm · estado de las alertas en la interfaz: https://grafana.com/docs/grafana/latest/alerting/monitor-status/view-alert-state/
13. Jaeger v2: https://www.jaegertracing.io/docs/latest/getting-started/
14. MLflow, ingesta OTLP y telemetría: https://www.mlflow.org/docs/latest/genai/tracing/opentelemetry/ingest/ · https://mlflow.org/docs/latest/community/usage-tracking/
15. Langfuse, requisitos del Compose: https://langfuse.com/self-hosting/deployment/docker-compose
16. Opik, despliegue local: https://www.comet.com/docs/opik/self-host/local_deployment
17. SigNoz, instalación en Docker: https://signoz.io/docs/install/docker/
18. Uptrace: https://raw.githubusercontent.com/uptrace/uptrace/master/README.md
19. ClickStack: https://raw.githubusercontent.com/hyperdxio/hyperdx/main/README.md
20. Laminar, opciones de alojamiento: https://laminar.sh/docs/hosting-options
21. OpenLIT, alertas: https://docs.openlit.io/latest/openlit/alerts
22. Agenta: https://raw.githubusercontent.com/Agenta-AI/agenta/main/README.md
23. OpenTelemetry Collector, procesador de redacción y exportador a archivo: https://github.com/open-telemetry/opentelemetry-collector-contrib
