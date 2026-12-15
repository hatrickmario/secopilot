"""Cliente del modelo (ADR-008 §3.11): cuatro clientes crudos y `ClienteValidado`, que valida y reintenta."""

import hashlib
import json
import threading
import time
from datetime import UTC, date, datetime
from importlib import metadata
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from anthropic.types import AssistantMessageParam, UserMessageParam
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from secopilot.config import Config
from secopilot.ia.umbrales import cargar_umbrales

MODELO_POR_DEFECTO = "claude-haiku-5-5"


class Mensaje(BaseModel):
    """Un mensaje de la conversación."""

    rol: Literal["user", "assistant"]
    contenido: str


class PeticionModelo(BaseModel):
    """Lo que se pide al modelo. `esquema` es el modelo Pydantic de la salida esperada."""

    modelo: str = MODELO_POR_DEFECTO
    prompt_id: str
    version_prompt: str
    sistema: str
    mensajes: list[Mensaje]
    esquema: type[BaseModel]
    parametros: dict[str, Any]


class RespuestaModelo(BaseModel):
    """Salida ya validada contra el esquema, con los datos de la llamada."""

    datos: dict[str, Any]
    modelo: str
    version_prompt: str
    tokens_entrada: int
    tokens_salida: int
    tokens_cache_lectura: int = 0
    tokens_cache_creacion: int = 0
    duracion_s: float
    reintentos: int
    coste_usd: float | None = None
    reintentos_http: int = 0
    precios_fecha: str | None = None


class Cruda(BaseModel):
    """Respuesta sin validar de un cliente crudo."""

    texto: str
    modelo: str
    tokens_entrada: int
    tokens_salida: int
    tokens_cache_lectura: int = 0
    tokens_cache_creacion: int = 0
    duracion_s: float
    reintentos_http: int = 0


class FalloModelo(Exception):
    """La llamada no produjo una respuesta válida. Nunca hay respuesta por defecto."""

    def __init__(
        self,
        causa: str,
        *,
        prompt_id: str,
        huella: str,
        reintentos: int = 0,
        detalle: str = "",
        tokens_entrada: int = 0,
        tokens_salida: int = 0,
        tokens_cache_lectura: int = 0,
        tokens_cache_creacion: int = 0,
        coste_usd: float | None = None,
        reintentos_http: int = 0,
    ) -> None:
        super().__init__(f"{causa} (prompt {prompt_id}, huella {huella}){': ' + detalle if detalle else ''}")
        self.causa = causa
        self.prompt_id = prompt_id
        self.huella = huella
        self.reintentos = reintentos
        self.tokens_entrada = tokens_entrada
        self.tokens_salida = tokens_salida
        self.tokens_cache_lectura = tokens_cache_lectura
        self.tokens_cache_creacion = tokens_cache_creacion
        self.coste_usd = coste_usd
        self.reintentos_http = reintentos_http


def _contenido_huella(peticion: PeticionModelo) -> dict[str, Any]:
    return {
        "modelo": peticion.modelo,
        "prompt_id": peticion.prompt_id,
        "prompt_version": peticion.version_prompt,
        "sistema": peticion.sistema,
        "mensajes": [m.model_dump(mode="json") for m in peticion.mensajes],
        "esquema": peticion.esquema.model_json_schema(),
        "parametros": peticion.parametros,
    }


