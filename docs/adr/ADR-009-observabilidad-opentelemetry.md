# ADR-009: Observabilidad con OpenTelemetry y MLflow

- **Estado:** Aceptado (2026-12-11)
- **Fecha:** 2026-12-11
- **Aprueba:** el autor del TFM. **Ejecuta:** el equipo del proyecto, formado por dos ingenieros.

> Leyenda: **[Hecho]** dato del producto o de su entorno · **[Doc]** documentación oficial consultada el 2026-12-11 (URL en §9) · **[Sup]** supuesto propio, sin medir. Nada de este ADR se ha instalado ni probado. Lo que falta comprobar está en una sola lista, la §6.

## 1. Contexto

SECOPilot contrasta los requisitos de un proceso de contratación pública colombiano con los documentos de una empresa. El trabajo largo lo hace un worker que toma trabajos de una tabla `trabajos` de MariaDB: un trabajo por etapa y unidad. Ejecuta los trabajos en hilos **[Hecho]**.

Hay dos perfiles **[Hecho]**:
- **Administración** crea la licitación, extrae y valida sus requisitos y la publica.
- **Cada empresa** abre una postulación sobre una licitación publicada y la valora con sus documentos. Una postulación se puede valorar varias veces, y cada vez sube su `version_analisis`.

Cada fila lleva `tipo_propietario` y `owner_id`, y el `owner_id` sale de la sesión **[Hecho]**. En este ADR, **análisis** es una valoración de una postulación, es decir, una `version_analisis`.

Un proceso tiene de 36 a 680 páginas y de 80 a 350 requisitos **[Hecho]**. El modelo es Claude Haiku, con el SDK `anthropic` 2.17.0, y toda llamada pasa por `ClienteModelo` **[Hecho]**. Cada llamada guarda en `llamadas_modelo` sus tokens, coste, duración y reintentos **[Hecho]**.

El harness ejecuta corridas de evaluación sobre el gold set. Habla con la API por HTTP y deja un manifiesto por corrida **[Hecho]**. El gold set completo es real, con datos personales, en sus dos particiones, desarrollo y prueba, y solo se guarda en local. Hay además un subconjunto público versionado, con pliegos públicos y perfiles `SINT-` **[Hecho]**.

**Alcance.** Este ADR observa solo SECOPilot en ejecución:
- la API;
- el worker y sus etapas **[Hecho]**:
  - `lectura` (con OCR);
  - `clasificacion`;
  - `extraccion` y `validacion` de requisitos de la licitación;
  - `indexacion` de los documentos de la empresa;
  - `valoracion` de cada requisito con su recuperación de evidencias, que es el análisis de brechas;
  - `resumen`;
- las corridas de evaluación del harness.

**No observa** a los agentes de IA que se usan para desarrollar el código de SECOPilot, ni sus sesiones, ni sus costes. Esos agentes no emiten trazas a MLflow, y MLflow no recibe nada de ellos.

El stack previsto era `opentelemetry-sdk` 1.45.3, la instrumentación OpenInference y Arize Phoenix, sin comparación con alternativas **[Hecho]**. Este ADR lo sustituye.

### 1.1 Requisitos

| Requisito | Origen |
|---|---|
| **R1.** Duración, errores, reintentos, tokens y coste por análisis | Producto **[Hecho]**. Ya lo cubre `llamadas_modelo` |
| **R2.** Cada corrida de evaluación registra modelo, prompts, parámetros y versión del código | Producto **[Hecho]**. Ya lo cubre el manifiesto |
| **R3.** Prompts versionados en git, que es la fuente de la verdad | Producto **[Hecho]** |
| **R4.** Ningún texto del gold set completo llega al repositorio ni sale de la máquina, salvo el envío al modelo por API, que está autorizado | Producto **[Hecho]**. Este ADR añade que tampoco llega a las trazas ni a MLflow |
| **E1.** Una plataforma integrada para trazas y corridas, en lugar de herramientas sueltas | Equipo (2026-12-11) |
| **E2.** El harness evalúa y la plataforma muestra | Equipo (2026-12-11) |
| **E3.** Alertas solo locales, sin canal externo | Equipo (2026-12-11) |
| **E4.** Licencia OSI. Docker en el Mac Apple Silicon de 32 GB del encargo. Como mucho 6 GB de memoria y de 2 a 4 núcleos para la observabilidad | Equipo (2026-12-11). Máquina **[Hecho]** |

