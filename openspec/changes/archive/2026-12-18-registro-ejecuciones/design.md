# Design: registro-ejecuciones

## Context

ADR-008 §3.10 (`llamadas_modelo`), §3.12 (qué guarda cada análisis) y §3.16 (trazas); ADR-009 §3 (modelo de
trazas). El cliente del modelo ya devuelve los datos de cada llamada (`cliente-modelo`).

## Public interface

- Una ejecución nace cuando se encola el primer trabajo de un ámbito con una versión nueva (`version_extraccion` o
  `version_analisis`) y termina cuando ninguno de sus trabajos queda `pendiente` ni `en_curso`.
- `GET /api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}` (administración) → `Ejecucion`:
  `{"id", "commit", "modelos": [str], "prompts": {prompt_id: version}, "hash_prompts", "parametros": {},
  "inicio", "fin", "duracion_s", "etapas": [{"etapa", "elementos", "duracion_s", "reintentos", "fallidos"}],
  "tokens_entrada", "tokens_salida", "coste_usd", "precios_fecha"}`.
- `GET /api/v1/licitaciones/{licitacion_id}` añade el campo opcional `ultima_ejecucion_id`.
- Atributos de traza: span raíz `trabajo {etapa}` con link al `traceparent` de la fila, `session.id` = id del ámbito y
  `secopilot.ambito`, `secopilot.etapa`, `secopilot.trabajo_id`, `secopilot.owner_id`. Ningún atributo con texto.

## Decisions

- El coste se calcula con los precios de la configuración (`PRECIOS_MODELO`, `PRECIOS_FECHA`). No van en `prompts/umbrales.yaml` para no tocar `ai_sensitive_paths` (HITL-4) en una historia sin IA.
- La traza a MLflow solo se comprueba en `make humo-observabilidad` (G6); las pruebas corren con
  `OTEL_SDK_DISABLED=true` y comprueban los spans con el exportador en memoria del SDK.
- `GET /api/v1/licitaciones/{licitacion_id}` lo crea S1-03, así que esta historia va después de S1-03 en el lote.

## Respuestas de la lectura en frío (DoR, 15-dic)

1. **Manda ADR-009 §3.** Los atributos de los spans son los suyos: `secopilot.licitacion.id`,
   `secopilot.postulacion.id`, `secopilot.trabajo.id`, `secopilot.trabajo.etapa`, `secopilot.trabajo.intento`,
   `secopilot.owner.id`, `secopilot.propietario.tipo`, `secopilot.prompts.sha256` y `session.id`. Esta respuesta
   sustituye a la lista de arriba.
2. **Precios (manda ADR-009).** El coste lo calcula `ClienteValidado` con `prompts/precios.yaml`, que crea S1-16
   (`cliente-modelo`, respuestas 4 y 6). Se retira de este change `PRECIOS_MODELO` y `PRECIOS_FECHA` en
   `secopilot.config`. Esta historia no toca `ia/**` ni `prompts/**`.
3. **Quién escribe `llamadas_modelo`.** El worker da a cada trabajo `Contexto.modelo`, un `ClienteRegistrado`
   (`secopilot.trabajos`) que envuelve `contenedor.cliente_modelo` e inserta una fila por llamada.
   - Columnas de `llamadas_modelo`: `id`, `ejecucion_id`, `trabajo_id`, `prompt_id`, `prompt_version`, `modelo`,
     `tokens_entrada`, `tokens_salida`, `tokens_cache_lectura`, `tokens_cache_creacion`, `coste_usd` (nulo si no
     hay precio), `duracion_s`, `reintentos_http`, `creada_en`.
   - Columnas de `ejecuciones` (migración `0004`): `id`, `tipo_propietario`, `owner_id`, `ambito`, `ambito_id`,
     `version_ambito`, `commit`, `hash_prompts`, `hash_umbrales`, `hash_precios`, `precios_fecha`, `parametros`,
     `iniciada_en`. No hay `terminada_en`: el fin y la duración se calculan al leer desde los trabajos (decisión de
     Gate 2 de #58, para evitar carreras). Propietario obligatorio, como en toda tabla de producto (ADR-008 §3.4); las
     de administración usan `OWNER_ADMINISTRACION` (MJ, #58).
   - `reintentos_http` es 0 con el cliente real y se documenta como «no medido» (MJ, #58).
   - `modelos`, `prompts` y `parametros` se agregan desde `llamadas_modelo` al leer.
4. **Tokens en las pruebas.** `ClienteSimulado` ya da `modelo` y tokens (S1-16, respuesta 4). La prueba usa un
   `precios.yaml` en `tmp_path`.
5. **De dónde sale cada dato.**
   - `commit`: `Config.commit` (`SECOPILOT_COMMIT`); en las pruebas, `"SINT-commit"`.
   - `hash_prompts`: `secopilot.contrato.huella_prompts(dir)`, la función de ADR-009 §4.4. La crea esta historia.
   - La ejecución se abre al encolar el primer trabajo de `(ambito, ambito_id, version_ambito)` y termina
     (`terminada_en`) cuando no queda ninguno `pendiente` ni `en_curso`.
6. **Prueba de trazas.** Usa un `TracerProvider` propio con `InMemorySpanExporter`, inyectado en el `Contenedor`
   (`tracer_provider`), y `monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)`. El escenario «Atributos sin
   texto» pasa un texto `SINT-` a una etapa de prueba registrada solo en esa prueba.
7. **G6 lo lanza un ingeniero:** `make humo` y `make humo-observabilidad`. El agente no los ejecuta. La tarea 1.6
   pasa a ser «dejar en el PR los comandos para el ingeniero».
