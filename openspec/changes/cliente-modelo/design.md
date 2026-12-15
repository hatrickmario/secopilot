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