R1 a R4 son obligatorios. E1 a E4 mejoran el trabajo del equipo. **Si falta tiempo, se recorta E antes que R** (§7).

## 2. Decisión

1. **Instrumentación con OpenTelemetry estándar** (`opentelemetry-sdk` 1.46.1), exportada por OTLP/HTTP.
2. **El span de cada llamada al modelo lo crea `ClienteModelo`.** El SDK `anthropic` se construye siempre con `open_telemetry=False`. Su tracing nativo está en beta, sus atributos pueden cambiar y existe desde hace dos meses **[Doc]**. Con un span propio, el equipo elige los atributos y ninguno lleva contenido.
3. **Plataforma: MLflow 3.18.1 open source** (Apache-2.0), en un contenedor con SQLite:
   - recibe las trazas por OTLP;
   - guarda un run por cada corrida de evaluación sobre el conjunto de desarrollo.
4. **Prompts: solo etiquetas en la traza.** No se usa el registro de prompts de MLflow (§4.4).
5. **Alertas: el harness evalúa reglas al final de cada corrida** y las escribe en el run y en su informe (§4.5).
6. **Fuera del perímetro de aislamiento.** MLflow solo lo ve el equipo, en su máquina. Ninguna ruta del producto lo consulta, las empresas no tienen acceso y no se muestra en la demo.

```mermaid
flowchart LR
    API[API] -- "OTLP/HTTP" --> ML[(MLflow 3.18.1<br/>SQLite, 127.0.0.1)]
    W[Worker] -- "OTLP/HTTP" --> ML
    API -- "traceparent en la fila" --> Q[[trabajos]]
    W -- "link al traceparent" --> Q
    W --> DB[(llamadas_modelo)]
    H[Harness] -- "GET …/consumo" --> API
    H -- "REST: run, parámetros, métricas, alertas" --> ML
```

## 3. Modelo de trazas

### 3.1 Recurso

| Atributo | Valor |
|---|---|
| `service.name` | `secopilot-api` o `secopilot-worker` |
| `service.version` | salida de `git describe --always --dirty` |
| `deployment.environment.name` | uno de los entornos de la §4.2 |
| `secopilot.prompts.sha256` | huella de `prompts/` (§4.4) al arrancar el proceso |

### 3.2 Trazas y spans

- **Petición a la API.** El span SERVER lo crea `opentelemetry-instrumentation-fastapi` 0.67b1.
- **Ejecución de un trabajo.**
  - Al encolar, la API guarda el `traceparent` W3C en la fila.
  - El worker crea el span raíz `trabajo {etapa}` dentro del hilo que ejecuta el trabajo, con un **link** a ese `traceparent`. Es la correlación por defecto de las convenciones de mensajería **[Doc]**.
  - Cada ejecución del trabajo es otra traza con su propio span raíz, también la que sigue a un reencolado por latido o a «Reintentar». `secopilot.trabajo.intento` toma el valor de `intentos` de la fila.
  - Como el span raíz se crea en el hilo, no hay contexto que pasar entre hilos.

