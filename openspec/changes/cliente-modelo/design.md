# Design: cliente-modelo

## Context

ADR-008 §3.11 fija la interfaz y las cuatro implementaciones; §3.7 fija los reintentos por capa. El objetivo
`make grabar` ya existe en el `Makefile` (PR de planning, decisión P2). Diseño común en `backlog/sprints/S1-plan.md` §4.

## Public interface

- `secopilot.ia.modelo.PeticionModelo` (Pydantic): `prompt_id: str`, `version_prompt: str`, `sistema: str`,
  `mensajes: list[Mensaje]`, `esquema: dict` (JSON Schema), `parametros: dict` (`max_tokens`, `temperature`).
- `secopilot.ia.modelo.RespuestaModelo`: `datos: dict` (ya validado contra `esquema`), `modelo: str`,
  `version_prompt: str`, `tokens_entrada: int`, `tokens_salida: int`, `duracion_s: float`, `reintentos: int`.
- `secopilot.ia.modelo.FalloModelo(Exception)`: `causa: str` (`json_invalido`, `esquema_incumplido`,
  `grabacion_faltante`, `api`), `prompt_id`, `huella`.
- `class ClienteModelo(Protocol): def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo`.
- `huella_peticion(peticion) -> str`: SHA-256 del JSON canónico (claves ordenadas, sin espacios) de la petición.
- `ClienteReproductor(directorio: Path)`: lee `<directorio>/<prompt_id>/<huella>.json`. Sin grabación: `FalloModelo`
  con `causa="grabacion_faltante"`, el `prompt_id` y la huella, sin abrir conexiones.
- `ClienteSimulado(respuestas: list[str | dict])`: devuelve en orden las respuestas dadas, como texto crudo.
- `ClienteGrabador(real: ClienteModelo, directorio: Path)`: escribe `{peticion, respuesta, fecha, version_sdk}`; nunca
  cabeceras.
- `crear_cliente_modelo(config) -> ClienteModelo` según `SECOPILOT_CLIENTE_MODELO` (`anthropic`, `grabar`,
  `reproducir`, `simulado`).
- `secopilot.ia.umbrales.cargar_umbrales() -> Umbrales` lee `prompts/umbrales.yaml` con `yaml.safe_load`.

## Decisions

- Las pruebas usan un prompt y un esquema de ejemplo y un directorio temporal para el reproductor: este issue no
  escribe en `backend/tests/grabaciones/` (ruta protegida). La prueba «ninguna grabación con cabeceras ni claves»
  recorre ese directorio, que hoy solo tiene `README.md` y crece con S1-06.
- El reintento por JSON inválido o esquema incumplido es de este cliente (1 reintento, 2 respuestas). Los
  reintentos de red los hace el SDK (`max_retries=2`).
- `ClienteAnthropic` usa `open_telemetry=False` y crea su propio span sin texto (ADR-008 §3.16).

## Respuestas de la lectura en frío (DoR, 15-dic)

Mandan sobre lo que diga arriba en este archivo.

1. **Esquema sin `jsonschema`.** `PeticionModelo.esquema` es un `type[pydantic.BaseModel]`. Se envía al modelo
   `esquema.model_json_schema()` y se valida con `esquema.model_validate_json(texto)`. `RespuestaModelo.datos` es
   `instancia.model_dump(mode="json")`. No entra ninguna dependencia nueva.
2. **Huella.** `PeticionModelo` lleva `modelo: str` (por defecto `Config.modelo`, `claude-haiku-5-5`).
   `huella_peticion(p)` = SHA-256 del JSON canónico (`sort_keys=True`, `separators=(",", ":")`,
   `ensure_ascii=False`) de `{modelo, prompt_id, prompt_version, sistema, mensajes, esquema: model_json_schema(),
   parametros}`. Cambiar de modelo invalida las grabaciones, a propósito.
3. **Grabación.** `<dir>/<prompt_id>/<huella>.json` =
   `{"peticion": {…lo de la huella…}, "respuestas": [Cruda, …], "fecha": ISO-8601 UTC, "version_sdk": str}`, con
   `Cruda = {"texto", "modelo", "tokens_entrada", "tokens_salida", "tokens_cache_lectura", "tokens_cache_creacion",
   "duracion_s", "reintentos_http"}`. `respuestas` tiene 1 o 2 elementos (el reintento por JSON inválido); el
   reproductor las devuelve en orden.
4. **Capas.** Dos niveles:
   - *Clientes crudos* (`ClienteAnthropic`, `ClienteGrabador`, `ClienteReproductor`, `ClienteSimulado`): devuelven
     una `Cruda`. `ClienteSimulado(respuestas, *, retardo_s=0.0, modelo="claude-haiku-5-5", tokens=(100, 50))`;
     sin respuestas pendientes lanza `FalloModelo(causa="simulado_agotado")`.
   - *`ClienteValidado(crudo, *, concurrencia_max, precios)`*: semáforo, validación, 1 reintento, coste y span
     `llamada modelo`. `crear_cliente_modelo(config)` siempre devuelve un `ClienteValidado`. Es lo que implementa el
     `Protocol` `ClienteModelo` que usan las demás historias.
   - La prueba de concurrencia usa `ClienteValidado(ClienteSimulado([...], retardo_s=0.05), concurrencia_max=2, …)`.
5. **`prompts/umbrales.yaml` (lo crea esta historia, con estas claves y ninguna más)** y el modelo Pydantic
   `Umbrales` (`extra="forbid"`):
   `TRABAJOS_CONCURRENTES: 4`, `MODELO_CONCURRENCIA_MAX: 4`, `OCR_CONCURRENCIA_MAX: 1`, `intentos_max: 2`,
   `modelo_timeout_s: 120`, `latido_intervalo_s: 15`, `latido_vencimiento_s: 120`, `sesion_inactividad_h: 8`,
   `sesion_maxima_h: 24`, `subida_max_archivo_mb: 100`, `subida_max_peticion_mb: 500`, `formatos_admitidos: [pdf]`,
   `zip_entradas_max: 1000`, `zip_anidamiento_max: 3`, `zip_descomprimido_max_gb: 2`,
   `zip_razon_compresion_max: 100`.
6. **`prompts/precios.yaml` (ADR-009, también de esta historia).** `{"fecha": "AAAA-MM-DD", "moneda": "USD",
   "modelos": {"<modelo>": {"entrada_mtok", "salida_mtok", "cache_lectura_mtok", "cache_creacion_mtok"}}}`
   (USD por millón de tokens). `ClienteValidado` calcula `coste_usd`; con un modelo sin precio da `null`. El agente
   deja los valores de `claude-haiku-5-5` en `null`: el ingeniero los copia de la página de precios de Anthropic en
   la revisión HITL-4. Las pruebas usan un `precios.yaml` en `tmp_path`.
7. **Grabación de ejemplo.** Manda este design: `tmp_path`, nada en `backend/tests/grabaciones/`. La prueba
   «grabaciones sin secretos» busca `sk-ant-` y las cabeceras `x-api-key` y `authorization`. Hoy no encuentra nada
   que revisar y crece con S1-06.
8. **`secopilot/config.py`** (pydantic-settings, prefijo `SECOPILOT_`): `cliente_modelo: Literal["anthropic",
   "grabar", "reproducir", "simulado"] = "anthropic"`, `modelo = "claude-haiku-5-5"`, `grabaciones_dir: Path =
   "tests/grabaciones"` (relativo a `backend/`), `prompts_dir: Path = "../prompts"`, `commit = "desconocido"`. Las
   demás historias añaden aquí sus campos. `Contenedor.en_memoria()` no lee `Config`.