def huella_peticion(peticion: PeticionModelo) -> str:
    """SHA-256 del JSON canónico de la petición."""
    canonico = json.dumps(_contenido_huella(peticion), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


class ClienteCrudo(Protocol):
    """Cliente sin validación. `intento` es 0 en la primera llamada y 1 en el reintento."""

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda: ...


class ClienteModelo(Protocol):
    """Lo que usan las etapas: devuelve datos validados o lanza `FalloModelo`."""

    def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo: ...


class ClienteSimulado:
    """Devuelve en orden las respuestas dadas, como texto crudo."""

    def __init__(
        self,
        respuestas: list[str | dict[str, Any]],
        *,
        retardo_s: float = 0.0,
        modelo: str = MODELO_POR_DEFECTO,
        tokens: tuple[int, int] = (100, 50),
    ) -> None:
        self._pendientes = list(respuestas)
        self._retardo_s = retardo_s
        self._modelo = modelo
        self._tokens = tokens
        self._cerrojo = threading.Lock()

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        if self._retardo_s > 0:
            time.sleep(self._retardo_s)
        with self._cerrojo:
            if not self._pendientes:
                raise FalloModelo(
                    "simulado_agotado",
                    prompt_id=peticion.prompt_id,
                    huella=huella_peticion(peticion),
                    reintentos=intento,
                )
            respuesta = self._pendientes.pop(0)
        texto = respuesta if isinstance(respuesta, str) else json.dumps(respuesta)
        return Cruda(
            texto=texto,
            modelo=self._modelo,
            tokens_entrada=self._tokens[0],
            tokens_salida=self._tokens[1],
            duracion_s=self._retardo_s,
        )


class ClienteReproductor:
    """Responde desde `<directorio>/<prompt_id>/<huella>.json`. Nunca abre conexiones."""

    def __init__(self, directorio: Path) -> None:
        self._directorio = directorio

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        huella = huella_peticion(peticion)
        ruta = self._directorio / peticion.prompt_id / f"{huella}.json"
        if not ruta.is_file():
            raise FalloModelo("grabacion_faltante", prompt_id=peticion.prompt_id, huella=huella, reintentos=intento)
        crudas = json.loads(ruta.read_text(encoding="utf-8"))["respuestas"]
        if intento >= len(crudas):
            raise FalloModelo(
                "grabacion_faltante",
                prompt_id=peticion.prompt_id,
                huella=huella,
                reintentos=intento,
                detalle=f"la grabación solo tiene {len(crudas)} respuesta(s)",
            )
        return Cruda.model_validate(crudas[intento])


class ClienteGrabador:
    """Delega en un cliente real y guarda petición y respuestas. Nunca guarda cabeceras ni claves."""

    def __init__(self, real: ClienteCrudo, directorio: Path) -> None:
        self._real = real
        self._directorio = directorio
        self._acumuladas: dict[str, list[Cruda]] = {}
        self._cerrojo = threading.Lock()

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        cruda = self._real.completar(peticion, intento)
        huella = huella_peticion(peticion)
        with self._cerrojo:
            lista = [] if intento == 0 else self._acumuladas.get(huella, [])
            lista.append(cruda)
            self._acumuladas[huella] = lista
            ruta = self._directorio / peticion.prompt_id / f"{huella}.json"
            ruta.parent.mkdir(parents=True, exist_ok=True)
            contenido = {
                "peticion": _contenido_huella(peticion),
                "respuestas": [c.model_dump(mode="json") for c in lista],
                "fecha": datetime.now(UTC).isoformat(),
                "version_sdk": _version_sdk(),
            }
            ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")
        return cruda


def _version_sdk() -> str:
    try:
        return metadata.version("anthropic")
    except metadata.PackageNotFoundError:
        return "desconocida"


class ClienteAnthropic:
    """Llama al SDK de Anthropic. Los reintentos de red los hace el SDK (`max_retries=2`)."""

    def __init__(self, *, timeout_s: float, api_key: str | None = None) -> None:
        import anthropic

        self._anthropic = anthropic
        self._cliente = anthropic.Anthropic(api_key=api_key, timeout=timeout_s, max_retries=2, open_telemetry=False)

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        esquema = json.dumps(peticion.esquema.model_json_schema(), ensure_ascii=False)
        sistema = f"{peticion.sistema}\n\nResponde solo con un objeto JSON que cumpla este esquema:\n{esquema}"
        inicio = time.monotonic()
        try:
            respuesta = self._cliente.messages.create(
                model=peticion.modelo,
                system=sistema,
                messages=[_mensaje_sdk(m) for m in peticion.mensajes],
                max_tokens=int(peticion.parametros.get("max_tokens", 4096)),
            )
        except self._anthropic.APIError as error:
            raise FalloModelo(
                "api",
                prompt_id=peticion.prompt_id,
                huella=huella_peticion(peticion),
                reintentos=intento,
                detalle=type(error).__name__,
            ) from error
        texto = "".join(b.text for b in respuesta.content if b.type == "text")
        uso = respuesta.usage
        return Cruda(
            texto=texto,
            modelo=respuesta.model,
            tokens_entrada=uso.input_tokens,
            tokens_salida=uso.output_tokens,
            tokens_cache_lectura=getattr(uso, "cache_read_input_tokens", 0) or 0,
            tokens_cache_creacion=getattr(uso, "cache_creation_input_tokens", 0) or 0,
            duracion_s=time.monotonic() - inicio,
        )


def _mensaje_sdk(mensaje: Mensaje) -> UserMessageParam | AssistantMessageParam:
    if mensaje.rol == "user":
        return {"role": "user", "content": mensaje.contenido}
    return {"role": "assistant", "content": mensaje.contenido}


def _coste(cruda: Cruda, precios: dict[str, Any]) -> float | None:
    precio = precios.get(cruda.modelo)
    if not precio:
        return None
    partes = (
        (cruda.tokens_entrada, precio.get("entrada_mtok")),
        (cruda.tokens_salida, precio.get("salida_mtok")),
        (cruda.tokens_cache_lectura, precio.get("cache_lectura_mtok")),
        (cruda.tokens_cache_creacion, precio.get("cache_creacion_mtok")),
    )
    if any(valor is None for _, valor in partes):
        return None
    return sum(tokens * float(valor) for tokens, valor in partes) / 1_000_000


class ClienteValidado:
    """Semáforo, validación contra el esquema, un reintento, coste y span `llamada modelo`."""

    def __init__(self, crudo: ClienteCrudo, *, concurrencia_max: int, precios: Path) -> None:
        self._crudo = crudo
        self._semaforo = threading.BoundedSemaphore(concurrencia_max)
        contenido: dict[str, Any] = yaml.safe_load(precios.read_text(encoding="utf-8")) or {}
        self._precios: dict[str, Any] = contenido.get("modelos") or {}
        fecha = contenido.get("fecha")
        self.precios_fecha: str | None = (
            None if fecha is None else (fecha.isoformat() if isinstance(fecha, date) else str(fecha))
        )
        self._tracer = trace.get_tracer("secopilot.ia")

    def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo:
        huella = huella_peticion(peticion)
        with self._semaforo, self._tracer.start_as_current_span("llamada modelo") as span:
            span.set_attribute("modelo", peticion.modelo)
            span.set_attribute("prompt_id", peticion.prompt_id)
            span.set_attribute("version_prompt", peticion.version_prompt)
            inicio = time.monotonic()
            causa = "json_invalido"
            consumo = Cruda(texto="", modelo=peticion.modelo, tokens_entrada=0, tokens_salida=0, duracion_s=0.0)
            coste: float | None = 0.0
            for intento in (0, 1):
                try:
                    cruda = self._crudo.completar(peticion, intento)
                except FalloModelo as fallo:
                    span.set_attribute("causa", fallo.causa)
                    raise
                consumo = consumo.model_copy(
                    update={
                        "modelo": cruda.modelo,
                        "tokens_entrada": consumo.tokens_entrada + cruda.tokens_entrada,
                        "tokens_salida": consumo.tokens_salida + cruda.tokens_salida,
                        "tokens_cache_lectura": consumo.tokens_cache_lectura + cruda.tokens_cache_lectura,
                        "tokens_cache_creacion": consumo.tokens_cache_creacion + cruda.tokens_cache_creacion,
                        "reintentos_http": consumo.reintentos_http + cruda.reintentos_http,
                    }
                )
                coste = _coste(consumo, self._precios)
                try:
                    datos = peticion.esquema.model_validate_json(cruda.texto).model_dump(mode="json")
                except ValidationError:
                    causa = "esquema_incumplido" if _es_json(cruda.texto) else "json_invalido"
                    continue
                span.set_attribute("tokens_entrada", consumo.tokens_entrada)
                span.set_attribute("tokens_salida", consumo.tokens_salida)
                span.set_attribute("reintentos", intento)
                return RespuestaModelo(
                    datos=datos,
                    modelo=cruda.modelo,
                    version_prompt=peticion.version_prompt,
                    tokens_entrada=consumo.tokens_entrada,
                    tokens_salida=consumo.tokens_salida,
                    tokens_cache_lectura=consumo.tokens_cache_lectura,
                    tokens_cache_creacion=consumo.tokens_cache_creacion,
                    duracion_s=time.monotonic() - inicio,
                    reintentos=intento,
                    coste_usd=coste,
                    reintentos_http=consumo.reintentos_http,
                    precios_fecha=self.precios_fecha,
                )
            span.set_attribute("causa", causa)
            raise FalloModelo(
                causa,
                prompt_id=peticion.prompt_id,
                huella=huella,
                reintentos=1,
                tokens_entrada=consumo.tokens_entrada,
                tokens_salida=consumo.tokens_salida,
                tokens_cache_lectura=consumo.tokens_cache_lectura,
                tokens_cache_creacion=consumo.tokens_cache_creacion,
                coste_usd=coste,
                reintentos_http=consumo.reintentos_http,
            )


def _es_json(texto: str) -> bool:
    try:
        json.loads(texto)
    except ValueError:
        return False
    return True


def crear_cliente_modelo(config: Config) -> ClienteValidado:
    """Elige el cliente crudo según `SECOPILOT_CLIENTE_MODELO` y lo envuelve en `ClienteValidado`."""
    umbrales = cargar_umbrales()
    base = config.prompts_dir if config.prompts_dir.is_absolute() else Path.cwd() / config.prompts_dir
    crudo: ClienteCrudo
    match config.cliente_modelo:
        case "anthropic":
            crudo = ClienteAnthropic(timeout_s=umbrales.modelo_timeout_s)
        case "grabar":
            crudo = ClienteGrabador(ClienteAnthropic(timeout_s=umbrales.modelo_timeout_s), config.grabaciones_dir)
        case "reproducir":
            crudo = ClienteReproductor(config.grabaciones_dir)
        case "simulado":
            crudo = ClienteSimulado([])
    return ClienteValidado(crudo, concurrencia_max=umbrales.MODELO_CONCURRENCIA_MAX, precios=base / "precios.yaml")