| Span | Atributos |
|---|---|
| `trabajo {etapa}` (raíz) | `session.id`, que MLflow usa como sesión **[Doc]**: el id de la postulación en las etapas de empresa y el de la licitación en las de administración · `secopilot.postulacion.id` o `secopilot.licitacion.id` · `secopilot.analisis.version` (`version_analisis`, solo en postulaciones) · `secopilot.propietario.tipo` · `secopilot.owner.id` (id opaco) · `secopilot.trabajo.id` · `secopilot.trabajo.etapa` · `secopilot.trabajo.intento` · `secopilot.corrida.id` (si la hay) |
| `lectura documento` | `secopilot.documento.id` · `secopilot.documento.formato` · `secopilot.documento.paginas` |
| `ocr pagina` | `secopilot.documento.id` · `secopilot.pagina` (entero desde 1) |
| `recuperacion` | `secopilot.recuperacion.candidatos` · `secopilot.recuperacion.k` |
| `llamada modelo` (lo crea `ClienteModelo`) | `gen_ai.operation.name` = `chat` · `gen_ai.provider.name` = `anthropic` · `gen_ai.request.model` · `gen_ai.response.model` · `gen_ai.usage.input_tokens` · `gen_ai.usage.output_tokens` · `gen_ai.usage.cache_read.input_tokens` · `gen_ai.usage.cache_creation.input_tokens`, los nombres que MLflow mapea **[Doc]** · `gen_ai.prompt.name` · `gen_ai.prompt.version` · `secopilot.llm.coste_usd` · `secopilot.llm.reintentos` |
| `validacion salida` | `secopilot.citas.total` · `secopilot.citas.descartadas` |

**Llamadas y reintentos.** Hay tres capas de reintento **[Hecho]**: el SDK repite hasta 3 peticiones HTTP, `ClienteModelo` pide hasta 2 respuestas si la salida no valida el esquema y la cola ejecuta un trabajo hasta 2 veces. En la traza:
- hay un span `llamada modelo` por respuesta, así que una llamada a `ClienteModelo` crea 1 o 2;
- `secopilot.llm.reintentos` cuenta las peticiones HTTP repetidas por el SDK en esa respuesta, de 0 a 2;
- `secopilot.intento`, en el evento `esquema_invalido`, numera la respuesta dentro de la llamada, 1 o 2.

**Tokens.** `gen_ai.usage.input_tokens` es el `input_tokens` de la respuesta de la API, sin caché. La lectura de caché va en `gen_ai.usage.cache_read.input_tokens` y la escritura en `gen_ai.usage.cache_creation.input_tokens`.

| Evento | Span | Atributos |
|---|---|---|
| `secopilot.esquema_invalido` | `llamada modelo` | `secopilot.intento` |
| `secopilot.cita_descartada` | `validacion salida` | En `extraccion`: `secopilot.documento.id` · `secopilot.pagina` · `secopilot.causa`. En las etapas que citan fragmentos: `secopilot.fragmento.id` |
| `secopilot.no_analizado` | `trabajo valoracion` | `secopilot.requisito.id` · `secopilot.causa` |

`secopilot.causa` y la descripción de estado de un span fallido usan los valores de `causa_fallo` de la tabla `trabajos`. En `secopilot.cita_descartada`, `secopilot.causa` es el motivo del descarte: `cita_no_verificada`, `tipo_desconocido` o `categoria_desconocida`.

### 3.3 Reglas de privacidad

1. **Ningún atributo, evento ni descripción lleva texto de documentos, prompts o respuestas.** Solo identificadores opacos, recuentos, códigos y hashes.
2. **Un fallo** pone el estado `ERROR`, `error.type` con el nombre de la clase y la causa de la regla anterior. No se usa `record_exception`.
3. **El exportador va envuelto en un filtro.** Antes de exportar elimina los eventos `exception` y los atributos `url.query` y `url.full`, que la instrumentación de FastAPI puede añadir **[Sup]**.
4. Se guardan todas las trazas, sin muestreo.

## 4. Decisiones de detalle

### 4.1 MLflow

