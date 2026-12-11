# ADR-009: Observabilidad con OpenTelemetry y MLflow — trazas, runs, ciclo de vida de los prompts y alertas locales

- **Estado:** Propuesto
- **Fecha:** 2026-12-11
- **Responsables de la decisión:** el equipo del proyecto, formado por dos ingenieros

> Leyenda: **[Hecho]** dato del producto o de su entorno · **[Doc]** documentación oficial consultada el 2026-12-11 (URL en §11) · **[Sup]** supuesto o valoración propia, sin medir. Ninguna herramienta de este ADR se ha instalado ni probado: es una decisión de escritorio.

## 1. Contexto

### 1.1 Qué hay que observar

SECOPilot procesa los documentos de un proceso de contratación pública colombiano y los documentos de una empresa. Extrae requisitos y busca evidencias. A cada requisito le asigna un estado explicado y citado, y de ahí deriva por reglas una recomendación **[Hecho]**.

El trabajo largo no lo hace la API. Lo hace un worker que toma trabajos de una cola en una tabla de MariaDB. Hay un trabajo por etapa y unidad **[Hecho]**:
- `lectura` y `clasificacion` de cada documento;
- `extraccion` de cada documento del proceso;
- `valoracion` de cada requisito;
- `resumen` del análisis.

Un proceso tiene de 36 a 680 páginas y de 80 a 350 requisitos. Una prueba de concepto midió unos 14 s por requisito con el modelo, en serie **[Hecho]**.

El backend está en Python 3.12, con una API FastAPI y un worker que ejecuta los trabajos en hilos. El modelo es Claude Haiku por API, con el SDK oficial `anthropic` y salida JSON Schema estricta. Toda llamada pasa por una única interfaz, `ClienteModelo` **[Hecho]**. Las pruebas no usan red ni clave de la API **[Hecho]**. Cada llamada al modelo ya guarda en la tabla `llamadas_modelo` sus tokens, coste, duración y reintentos, y se agregan por análisis **[Hecho]**. Un harness propio ejecuta corridas de evaluación contra un gold set y deja un manifiesto por corrida **[Hecho]**.

Hasta ahora el stack preveía:
- `opentelemetry-sdk` 1.45.3;
- la instrumentación `openinference-instrumentation-anthropic` 3.4.0;
- Arize Phoenix como visor local.

No consta una comparación con alternativas **[Hecho]**. Este ADR hace esa comparación entre **plataformas integradas**, no entre herramientas sueltas, y fija qué se observa, con qué y cómo.

**Sustituye lo anterior:**
- sube OpenTelemetry a 1.46.1;
- quita OpenInference;
- cambia Phoenix por MLflow (§2).

### 1.2 Requisitos que la observabilidad debe cumplir

| Requisito | Origen |
|---|---|
| Medir por análisis la duración, los errores, los reintentos, los tokens y el coste | Requisito no funcional del producto **[Hecho]** |
| Registrar en cada corrida de evaluación los modelos, los prompts, los parámetros y la versión del código | Requisito funcional del harness y requisito de mantenibilidad del producto **[Hecho]** |
| Prompts, umbrales y reglas versionados en git y separados del código de aplicación. **Git es la fuente de la verdad** de cada prompt | Requisito del producto y decisión del equipo **[Hecho]** |
| **El harness evalúa y la plataforma muestra.** Las métricas de calidad las calcula el harness. La plataforma las guarda y permite comparar corridas, y el manifiesto sigue siendo la prueba reproducible | Decisión del equipo (2026-12-11) |
| Los documentos reales del gold set tienen datos personales y solo se guardan en local: nunca en el repositorio, la integración continua ni servicios compartidos. Al repositorio solo llegan métricas agregadas y resultados con identificadores opacos, sin texto | Decisión del autor **[Hecho]** |
| Las trazas que puedan llevar texto de esos documentos no salen de la máquina. La telemetría de uso de cada herramienta se puede apagar | Derivado de la fila anterior **[Sup]** |
| Alertas **solo locales**: visibles en la herramienta o en la máquina, sin canal externo | Decisión del equipo (2026-12-11) |
| Software **open source**, con licencia aprobada por la OSI, en Docker sobre el Mac Apple Silicon de 32 GB del encargo y junto al resto del stack | Licencia: decisión del equipo (2026-12-11). Máquina **[Hecho]** |
| **La plataforma de observabilidad entera no supera 6 GB de memoria y usa de 2 a 4 núcleos.** En la misma máquina corren MariaDB, Qdrant, el almacén S3, los embeddings, el reranker y el OCR. El stack de recuperación se eligió con el criterio de dejar al menos 10 GB libres, y sus cifras se midieron en una máquina de 48 GB: en la de 32 GB están pendientes | Presupuesto: decisión del equipo (2026-12-11). Criterio y medición del stack de recuperación **[Hecho]** |

### 1.3 Qué significa «run» en este ADR

Hay dos niveles:

- **Ejecución del producto.** Se describe con el modelo de datos de OpenTelemetry:
  - una **traza** es el árbol de una unidad de trabajo;
  - un **span** es cada operación de ese árbol, con su inicio, su fin y su estado;
  - los **atributos** son los pares clave-valor de un span o del recurso que lo emite;
  - los **eventos** son hechos con marca de tiempo dentro de un span.

  La §3 fija qué trazas, spans, atributos y eventos emite SECOPilot.
- **Corrida de evaluación.** Es un *run* de MLflow por cada corrida del harness, con sus parámetros, métricas y manifiesto (§4.6).

### 1.4 Criterios de decisión

En este orden:
- **(C1) Privacidad:**
  - los datos quedan en local;
  - la telemetría de la herramienta se puede apagar;
  - el contenido no se registra por defecto.
- **(C2) Encaje:** cabe en 6 GB y en 2 a 4 núcleos, en Docker arm64. Ninguna plataforma publica su consumo para un uso tan pequeño, así que el encaje se juzga por los mínimos que sí publican y se confirma midiendo (§9).
- **(C3) Licencia OSI** de las funciones que se usan, sin depender de una edición de pago.
- **(C4) Integración:** una sola plataforma para trazas con tokens y coste, runs de evaluación comparables, registro de prompts y alertas locales.
- **(C5) Superficie mínima:** pocos servicios y pocas dependencias que revisar.
- **(C6) Neutralidad:** convenciones estándar de OpenTelemetry, para poder cambiar de plataforma sin tocar el código.