| Aspecto | Decisión |
|---|---|
| Imagen | `ghcr.io/mlflow/mlflow:v3.18.1`, fijada por digest. Publica `linux/arm64` **[Doc]**. Sin modificar: no se instala nada aparte |
| Arranque | `mlflow server --backend-store-uri sqlite:///<volumen>/mlflow.db --workers 1`, con artefactos en el mismo volumen con nombre. Un solo worker, para que solo uno escriba en SQLite |
| Compose | Servicio en el perfil `observabilidad`, apagado por defecto. Puerto publicado solo en `127.0.0.1`. `mem_limit: 2g` y `cpus: 2` |
| Telemetría | `MLFLOW_DISABLE_TELEMETRY=true` **[Doc]** |
| Autenticación | Ninguna. La protección es que solo escucha en `127.0.0.1` |
| Coste | MLflow calcula el coste en el servidor si tiene el extra `genai` **[Doc]**. No se sabe si la imagen lo trae ni si su catálogo incluye Claude, y este ADR no depende de ello. El coste lo calcula `ClienteModelo` con `prompts/precios.yaml` y lo guarda en `llamadas_modelo` y en `secopilot.llm.coste_usd` |
| Experimentos | Las trazas van al experimento `0` (Default), con la cabecera `x-mlflow-experiment-id: 0` que exige la ingesta OTLP **[Doc]**. Los runs van a `evaluacion-desarrollo`, que el harness crea si no existe |
| Retención | Ninguna en el MVP. Para vaciarlo, una persona borra el volumen |
| Máquina de referencia | Las corridas que cuentan se lanzan en el Mac M5 Pro de 48 GB, máquina de referencia desde el 12 de diciembre (S0-04, `docs/adr/decisiones-sprint-0.md`; consecuencia en §7) |

### 4.2 Entornos y exportación

El entorno se fija con `SECOPILOT_ENTORNO`, la variable que ya usa el backend **[Hecho]**, con los valores de la tabla, y el proceso lo copia a `deployment.environment.name`.

La exportación se activa con `OTEL_TRACES_EXPORTER=otlp`, `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf` y `OTEL_EXPORTER_OTLP_ENDPOINT` apuntando a MLflow en `127.0.0.1`. El valor por defecto en `.env.ejemplo` y en el Compose de pruebas es `OTEL_TRACES_EXPORTER=none`. Quien levanta el perfil `observabilidad` en `desarrollo`, o lanza una corrida en `evaluacion-desarrollo`, lo pone en `otlp`.

| `deployment.environment.name` | Exporta trazas | Run en MLflow |
|---|---|---|
| `desarrollo` | solo con el perfil `observabilidad` levantado y `OTEL_TRACES_EXPORTER=otlp` | no |
| `evaluacion-desarrollo` | sí | sí |
| `evaluacion-prueba` | **no**: API y worker arrancan con `OTEL_TRACES_EXPORTER=none` | **no**: el resultado queda solo en el manifiesto, y así nada del conjunto de prueba aparece junto a las corridas de desarrollo |
| `demo` | no | no |

Si no está definida `MLFLOW_TRACKING_URI`, el harness no habla con MLflow. Así la instalación limpia y la prueba de humo funcionan sin él.

### 4.3 Corridas: el harness evalúa y MLflow muestra

**Antes de empezar**, el harness crea un run en `evaluacion-desarrollo` por la API REST de MLflow, con el cliente HTTP que ya usa. No hay dependencia nueva. Si `service.version` termina en `-dirty`, no crea el run: la corrida se ejecuta igual, pero no entra en el historial.

**Parámetros del run:**
- `service.version`;
- modelo y versión del SDK `anthropic`;
- `secopilot.prompts.sha256`;
- el `gen_ai.prompt.version` de cada prompt;
- SHA-256 de `umbrales.yaml` y de `precios.yaml`;
- id de la corrida.

**Métricas del run:**
- las de calidad que calcula el harness;
- duración, tokens y coste totales;
- el valor de cada regla de alerta (§4.5).

**Consumo.** Los totales salen de dos endpoints nuevos, con la misma respuesta:
- `GET /api/v1/postulaciones/{p}/consumo`, del perfil empresa, que devuelve el consumo de la última `version_analisis`;
- `GET /api/v1/licitaciones/{l}/consumo`, del perfil administración, que devuelve el consumo de la extracción y la validación.

Cada uno filtra por el `owner_id` de la sesión, como cualquier consulta del producto **[Hecho]**. El harness ya inicia sesión con una cuenta de cada perfil **[Hecho]**. Los dos devuelven:
- `llamadas`: filas de `llamadas_modelo`;
- `llamadas_con_reintento`: las que tienen reintentos;
- `p95_duracion_s`;
- `tokens_entrada`, `tokens_salida`, `tokens_cache_lectura` y `tokens_cache_escritura`;
- `coste_usd`;
- `trabajos_fallidos`;
- `requisitos_no_analizados`, que siempre es 0 en una licitación.

El id de la corrida es un campo nuevo de la licitación y de la postulación.

**Enlace con el manifiesto.** El manifiesto guarda el `run_id`, vacío si no hay run. Al terminar, el run guarda el SHA-256 del manifiesto como parámetro. El manifiesto no se sube a MLflow: es la evidencia reproducible y vive con la corrida. Las etiquetas del run las pone el harness, y ninguna lleva el usuario del sistema ni rutas locales.

### 4.4 Prompts

| Modo | Resultado |
|---|---|
| A. La aplicación carga los prompts del registro de MLflow, que enlaza la traza con la versión **[Doc]** | Descartado: el registro pasaría a ser la fuente en ejecución, la API y el worker dependerían de MLflow, y las versiones serían números de cada máquina |
| B. La aplicación lee `prompts/` de git y la traza lleva nombre, versión y huella | **Elegido** |
| C. Como B, más una sincronización de git al registro | Descartado: el enlace entre traza y versión no funciona por OTLP **[Doc]**, los números del registro cambian entre máquinas y los runs ya llevan las versiones |

**Valores:**
- `gen_ai.prompt.name`: ruta del archivo dentro de `prompts/`, sin extensión.
- `gen_ai.prompt.version`: los 12 primeros caracteres hexadecimales del SHA-256 del archivo. No hay versión manual.
- `secopilot.prompts.sha256`: SHA-256 de las líneas `ruta_relativa\0sha256(archivo)\n`, ordenadas por ruta, de todos los archivos de `prompts/` con finales de línea LF. Una sola función en `contrato` la calcula para la API, el worker, el harness y el manifiesto.

**Comparar versiones** es comparar runs de `evaluacion-desarrollo` por esos parámetros.

### 4.5 Alertas

- **Qué son:** reglas en la sección `alertas` de `umbrales.yaml`.
- **Quién y cuándo:** el harness las evalúa al terminar cada corrida, con el consumo de cada licitación y de cada análisis. La regla de no analizados solo se aplica a los análisis.
- **Dónde se ven:**
  - cada regla deja una métrica en el run, si lo hay;
  - si se dispara, una línea `WARNING` en el informe de la corrida. En `evaluacion-prueba`, que no tiene run, solo queda esa línea.
- No hay proceso aparte, canal externo ni acceso global a datos.

| Regla | Se dispara si | Umbral inicial |
|---|---|---|
| Reintentos | `llamadas_con_reintento / llamadas` de una licitación o un análisis supera el umbral | 10 % **[Sup]** |
| Latencia | el p95 de la duración de las llamadas de una licitación o un análisis supera el umbral | 60 s, la mitad del timeout de 120 s **[Hecho]** |
| Coste | el coste de un análisis supera el doble de `coste_referencia_usd` | `coste_referencia_usd` en `umbrales.yaml`: una persona anota la mediana de `coste_usd` por análisis de la primera corrida de desarrollo. Mientras esté vacío, la regla está inactiva |
| Trabajos fallidos | una licitación o un análisis tiene algún trabajo fallido | 0 |
| No analizados | un análisis tiene algún requisito «No analizado» | 0 |

**Límite aceptado:** fuera de las corridas no hay alertas. El uso en `desarrollo` y `demo` se observa en las trazas y en `llamadas_modelo`.

### 4.6 Dependencias nuevas

Cada una se propone con su versión exacta y espera aprobación:

| Paquete | Versión | Uso |
|---|---|---|
| `opentelemetry-sdk`, `opentelemetry-api` | 1.46.1 **[Doc]** | spans propios y propagación W3C |
| `opentelemetry-exporter-otlp-proto-http` | 1.46.1 **[Doc]** | exportación a MLflow, que no acepta gRPC **[Doc]** |
| `opentelemetry-instrumentation-fastapi` | 0.67b1 **[Doc]** | span SERVER por petición |

**Salen:** `openinference-instrumentation-anthropic` y Phoenix.