## 2. Decisión (resumen)

1. **Instrumentación con OpenTelemetry estándar y sin bibliotecas de terceros para el modelo.**
   - El SDK `anthropic` emite sus propios spans OpenTelemetry desde la versión 1.14.0, con las convenciones semánticas GenAI (`gen_ai.*`). Por defecto **no** registran el contenido de los mensajes **[Doc]**. Esa función está en **beta** y sus nombres y atributos pueden cambiar **[Doc]**: por eso se fija la versión exacta del SDK y una prueba vigila los atributos (§6, §8).
   - Se quita la instrumentación OpenInference.
   - El resto lo emite el código de SECOPilot con `opentelemetry-sdk`: spans de API, trabajos y etapas, atributos propios y eventos.
2. **Plataforma: MLflow 3.18.1 open source (Apache-2.0), autoalojado en un contenedor**, con base de datos SQLite y artefactos en un volumen local.
   - Recibe las trazas por OTLP/HTTP y mapea los atributos `gen_ai.*` a tokens y modelo **[Doc]**.
   - Calcula el coste por traza **[Doc]**.
   - Tiene un registro de prompts, runs con parámetros y métricas, y un dashboard de uso con peticiones, latencia, errores y tokens **[Doc]**.
   - Es la única plataforma integrada que reúne licencia OSI, un solo servicio y esa cobertura (§5).
3. **Git manda sobre los prompts; MLflow los refleja.**
   - Un comando sincroniza `prompts/` hacia el registro de MLflow en un solo sentido, con el commit y el hash.
   - La aplicación sigue leyendo los prompts de git, nunca del registro.
   - Cada span lleva el nombre y la versión del prompt (§4.5).
4. **El harness evalúa y MLflow muestra.** Cada corrida del harness es un run de MLflow con parámetros, métricas agregadas y el manifiesto como artefacto (§4.6).
5. **Alertas locales con código propio.** MLflow open source no tiene alertas **[Doc]**. Un proceso aparte, el vigía, evalúa reglas versionadas sobre MariaDB y registra los resultados en MLflow, así que el estado y el historial se ven en su interfaz (§4.7).
6. **Coste calculado por la aplicación.** No hay atributo estándar de coste **[Doc]**. La tabla de precios versionada es la fuente: alimenta `llamadas_modelo` y el atributo del span, y también el catálogo de MLflow si se confirma que se puede (§4.4).
7. **Contenido desactivado por defecto en todo entorno.** Activarlo es un acto local y explícito de una persona (§4.3).