**No entran:**
- el cliente `mlflow`: basta la API REST;
- OpenLLMetry y la instrumentación GenAI oficial de Anthropic: el span es propio;
- las instrumentaciones de SQLAlchemy, httpx y threading;
- las métricas OTel.

## 5. Opciones consideradas

### 5.1 Plataformas integradas

**Criterios**, en orden:
- **C1 privacidad:** datos en local y telemetría que se puede apagar.
- **C2 memoria:** dentro de 6 GB y de 2 a 4 núcleos, en arm64.
- **C3 licencia OSI.**
- **C4 integración:** trazas, runs comparables, registro de prompts y alertas.

En la práctica, deciden C2 y C3.

| | MLflow 3.18.1 | OpenLIT 2.2.0 | Langfuse 4.97.0 | Phoenix 22.3.0 |
|---|---|---|---|---|
| C3 licencia | Apache-2.0 **[Doc]** | Apache-2.0; Enterprise aparte **[Doc]** | MIT salvo `ee/` **[Doc]** | ELv2, **no OSI** **[Doc]** |
| C2 servicios | servidor y SQLite | `openlit`, ClickHouse y NATS **[Doc]** | web, worker, ClickHouse, Redis, PostgreSQL, MinIO y AI Gateway **[Doc]** | un proceso con SQLite o PostgreSQL **[Doc]** |
| C2 memoria publicada | ninguna | ninguna | **mínimos de unos 26 GiB y 11 núcleos; ClickHouse solo, 8 GiB** **[Doc]** | ninguna |
| C2 arm64 | sí **[Doc]** | no encontrado | sí, salvo MinIO, sin confirmar **[Doc]** | no encontrado |
| C4 trazas OTLP | sí, HTTP **[Doc]** | sí **[Doc]** | sí, HTTP **[Doc]** | sí **[Doc]** |
| C4 runs comparables | sí **[Doc]** | sin confirmar | sí **[Doc]** | sí **[Doc]** |
| C4 registro de prompts | sí **[Doc]** | sí **[Doc]** | sí **[Doc]** | sí **[Doc]** |
| C4 alertas en la edición libre | **no** **[Doc]** | sí, solo en la interfaz **[Doc]** | sí desde la v4, por webhook, Slack, PagerDuty o GitHub **[Doc]**. No figuran entre las funciones de pago, pero la documentación no dice de forma explícita que sean libres **[Sup]** | no documentadas |
| C4 puntuación | 3 de 4 | 3 de 4, con runs sin confirmar | 4 de 4 | 3 de 4 |
| C1 telemetría | se apaga **[Doc]** | variable en el Compose, efecto sin confirmar **[Doc]** | se apaga; la comprobación de versiones, no **[Doc]** | se apaga **[Doc]** |
| Retención | no documentada | sin confirmar | de pago **[Doc]** | sin confirmar |

**Resultado:**
- **Langfuse** queda fuera por C2: su mínimo oficial cuadruplica el presupuesto.
- **Phoenix** queda fuera por C3.
- **OpenLIT y MLflow empatan en C4**, y ninguno publica su memoria. Gana MLflow porque no lleva ClickHouse ni NATS: tiene menos servicios que medir y mantener y es el único con arm64 confirmado.
- **La alerta que le falta a MLflow** se cubre con cinco reglas en el harness (§4.5).

### 5.2 Otras plataformas, descartadas

| Plataforma | Por qué no |
|---|---|
| Opik 2.4.18 (Apache-2.0) | Ocho servicios. Pide 4 vCPU y 8 GB, más ClickHouse con 2 núcleos y 8 GiB como mínimo **[Doc]** |
| LangWatch 3.35.0 (Apache-2.0 y `enterprise/`) | ClickHouse, PostgreSQL, Redis y almacén de objetos. Su perfil de desarrollo pide unos 2,8 CPU y 6,9 Gi **[Doc]** |
| Laminar 0.3.5 (Apache-2.0) | PostgreSQL, ClickHouse y Quickwit. Alertas de pago **[Doc]** |
| Helicone, Lunary, Agenta, Evidently | En mantenimiento, sin repositorio verificable, cambiaron de producto, o sin trazado `gen_ai.*` confirmado **[Doc]** |

### 5.3 Otros enfoques

| Enfoque | Valoración |
|---|---|
| **MLflow solo para runs**, sin ingesta de trazas | Cumple R1 a R4, E2 y E3 con menos piezas, pero pierde la vista de latencia por span que pide E1. Es la **primera reserva** (§7) |
| Grafana leyendo MariaDB | Un contenedor AGPL, con alertas nativas y paneles sobre `llamadas_modelo`. No tiene trazas ni runs comparables, así que incumple E1. **Segunda reserva** |
| OpenTelemetry Collector | No aporta nada con un solo destino. No entra |

## 6. Supuestos por comprobar

Antes de implementar, en local y con datos sintéticos. La carga de prueba es un generador que emite los spans de la valoración de un proceso de 350 requisitos, con `ClienteReproductor`.

| # | Supuesto | Si falla |
|---|---|---|
| S1 | El pico de MLflow en `docker stats` con esa carga queda por debajo del 80 % de `mem_limit` (1,6 GB) y sin OOM-kill | Subir `mem_limit` a 4g y después a 6g. Por encima de 6g, primera reserva (§5.3) |
| S2 | No aparece ningún `database is locked` en el log de MLflow ni ningún lote rechazado por el exportador | Añadir un contenedor PostgreSQL para MLflow, dentro de los 6 GB |
| S3 | MLflow muestra el modelo y los tokens, también los de caché, a partir de los `gen_ai.*` del span `llamada modelo`, sin totales negativos | Los tokens se consultan en los atributos y en `llamadas_modelo`. La decisión no cambia |
| S4 | `session.id` agrupa los trabajos de una postulación o de una licitación | Se filtra por `secopilot.postulacion.id` o `secopilot.licitacion.id`. La decisión no cambia |
| S5 | La ingesta acepta `x-mlflow-experiment-id: 0` | Crear un experimento `trazas` y usar su id |
| S6 | El harness crea runs y registra parámetros y métricas por REST | Proponer el cliente `mlflow` en el mismo grupo de dependencias que el harness |
| S7 | La imagen arranca en el Mac con `--workers 1` **[Sup]** | Si la imagen no arranca, fijar otra versión estable con arm64. Si la opción no existe, usar la que fije un solo proceso de servidor según la ayuda de `mlflow server` |

**Funciones inmaduras de las que depende la decisión:**
- `opentelemetry-instrumentation-fastapi` es 0.67b1, en beta;
- los atributos `gen_ai.*` están en estado Development **[Doc]**.

Las dos se fijan por versión, y una subida se revisa contra la §3.

## 7. Consecuencias

**A favor:**
- Una interfaz para trazas, sesiones por postulación y por licitación, y corridas comparables.
- Un contenedor, apagado por defecto.
- Una sola dependencia nueva de peso, OpenTelemetry.
- Cambiar de plataforma es cambiar el endpoint OTLP y las llamadas REST del harness.
- Si se pierde MLflow, no se pierde nada que el producto necesite: R1 sigue en `llamadas_modelo` y R2 en el manifiesto.

**En contra:**
- Las alertas solo existen en las corridas.
- El historial de runs solo vale en la máquina de referencia.
- El enlace entre trazas y versiones de prompt es por atributo, no nativo.
- Hay que alinear con este ADR la descripción del stack del backend: salen Phoenix y OpenInference, y entran MLflow, el span propio de `ClienteModelo`, el endpoint de consumo y los valores nuevos de `SECOPILOT_ENTORNO`.

**Revocación:**
- Si la columna «Si falla» de S1 o S2 no basta dentro de 6 GB, se pasa a la primera reserva y después a la segunda (§5.3).
- Si el equipo acepta superar 6 GB, se reevalúa Langfuse.
- Si acepta licencias no OSI, se reevalúa Phoenix.

**Orden de recorte si falta tiempo:**
1. reglas de alerta;
2. ingesta de trazas, con lo que se pasa a la primera reserva;
3. runs en MLflow.