```mermaid
flowchart LR
    API[API FastAPI] -- "OTLP/HTTP /v1/traces, solo 127.0.0.1" --> ML[(MLflow 3.18.1 OSS<br/>1 contenedor, SQLite<br/>≤ 6 GB, 2-4 núcleos)]
    W[Worker] -- OTLP/HTTP --> ML
    W --> SDK["SDK anthropic<br/>span nativo gen_ai.*"]
    SDK -. "mismo TracerProvider" .-> W
    API -- "traceparent en la fila" --> Q[[tabla trabajos]]
    W -- "SKIP LOCKED + link al traceparent" --> Q
    W --> DB[(MariaDB:<br/>llamadas_modelo, trabajos)]
    H[Harness] -- "run por corrida:<br/>parámetros, métricas, manifiesto" --> ML
    G[(git: prompts/)] -- "sincronización en un sentido" --> ML
    AL[Vigía de alertas] -- "agregados, sin ids" --> DB
    AL -- "run diario con métricas" --> ML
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
| Ejecución de un trabajo | span `trabajo {etapa}` del worker, uno por ejecución. Un reintento es otra traza | Al encolar, la API guarda el `traceparent` W3C en la fila del trabajo. El worker lo extrae y crea el span raíz con un **link** a ese contexto, que es la correlación por defecto de las convenciones de mensajería **[Doc]**. Con un link, un trabajo reintentado no produce trazas gigantes ni colgantes |
| Corrida del harness | span `corrida` del harness | El harness llama a la API con la cabecera `traceparent`. El `secopilot.corrida.id` se guarda en el análisis y pasa a los atributos de sus trabajos |

**Quién ve MLflow.** Solo el equipo, en su máquina. Ninguna ruta del producto consulta MLflow y las empresas no tienen acceso. Por eso las trazas de todas las empresas conviven en un experimento, distinguidas por un identificador opaco.

**Agrupación en MLflow.** MLflow convierte los atributos OTel `session.id` y `user.id` en la sesión y el usuario de la traza **[Doc]**. SECOPilot pone:
- `session.id` = `secopilot.analisis.id`, para que todos los trabajos de un análisis queden en una sesión;
- `user.id` = `secopilot.owner.id`, un identificador opaco, nunca un nombre ni un correo.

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

**Atributos de correlación en todos los spans.** Un `SpanProcessor` propio, en `on_start`, lee del contexto de OpenTelemetry estos atributos y los copia a **cada** span que empieza dentro de un trabajo, incluido el span nativo del SDK:
- `secopilot.analisis.id`;
- `secopilot.corrida.id`;
- `secopilot.owner.id`;
- `secopilot.trabajo.etapa`;
- `session.id` y `user.id`.

Sin ellos no se podría agrupar el coste por análisis ni comparar versiones de prompt por corrida.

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
- **Excepciones:** no se usa `record_exception` con el mensaje de la excepción, que puede llevar texto: un error de lectura, un nombre de archivo, un error de validación. Un fallo pone:
  - el estado `ERROR`;
  - `error.type` con el nombre de la clase;
  - como descripción, un código de causa.
- **Rutas de la API:** las rutas solo llevan identificadores, nunca nombres de archivo. La instrumentación de FastAPI excluye `/api/v1/salud`.
- Los nombres propios van con el prefijo `secopilot.`. Cuando existe una convención GenAI, se usa la suya (`gen_ai.prompt.name` y `gen_ai.prompt.version`), aunque siga en estado Development **[Doc]**.
- Muestreo: se guardan todas las trazas. El volumen local es pequeño **[Sup]**.

## 4. Decisiones

### 4.1 Instrumentación

| Paquete | Versión | Uso |
|---|---|---|
| `opentelemetry-sdk` y `opentelemetry-api` | 1.46.1 **[Doc]** | TracerProvider, spans propios, propagación W3C |
| `opentelemetry-exporter-otlp-proto-http` | 1.46.1 **[Doc]** | Exportación a MLflow por OTLP/HTTP. MLflow no acepta gRPC **[Doc]** |
| `opentelemetry-instrumentation-fastapi` | 0.67b1 **[Doc]** | Span SERVER por petición |
| `opentelemetry-instrumentation-logging` | 0.67b1 **[Doc]** | `trace_id` y `span_id` en los logs JSON, para pasar de un log a su traza |
| SDK `anthropic` | 2.17.0, la que fija el backend **[Hecho]**; el tracing nativo existe desde 1.14.0 **[Doc]** | Span nativo de cada llamada, en beta **[Doc]**. Se configura con el TracerProvider de la aplicación. Subir de versión exige repasar los atributos de la §3.3 |
| Cliente `mlflow` | la misma versión que el servidor; si basta el paquete reducido, se decide en la §9 | **Solo en el harness, la sincronización de prompts y el vigía de alertas.** La API y el worker no lo importan: hablan OTLP estándar |
| `opentelemetry-instrumentation-threading` | 0.67b1, solo si la §9 lo exige | El worker ejecuta los trabajos en hilos. Si el contexto no pasa al hilo, se crea el span del trabajo dentro del hilo o se añade esta instrumentación |

El exportador envía la cabecera `x-mlflow-experiment-id`, que MLflow exige para la ingesta OTLP **[Doc]**, y la credencial de MLflow si su autenticación cubre la ingesta (§9). Las dos van en la configuración del exportador por variables de entorno, no en el código.

**Descartadas:**
- **`openinference-instrumentation-anthropic` (3.4.2).** Usa su propia convención (`llm.*`), no la GenAI, y registra el contenido por defecto **[Doc]**. Además duplicaría el span del SDK: la propia documentación de Phoenix manda crear el cliente con `open_telemetry=False` para no contar dos veces tokens y coste **[Doc]**.
- **OpenLLMetry (`opentelemetry-instrumentation-anthropic` 0.64.0).** Usa `gen_ai.*`, pero también registra el contenido por defecto **[Doc]**. Previsiblemente duplicaría el span del SDK **[Sup]**.
- **`opentelemetry-instrumentation-genai-anthropic` (1.3b0), la oficial de OpenTelemetry.** Está en beta, en un repositorio aparte **[Doc]**. El span del SDK ya da lo mismo sin otra dependencia.
- **Trazado con el SDK de MLflow (`mlflow.anthropic.autolog`, decoradores).** Ataría el código de la aplicación a MLflow y rompería C6. Con OTLP estándar, cambiar de plataforma es cambiar un endpoint.
- **`opentelemetry-instrumentation-sqlalchemy` y `-httpx`.**
  - El worker reclama trabajos y actualiza el latido cada 15 s, así que la instrumentación de SQL llenaría las trazas de spans sin valor **[Sup]**.
  - La de httpx duplicaría la llamada al modelo.
  - Si hace falta ver una consulta concreta, se crea un span propio.
- **Métricas OTel.** El producto pide los datos por análisis, y esos datos ya están en `llamadas_modelo` y en las trazas.

### 4.2 Plataforma: MLflow

| | |
|---|---|
| **Decisión** | MLflow 3.18.1, la última versión **[Doc]**. Un contenedor `mlflow server`, imagen oficial `ghcr.io/mlflow/mlflow`, que publica `linux/arm64` **[Doc]**. Backend SQLite y artefactos en disco, en un volumen con nombre fuera del repositorio. Puertos publicados solo en `127.0.0.1`. `mem_limit: 6g` y `cpus: 4` en Compose |
| **Por qué** | Cubre con una sola pieza y en la edición libre las funciones que se usan **[Doc]**: ingesta OTLP con mapeo de `gen_ai.*`, coste por traza, sesiones y usuarios, búsqueda de trazas, dashboard de uso, registro de prompts con versiones y alias, y runs con parámetros, métricas y artefactos. Licencia Apache-2.0 y proyecto de la Linux Foundation desde 2020 **[Doc]** |
| **Base de datos** | SQLite, el backend por defecto **[Doc]**: no añade ningún servicio. La ingesta OTLP y el dashboard exigen un backend SQL, y SQLite lo es **[Doc]**. MariaDB no figura entre los dialectos documentados (`mysql`, `mssql`, `sqlite`, `postgresql`) **[Doc]**, así que no se reutiliza la MariaDB del producto. Además, mezclaría datos de observabilidad con los del producto. Si SQLite se queda corto (§8), se pasa a un contenedor PostgreSQL dentro del mismo presupuesto |
| **Extras del servidor** | El cálculo de coste exige el extra `genai` en el servidor **[Doc]**, y la autenticación básica, el extra `auth` **[Doc]**. Que la imagen oficial los incluya no está documentado. Si no los incluye, se construye una imagen mínima `FROM ghcr.io/mlflow/mlflow:v3.18.1` que los instale fijados a 3.18.1 (§9) |
| **Credenciales** | Autenticación básica (`--app-name basic-auth`) con la clave de administración y la clave secreta de Flask en el `.env` local, no versionado **[Doc]**. Si la autenticación protege también `/v1/traces` no está documentado **[Doc]**. La defensa principal es publicar solo en `127.0.0.1` |
| **Telemetría** | `MLFLOW_DISABLE_TELEMETRY=true` en el servidor, la API, el worker y el harness. También se apaga la telemetría de la interfaz desde su ajuste de administración **[Doc]** |
| **Retención y disco** | MLflow no documenta borrado automático por antigüedad **[Doc]**. Las trazas se borran a mano o con un comando periódico, y se conservan 30 días **[Sup]**. Los runs de evaluación no se borran: son pocos y son el historial. Los runs diarios de alertas se conservan 90 días **[Sup]** |
| **Funciones que no se usan** | Jueces LLM en línea dentro del servidor: exigen un AI Gateway y llamadas al modelo desde el servidor **[Doc]**, y las llamadas reales al modelo las lanza una persona. `mlflow.genai.evaluate` con jueces: el harness ya evalúa |

### 4.3 Contenido de prompts y respuestas

- El SDK `anthropic` trabaja por defecto en modo `metadata_only`. El modo `content` añade al span `gen_ai.system_instructions`, `gen_ai.input.messages` y `gen_ai.output.messages`, que en SECOPilot son fragmentos de documentos **[Doc]**. MLflow mostraría esos atributos como entradas y salidas del span **[Doc]**.
- **Decisión:** `metadata_only` en todos los entornos, incluida la evaluación con el gold set.
- Una persona puede activar `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` en su `.env` local para depurar un caso, solo con documentos públicos o sintéticos `SINT-`. Ninguna configuración versionada lo activa.
- **Barrera:** el gold set es real en sus dos particiones, desarrollo y prueba **[Hecho]**. Por eso la API, el worker y el harness se niegan a arrancar con el modo `content`, salvo que una variable local declare que solo se cargan documentos públicos o `SINT-`. Con esa variable activa, el harness se niega a cargar el gold set real.
- Los artefactos que el harness sube a MLflow siguen la misma regla: manifiesto con identificadores opacos, sin texto de documentos.
- Para ver qué recibió y qué respondió el modelo en un caso concreto, la fuente es la grabación de pruebas o la propia base de datos, no la traza.

### 4.4 Coste por llamada

- No existe un atributo ni una métrica estándar de coste. Las convenciones GenAI dicen que los contadores de tokens sirven como aproximación **[Doc]**.
- **Decisión:** el coste se calcula en `ClienteModelo` con una tabla de precios por modelo y tipo de token, incluidos los de caché. La tabla está versionada en el directorio de prompts y umbrales. El resultado se guarda en `llamadas_modelo` y en el atributo `secopilot.llm.coste_usd` del span `llamada modelo`.
- **MLflow también calcula el coste**, con su catálogo de precios o con uno propio indicado en `MLFLOW_MODEL_CATALOG_URI` (desde 3.18.0) **[Doc]**. Si el formato lo permite, ese catálogo se genera desde la misma tabla de precios, y así los dos cálculos coinciden **[Sup]**. Si no, el coste de MLflow es orientativo y el que vale es el de la aplicación.
- **Hay una discrepancia que vigilar.** El SDK emite `gen_ai.usage.cache_write.input_tokens` **[Doc]**, y MLflow documenta el mapeo de `gen_ai.usage.cache_creation.input_tokens` **[Doc]**. Si no coinciden, MLflow no verá las escrituras en caché y su coste quedará por debajo. Además, la 3.18.1 corrige un coste negativo con los contadores de caché de Anthropic **[Doc]**. Las dos cosas se comprueban en la §9.
- **Por qué:** el dato del producto (`llamadas_modelo`) es el requisito, y no puede depender de un catálogo externo.

### 4.5 Ciclo de vida de los prompts

Se compararon tres modos:

| Modo | Cómo funciona | A favor | En contra |
|---|---|---|---|
| **A. El registro manda en ejecución** | La aplicación carga cada prompt con `mlflow.genai.load_prompt()`. MLflow enlaza la traza con la versión automáticamente **[Doc]** | Enlace nativo, sin código propio | MLflow pasa a ser la fuente en ejecución, contra «git manda». La API y el worker dependerían de MLflow para funcionar y las pruebas sin red tendrían que simularlo. Las versiones del registro son números internos, no commits **[Doc]** |
| **B. Solo etiquetas en la traza** | La aplicación lee `prompts/` de git. La traza lleva `gen_ai.prompt.name`, `gen_ai.prompt.version` y `secopilot.prompts.sha256`. No se usa el registro | Lo más simple. Git es la única fuente | No hay vista de versiones ni diferencias en la plataforma. Comparar versiones es filtrar trazas y runs por atributo |
| **C. Git sincroniza al registro, la aplicación lee de git** | Como B en ejecución. Además, un comando sincroniza `prompts/` hacia el registro en un solo sentido con `mlflow.genai.register_prompt()` **[Doc]**: solo cuando cambia el contenido, con el commit como mensaje y etiquetas con la versión del repositorio y el hash | Git sigue siendo la fuente y la ejecución no depende de MLflow. La plataforma muestra las versiones de cada prompt con sus etiquetas, y los runs de evaluación citan las versiones. Que muestre diferencias entre versiones no está comprobado | Hay un comando más que mantener. El enlace explícito entre una traza y la versión del registro no funciona por OTLP puro: el atributo `mlflow.linkedPrompts` en un span no enlaza **[Doc]**. Hay dos vías a posteriori por verificar (§9): una llamada REST que fija la etiqueta de traza `mlflow.linkedPrompts`, documentada en el issue, y un método de cliente que no consta en la documentación |

**Decisión: modo C.**
- La ejecución lee solo de git.
- El registro de MLflow es un espejo de lectura. Nadie edita prompts en su interfaz.
- **Identidad de una versión:** la de git. `gen_ai.prompt.version` lleva la versión declarada en el archivo del prompt, y el hash del contenido va en la etiqueta de la versión del registro. El número que asigna MLflow es solo una etiqueta local: dos máquinas numeran distinto el mismo contenido.
- El enlace entre las trazas y la versión se hace por atributos, como en B. Si una de las vías a posteriori funciona, el harness enlaza además las trazas de cada corrida.
- **Quién sincroniza:** la persona que lanza una grabación o una corrida, con un comando del harness, antes de empezar. La integración continua no puede, porque MLflow solo existe en local.
- **Si alguien edita un prompt en la interfaz de MLflow:** la siguiente sincronización publica la versión de git encima, y el harness avisa si la última versión del registro no coincide con el hash de git **[Sup]**.

| Etapa | Dónde vive | Qué queda en MLflow |
|---|---|---|
| Borrador | rama de git; las pruebas usan respuestas grabadas | nada: en las pruebas el SDK de OpenTelemetry está desactivado |
| Grabación | una persona sincroniza y ejecuta la grabación con su clave | versión nueva en el registro y trazas con su `gen_ai.prompt.version` |
| Evaluación en desarrollo | corrida del harness | un run con las versiones de prompt como parámetros, comparable con los anteriores |
| Fusión | `master` | `service.version` y `secopilot.prompts.sha256` nuevos en las trazas |
| Corrida de prueba | corrida única del harness, lanzada por una persona | nada: su resultado queda solo en el manifiesto (§4.6) |

### 4.6 Evaluación: el harness evalúa y MLflow muestra

- Cada corrida del harness sobre el conjunto de desarrollo crea un run de MLflow en el experimento `evaluacion-desarrollo`.
- **Las corridas sobre el conjunto de prueba no se suben a MLflow.** Su resultado queda solo en el manifiesto. Así no aparecen al lado de las de desarrollo, a un clic de compararlas, y nadie ajusta nada contra ellas.
- **Parámetros:**
  - commit;
  - modelo y versión del SDK `anthropic`;
  - versiones y hashes de los prompts;
  - `secopilot.prompts.sha256`;
  - hash de los umbrales y de la tabla de precios;
  - identificador de la corrida.
- **Métricas:** las agregadas que ya calcula el harness, más duración, tokens y coste totales de la corrida. El harness solo habla con la API por HTTP **[Hecho]**, así que esos totales salen de un endpoint de la API que agrega `llamadas_modelo` por análisis. El identificador de la corrida es un campo nuevo del análisis.
- **La comparación fiable entre versiones de prompt es por los parámetros de estos runs.** Filtrar trazas por atributos propios depende de que la búsqueda de MLflow lo permita: documenta filtros por etiquetas, metadatos, nombre y tipo de span, pero no por atributos arbitrarios de span **[Doc]** (§9).
- **Artefacto:** el manifiesto de la corrida, con identificadores opacos y sin texto.
- MLflow etiqueta los runs con `mlflow.source.git.commit` cuando se ejecutan desde un repositorio git **[Doc]**. La comparación entre corridas se hace con la vista de comparación de runs **[Doc]**.
- **El manifiesto sigue siendo la prueba reproducible.** MLflow es la vista para comparar. Si se pierde el volumen de MLflow, se pierde la vista, no la evidencia.

### 4.7 Alertas locales

MLflow open source no tiene alertas: hay una petición abierta para añadirlas, y sus webhooks solo cubren eventos del registro, los prompts y presupuestos **[Doc]**. Las alertas se resuelven con un comando propio:

- **Reglas** en un archivo versionado junto a los umbrales, con nombre, consulta, umbral y ventana.
- **Datos:** consultas SQL parametrizadas sobre `llamadas_modelo` y `trabajos` en MariaDB. Son datos del producto: no dependen de que la observabilidad funcione.
- **Quién las evalúa:** el **vigía**, un proceso aparte con su propio `service.name` (`secopilot-vigia`), que repite la evaluación cada 5 minutos. No vive en el worker, para que un worker caído siga detectándose.
- **Aislamiento por empresa.** Hoy solo dos funciones de la cola pueden operar sobre todas las empresas, y una prueba de arquitectura mantiene esa lista cerrada **[Hecho]**. El vigía necesita una excepción más: una función de acceso global que devuelve solo agregados (recuentos, sumas, percentiles), nunca identificadores de empresa, análisis ni documentos. Entra en esa lista cerrada y la prueba de arquitectura la cubre.
- **Dónde se ve:**
  - un run por día en el experimento `alertas`, con una métrica por regla y un paso por evaluación: el estado y su historial se ven en las gráficas de MLflow sin acumular miles de runs;
  - una regla disparada escribe además una línea `WARNING` en el log del vigía;
  - el harness, al terminar una corrida, lee de MLflow las alertas de su intervalo y las lista en su informe.
- **La visibilidad es pasiva:** nadie recibe un aviso. Quien lanza una grabación o una corrida revisa el informe y el experimento `alertas`. Es lo que permite el requisito de alertas solo locales.

| Regla inicial **[Sup]** | Condición | Datos |
|---|---|---|
| Reintentos del modelo | 10 o más llamadas con reintentos en 10 min | existen: reintentos por llamada **[Hecho]** |
| Coste por análisis | algún análisis por encima del coste fijado en los umbrales | existen: coste por llamada **[Hecho]** |
| Latencia | p95 de la duración de las llamadas por encima de 60 s en 30 min | existen: duración por llamada **[Hecho]** |
| Trabajos fallidos | aumenta el número de trabajos en estado fallido | existen: estado del trabajo **[Hecho]**. Sin instante del fallo, se compara con la evaluación anterior |
| Límite de la API agotado | alguna llamada que terminó en error de límite de peticiones | **falta** una columna con el tipo de error de la llamada |
| Salidas inválidas | más del 10 % de llamadas con reintento de esquema en 30 min | **falta** distinguir el reintento de esquema de los demás |
| Trabajos reencolados | algún reencolado por latido vencido en 15 min | **falta** registrar el reencolado: hoy el trabajo vuelve a pendiente sin rastro **[Hecho]** |

Las tres reglas con datos que faltan necesitan un cambio de esquema que se propone aparte (§9). Hasta entonces no se activan.

Las reglas que necesiten datos que solo están en las trazas, como las citas descartadas, se añaden si esos recuentos pasan a la base de datos o si la búsqueda de trazas de MLflow permite filtrar por esos atributos (§9).

**Límite asumido:** es código propio: unas pocas consultas, un bucle y un proceso más, ligero. A cambio, no hay canal externo ni otra plataforma.

## 5. Opciones consideradas

### 5.1 Plataformas integradas

| | **A. MLflow 3.18.1** (elegida) | **B. OpenLIT 2.2.0** | **C. Langfuse 4.97.0** | **D. Phoenix 22.3.0** |
|---|---|---|---|---|
| Licencia | Apache-2.0 **[Doc]** | Apache-2.0; las funciones Enterprise van aparte **[Doc]** | MIT, salvo las carpetas `ee/` **[Doc]** | ELv2, no OSI **[Doc]** |
| Servicios | servidor y SQLite | `openlit`, ClickHouse y NATS **[Doc]** | web, worker, ClickHouse, Redis, PostgreSQL, MinIO y AI Gateway **[Doc]** | un proceso con SQLite o PostgreSQL **[Doc]** |
| Memoria publicada | ninguna | ninguna | mínimos por servicio de unos 26 GiB y 11 núcleos; ClickHouse solo, 8 GiB. El Compose pide una máquina de 4 núcleos y 16 GiB **[Doc]** | ninguna |
| arm64 | sí, en la imagen oficial **[Doc]** | sin confirmar | sí, salvo MinIO, sin confirmar **[Doc]** | sin confirmar |
| OTLP y `gen_ai.*` | HTTP; mapeo documentado **[Doc]** | HTTP y gRPC; `gen_ai.*` **[Doc]** | HTTP; mapeo documentado **[Doc]** | HTTP y gRPC; convierte `gen_ai.*` a su convención **[Doc]** |
| Coste | sí, con catálogo propio posible **[Doc]** | sí **[Doc]** | sí; su tabla incluye Claude Haiku 4.5 y admite precios propios **[Doc]** | sin verificar |
| Prompts | registro con versiones y alias, alimentable por script **[Doc]** | Prompt Hub con versiones **[Doc]** | registro alimentable por API **[Doc]** | versiones y etiquetas **[Doc]** |
| Runs de evaluación | runs con parámetros, métricas y artefactos; comparación **[Doc]** | evaluaciones; datasets sin confirmar **[Doc]** | experimentos, scores subidos por API y comparación **[Doc]** | datasets y experimentos **[Doc]** |
| Alertas en la edición libre | no **[Doc]** | por umbral, avisos solo en la interfaz **[Doc]** | desde la v4, con webhook, Slack, PagerDuty o GitHub como canales **[Doc]**. Que sean de la edición libre se deduce de que no figuran entre las de pago; no hay frase explícita. Ningún canal es solo local | no documentadas **[Doc]** |
| Retención | sin borrado automático documentado | sin confirmar | solo Enterprise **[Doc]** | sin confirmar |
| Telemetría | se apaga **[Doc]** | variable en el Compose, efecto sin confirmar **[Doc]** | se apaga, pero la comprobación de versiones no **[Doc]** | se apaga **[Doc]** |

**Por qué A:**
- Es la única con licencia OSI, sin ClickHouse y con runs, registro de prompts, coste y dashboard en la edición libre.
- Le faltan las alertas. Se cubren con código propio sobre datos del producto (§4.7), un coste acotado frente a tres servicios más.

**Por qué no B:**
- Sus alertas «solo en la interfaz» encajan mejor que nadie con el requisito.
- Pero depende de ClickHouse y NATS, sin consumo publicado ni arm64 confirmado.
- Su soporte de datasets y experimentos no está confirmado.
- Es la **alternativa** si MLflow falla en la medición o en la ingesta (§8).

**Por qué no C:**
- Es la más completa: lo cubre todo, alertas incluidas, aunque con canales que no son solo locales.
- Pero sus mínimos oficiales multiplican por cuatro el presupuesto, y ClickHouse solo ya pide 8 GiB.
- Una guía no oficial bajó ClickHouse a 4 GB quitando sus logs de sistema. Otras fuentes no oficiales avisan de que ClickHouse puede morir por falta de memoria en las fusiones incluso con 7 u 8 GB. No se toma como base.
- La retención es de pago.
- La comprobación de versiones contra su web no se puede apagar.

**Por qué no D:** la licencia no es OSI y no tiene alertas.

### 5.2 Otras plataformas, descartadas

| Plataforma | Licencia | Por qué se descarta |
|---|---|---|
| Opik 2.4.18 | Apache-2.0 | MySQL, Redis, ClickHouse, ZooKeeper, MinIO y dos backends. Pide 4 vCPU y 8 GB más ClickHouse, que necesita al menos 2 núcleos y 8 GiB **[Doc]** |
| LangWatch 3.35.0 | Apache-2.0 más módulos `enterprise/` | Es la única con prompts en archivos de git y sincronización por CLI, aunque no consta que eso funcione autoalojado. Pero usa ClickHouse, PostgreSQL, Redis y almacén de objetos, y su perfil de desarrollo pide unos 2,8 CPU y 6,9 Gi **[Doc]**: no cabe |
| Laminar 0.3.5 | Apache-2.0 | PostgreSQL, ClickHouse y Quickwit. Sus alertas son de la edición Enterprise **[Doc]** y no consta un registro de prompts |
| Helicone | Apache-2.0 | En mantenimiento tras su compra en 2026; la última versión es de agosto de 2025 **[Doc]** |
| Lunary | sin verificar | El repositorio no responde **[Doc]** |
| Agenta | MIT más `ee/` | Ha pivotado a un espacio de trabajo de agentes **[Doc]** |
| Evidently 0.7.23 | Apache-2.0 | Evaluación y monitorización; trazado `gen_ai.*` no confirmado y alertas solo en su nube **[Doc]** |

### 5.3 Herramientas separadas

La alternativa a una plataforma es montar piezas sueltas. Por ejemplo, un backend de trazas con alertas, como OpenObserve o Grafana con Tempo, más el harness con su manifiesto y sin registro de prompts. Cabría en menos memoria, pero no da runs comparables ni registro de prompts en una sola interfaz, y eso es lo que pide este ADR. Queda como último recurso de la §8.

### 5.4 OpenTelemetry Collector

No entra en el MVP: la aplicación exporta directamente a MLflow. Serviría para enviar a dos destinos a la vez, por ejemplo para comparar MLflow y OpenLIT en la medición, y para redactar atributos **[Doc]**. Si se usa en la §9, es temporal.

## 6. Pruebas

- En los niveles sin servicios, `OTEL_SDK_DISABLED=true`, `ANTHROPIC_OPEN_TELEMETRY=false` y `MLFLOW_DISABLE_TELEMETRY=true`. Ninguna prueba exporta a la red. Las variables de OpenTelemetry solo afectan a la configuración automática.
- Una prueba unitaria construye su propio `TracerProvider` con un exportador en memoria. Ejecuta un trabajo con un `ClienteSimulado` y un documento `SINT-`, y comprueba:
  - el árbol de spans de la §3, con sus atributos y eventos;
  - el link al `traceparent` guardado en la fila;
  - los atributos de correlación, `session.id` y `user.id` en todos los spans del trabajo;
  - que ningún atributo, evento, descripción de estado ni evento `exception` contiene una subcadena del texto del documento ni del prompt.
- Una prueba de configuración comprueba que la API, el worker y el harness no arrancan con el modo `content` sin la variable de solo documentos públicos o `SINT-`, y que con ella el harness rechaza el gold set real.
- Una prueba de contrato fija los nombres de los atributos del span del SDK `anthropic` que usa la §3.3, a partir de una respuesta grabada. Si una subida de versión los cambia, falla.
- Las reglas de alerta se prueban como consultas: pruebas de tabla sobre datos sintéticos, con un límite justo por debajo y otro justo por encima del umbral. La escritura en MLflow se sustituye por un doble.
- La sincronización de prompts se prueba con un registro simulado. Debe ser idempotente: si el contenido no cambia, no crea versión.
- El span nativo del SDK no se prueba de extremo a extremo: en las pruebas no hay llamada real.

## 7. Consecuencias

**A favor:**
- Una sola plataforma para trazas, coste, sesiones por análisis, historial de prompts, corridas comparables y estado de las alertas.
- Un contenedor y SQLite: ningún servicio pesado más en la máquina.
- La aplicación solo habla OTLP estándar. Cambiar de plataforma es cambiar el endpoint, y el cliente `mlflow` queda en el harness y los comandos.
- Git sigue siendo la fuente de los prompts y el manifiesto la evidencia. MLflow se puede perder sin perder nada que el producto necesite.

**En contra:**
- Las alertas son código propio que hay que escribir y probar, con un proceso más y una excepción al aislamiento por empresa, limitada a agregados.
- Tres reglas de alerta necesitan un cambio de esquema antes de activarse.
- El enlace nativo entre trazas y versiones de prompt no funciona por OTLP. Se compara por atributos.
- Retención manual: hay que borrar trazas periódicamente.
- SQLite con escritura concurrente de la API, el worker y el harness puede quedarse corto. No hay mediciones publicadas (§8).
- Hay que alinear el stack descrito para el backend: Phoenix y OpenInference salen, y entran MLflow y las dependencias de §4.1. Cada dependencia nueva se propone con su versión y espera aprobación.

**A revisar:**
- La memoria y la CPU reales, al ingerir la valoración de un proceso de 350 requisitos (§9).
- Si MLflow añade alertas nativas, sustituyen al comando propio.

## 8. Condiciones que revocan esta decisión

| Condición | Qué se hace |
|---|---|
| Al ingerir la valoración de un proceso de 350 requisitos, el pico de MLflow en `docker stats` supera el 80 % de 6 GB (4,8 GB), o el contenedor sufre algún OOM-kill | Revisar el número de workers del servidor; si no basta, pasar a B y medirla igual |
| SQLite da bloqueos o errores de escritura con la API, el worker y el harness a la vez | Contenedor PostgreSQL para MLflow, dentro de los 6 GB |
| MLflow no muestra tokens ni modelo con el span nativo del SDK `anthropic` | Añadir los atributos que espera en el span `llamada modelo`; si no basta, reevaluar B |
| La imagen oficial no trae los extras `genai` y `auth`, o una imagen propia no funciona | Imagen propia fijada a 3.18.1; si no es viable, coste solo desde la aplicación y sin autenticación, publicando solo en `127.0.0.1` |
| Una versión nueva del SDK `anthropic` cambia los nombres o atributos del span nativo | No subir la versión hasta adaptar la §3.3 y la prueba de contrato; si deja de emitir spans, se crea el span de la llamada en `ClienteModelo` con los atributos `gen_ai.*` |
| El equipo acepta superar 6 GB para tener alertas nativas y la plataforma más completa | Reevaluar C (Langfuse) con sus mínimos oficiales |
| El equipo acepta licencias no OSI | Reevaluar D (Phoenix) |
| Ninguna plataforma cabe en el presupuesto | Herramientas separadas (§5.3) |

## 9. Acciones

1. [ ] Aprobar este ADR y alinear con él la descripción del stack del backend.
2. [ ] Proponer las dependencias nuevas con su versión exacta y su motivo, y esperar aprobación: las de §4.1, el cliente `mlflow` y, si hace falta, la imagen propia del servidor.
3. [ ] Añadir MLflow 3.18.1 a `compose.yml`, fijado por digest, con:
   - SQLite y artefactos en un volumen con nombre;
   - `mem_limit: 6g` y `cpus: 4`;
   - puertos en `127.0.0.1`;
   - `MLFLOW_DISABLE_TELEMETRY=true`;
   - autenticación básica con las claves en el `.env` local.
4. [ ] Comprobar en local, sin datos reales:
   - qué extras trae la imagen oficial;
   - si la autenticación protege `/v1/traces`;
   - que el span nativo del SDK `anthropic` aparece con modelo y tokens;
   - si las escrituras en caché (`cache_write` frente a `cache_creation`) llegan al coste;
   - si `MLFLOW_MODEL_CATALOG_URI` acepta un catálogo generado desde la tabla de precios;
   - si `session.id` y `user.id` agrupan como se espera;
   - si la búsqueda de trazas filtra por atributos propios;
   - si funciona alguna vía a posteriori para enlazar trazas con versiones de prompt (la llamada REST o el método de cliente);
   - que el `SpanProcessor` copia los atributos de correlación al span nativo del SDK;
   - que el contexto llega a los hilos del worker; si no, aplicar la fila de `opentelemetry-instrumentation-threading` de la §4.1.
5. [ ] Medir con `docker stats` la memoria y la CPU de MLflow al ingerir la valoración de un proceso de 350 requisitos, y anotar el resultado aquí. Aplicar la §8 si hace falta.
6. [ ] Implementar:
   - el TracerProvider;
   - el `SpanProcessor` de atributos de correlación;
   - la propagación del `traceparent` por la tabla de trabajos;
   - los spans y eventos de la §3;
   - la conexión del TracerProvider al SDK `anthropic`.
7. [ ] Implementar la sincronización de prompts (§4.5), el endpoint de totales por análisis, el run por corrida del harness (§4.6) y el vigía de alertas con su función de acceso global (§4.7).
8. [ ] Proponer el cambio de esquema que necesitan las tres reglas pendientes: tipo de error de la llamada, marca de reintento de esquema y registro del reencolado.
9. [ ] Implementar la barrera de arranque y las pruebas de la §6.
10. [ ] Fijar la retención de trazas y el comando que borra las antiguas.

## 10. Qué no se afirma

- Ninguna de las plataformas de la §5.1 publica un consumo de memoria que confirme que cabe en 6 GB. Para MLflow es una hipótesis que se mide en la §9.
- No se ha comprobado que MLflow muestre los tokens y el coste del span nativo del SDK `anthropic`. Su documentación describe el mapeo de `gen_ai.*`, pero no menciona ese SDK.
- No se ha comprobado que el catálogo de precios de MLflow incluya Claude Haiku, ni que acepte un catálogo propio con el formato de la tabla de SECOPilot.
- No se ha comprobado que la imagen oficial incluya los extras `genai` y `auth`.
- No se ha comprobado que la autenticación básica proteja la ingesta OTLP.
- No se ha comprobado el método de cliente para enlazar trazas con versiones de prompt. Lo que está documentado es que el atributo en un span no enlaza.
- No se ha medido cómo se comporta SQLite con la escritura concurrente de la API, el worker y el harness.
- Las reglas de alerta y sus umbrales son una propuesta inicial, sin datos de uso.
- No se ha comprobado que la búsqueda de trazas de MLflow filtre por atributos propios de span, ni que el registro muestre diferencias entre versiones de un prompt.
- No se ha comprobado que el contexto de OpenTelemetry pase a los hilos del worker ni que el `SpanProcessor` alcance al span del SDK.
- De Langfuse, OpenLIT y las demás solo se ha leído la documentación. Que no quepan es una conclusión sacada de sus mínimos publicados, no una medición.

## 11. Referencias

1. SDK `anthropic`, OpenTelemetry nativo (beta), modos de contenido y cómo desactivarlo: https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk
2. Atributos de los spans del SDK `anthropic`: un span por petición, reintentos incluidos, `http.request.resend_count`, `gen_ai.usage.*`: https://platform.claude.com/docs/en/api/opentelemetry/spans
3. CHANGELOG del SDK `anthropic`; 1.14.0 añade el tracing OpenTelemetry nativo: https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/CHANGELOG.md
4. Convenciones semánticas GenAI, estado Development, atributos de tokens y ausencia de atributo de coste: https://github.com/open-telemetry/semantic-conventions-genai
5. Convenciones de mensajería: links como correlación por defecto entre productor y consumidor: https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/
6. Versiones en PyPI: https://pypi.org/project/opentelemetry-sdk/ · https://pypi.org/project/opentelemetry-exporter-otlp-proto-http/ · https://pypi.org/project/opentelemetry-instrumentation-fastapi/ · https://pypi.org/project/opentelemetry-instrumentation-logging/ · https://pypi.org/project/openinference-instrumentation-anthropic/ · https://pypi.org/project/opentelemetry-instrumentation-anthropic/ · https://pypi.org/project/opentelemetry-instrumentation-genai-anthropic/
7. OpenInference, contenido registrado por defecto: https://raw.githubusercontent.com/Arize-ai/openinference/main/python/openinference-instrumentation/src/openinference/instrumentation/config.py · Phoenix y el span duplicado del SDK: https://arize.com/docs/phoenix/integrations/llm-providers/anthropic/anthropic-tracing
8. MLflow, versiones y licencia: https://github.com/mlflow/mlflow/releases · https://github.com/mlflow/mlflow · Linux Foundation: https://www.linuxfoundation.org/press/press-release/the-mlflow-project-joins-linux-foundation
9. MLflow, despliegue, backend SQL y dialectos: https://mlflow.org/docs/latest/self-hosting/ · https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/ · imagen y plataformas: https://github.com/mlflow/mlflow/pkgs/container/mlflow · https://mlflow.org/docs/latest/ml/docker/
10. MLflow, autenticación básica: https://mlflow.org/docs/latest/self-hosting/security/basic-http-auth/ · telemetría: https://mlflow.org/docs/latest/community/usage-tracking/
11. MLflow, ingesta OTLP: https://mlflow.org/docs/latest/genai/tracing/opentelemetry/ingest/ · mapeo de atributos `gen_ai.*`: https://www.mlflow.org/docs/latest/genai/tracing/opentelemetry/attribute-mapping/ · sesiones y usuarios: https://mlflow.org/docs/latest/genai/tracing/track-users-sessions/ · búsqueda: https://mlflow.org/docs/latest/genai/tracing/search-traces/
12. MLflow, tokens y coste: https://mlflow.org/docs/latest/genai/tracing/token-usage-cost/ · dashboard: https://mlflow.org/docs/latest/genai/tracing/observe-with-traces/dashboard/ · trazado en producción: https://mlflow.org/docs/latest/genai/tracing/prod-tracing/
13. MLflow, registro de prompts: https://mlflow.org/docs/latest/genai/prompt-registry/ · uso en aplicaciones y enlace automático: https://mlflow.org/docs/latest/genai/prompt-registry/use-prompts-in-apps/ · enlace por OTLP que no funciona: https://github.com/mlflow/mlflow/issues/23888
14. MLflow, runs, métricas y etiqueta de commit: https://mlflow.org/docs/latest/ml/tracking/tracking-api/ · evaluación: https://mlflow.org/docs/latest/genai/eval-monitor/quickstart/ · evaluación en línea: https://mlflow.org/docs/latest/genai/eval-monitor/automatic-evaluations/
15. MLflow, sin alertas nativas: https://github.com/mlflow/mlflow/issues/23958 · webhooks: https://mlflow.org/docs/latest/self-hosting/webhooks/
16. OpenLIT, instalación y servicios: https://docs.openlit.io/latest/openlit/installation · alertas: https://docs.openlit.io/latest/openlit/alerts.md · Enterprise: https://docs.openlit.io/latest/openlit/enterprise.md
17. Langfuse, Compose y requisitos: https://langfuse.com/self-hosting/deployment/docker-compose · mínimos por servicio: https://langfuse.com/self-hosting/configuration/scaling · ClickHouse: https://langfuse.com/self-hosting/deployment/infrastructure/clickhouse
18. Langfuse, ediciones: https://langfuse.com/pricing-self-host · https://langfuse.com/self-hosting/license-key · alertas: https://langfuse.com/docs/observability/features/alerts · retención: https://langfuse.com/docs/administration/data-retention · telemetría y comprobación de versiones: https://langfuse.com/self-hosting/security/telemetry
19. Langfuse, OpenTelemetry: https://langfuse.com/integrations/native/opentelemetry · coste: https://langfuse.com/docs/observability/features/token-and-cost-tracking · licencia: https://github.com/langfuse/langfuse/blob/main/LICENSE · adquisición: https://langfuse.com/blog/joining-clickhouse
20. Phoenix, licencia: https://raw.githubusercontent.com/Arize-ai/phoenix/main/LICENSE · autoalojado: https://arize.com/docs/phoenix/self-hosting · conversión de `gen_ai.*`: https://arize.com/docs/phoenix/release-notes/05-2026/05-15-2026-otel-semconv-conversion
21. Opik, despliegue local y escala: https://www.comet.com/docs/opik/self-host/local_deployment.md · https://www.comet.com/docs/opik/self-host/scaling.md
22. LangWatch, autoalojado y licencias: https://langwatch.ai/docs/self-hosting/overview · https://langwatch.ai/docs/self-hosting/licensing
23. Laminar, opciones de alojamiento: https://laminar.sh/docs/hosting-options.md
24. Helicone, compra: https://mintlify.com/blog/mintlify-acquires-helicone · Agenta, licencia: https://raw.githubusercontent.com/Agenta-AI/agenta/main/LICENSE · Evidently, trazado: https://docs.evidentlyai.com/quickstart_tracing.md