## 8. Acciones

| # | Acción | Horas **[Sup]** |
|---|---|---|
| 1 | Aprobar el ADR y alinear la descripción del stack del backend | 1 |
| 2 | Proponer las dependencias de la §4.6 y esperar aprobación | 0,5 |
| 3 | Servicio MLflow en el perfil `observabilidad` de Compose (§4.1) y variables de la §4.2 | 1,5 |
| 4 | Comprobar S1 a S7 con el generador de carga y anotar aquí los resultados | 3 |
| 5 | TracerProvider, exportador con filtro, propagación del `traceparent` por la fila, spans y eventos de la §3, y huellas de la §4.4 | 5 |
| 6 | Endpoints de consumo, campo de corrida en la licitación y la postulación, y run, parámetros, métricas y reglas en el harness | 4 |
| 7 | Pruebas: árbol de spans con exportador en memoria; ningún texto de un documento `SINT-` en atributos, eventos ni estados, ni en una petición a la API que falla; SDK construido con `open_telemetry=False`; reglas de alerta con datos sintéticos justo por debajo y por encima de cada umbral. La prueba quita `OTEL_SDK_DISABLED` y comprueba que hay spans | 3 |
| | **Total** | **18** |

## 9. Referencias

1. SDK `anthropic`, OpenTelemetry nativo en beta y `open_telemetry=False`: https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk · https://platform.claude.com/docs/en/api/opentelemetry/spans · https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/CHANGELOG.md
2. Convenciones GenAI, en estado Development: https://github.com/open-telemetry/semantic-conventions-genai · mensajería y links: https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/
3. Versiones en PyPI: https://pypi.org/project/opentelemetry-sdk/ · https://pypi.org/project/opentelemetry-exporter-otlp-proto-http/ · https://pypi.org/project/opentelemetry-instrumentation-fastapi/
4. MLflow, versiones, licencia e imagen: https://github.com/mlflow/mlflow/releases · https://github.com/mlflow/mlflow · https://github.com/mlflow/mlflow/pkgs/container/mlflow
5. MLflow, despliegue y backend: https://mlflow.org/docs/latest/self-hosting/ · https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/ · telemetría: https://mlflow.org/docs/latest/community/usage-tracking/
6. MLflow, ingesta OTLP, mapeo de `gen_ai.*` y sesiones: https://mlflow.org/docs/latest/genai/tracing/opentelemetry/ingest/ · https://www.mlflow.org/docs/latest/genai/tracing/opentelemetry/attribute-mapping/ · https://mlflow.org/docs/latest/genai/tracing/track-users-sessions/
7. MLflow, coste con el extra `genai`: https://mlflow.org/docs/latest/genai/tracing/token-usage-cost/ · runs: https://mlflow.org/docs/latest/ml/tracking/tracking-api/
8. MLflow, registro de prompts y enlace: https://mlflow.org/docs/latest/genai/prompt-registry/use-prompts-in-apps/ · https://github.com/mlflow/mlflow/issues/23888 · sin alertas: https://github.com/mlflow/mlflow/issues/23958
9. OpenLIT: https://docs.openlit.io/latest/openlit/installation · https://docs.openlit.io/latest/openlit/alerts.md · https://docs.openlit.io/latest/openlit/enterprise.md
10. Langfuse: https://langfuse.com/self-hosting/deployment/docker-compose · https://langfuse.com/self-hosting/configuration/scaling · https://langfuse.com/pricing-self-host · https://langfuse.com/docs/observability/features/alerts · https://langfuse.com/self-hosting/security/telemetry · https://github.com/langfuse/langfuse/blob/main/LICENSE
11. Phoenix: https://raw.githubusercontent.com/Arize-ai/phoenix/main/LICENSE · https://arize.com/docs/phoenix/self-hosting
12. Opik: https://www.comet.com/docs/opik/self-host/local_deployment.md · LangWatch: https://langwatch.ai/docs/self-hosting/overview · Laminar: https://laminar.sh/docs/hosting-options.md · Helicone: https://mintlify.com/blog/mintlify-acquires-helicone
