"""Worker de la cola: `python -m secopilot.trabajos.worker` (ADR-008 §3.7).

Cada trabajo pasa por reclamar, procesar (sin transacción abierta) y cerrar. Un hilo aparte envía el latido.
"""

import logging
import os
import signal
import threading
from collections.abc import Callable, Mapping
from time import monotonic
from uuid import UUID

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter
from opentelemetry.trace import Link, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from secopilot.config import Config
from secopilot.contrato.huellas import huella_prompts
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, Trabajo
from secopilot.ia.modelo import FalloModelo
from secopilot.servicios.contenedor import Contenedor, directorio_de_prompts
from secopilot.servicios.ejecuciones import ejecucion_del_trabajo
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.indexacion import limpiar_si_retirado
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto
from secopilot.trabajos.registro import ClienteRegistrado
from secopilot.trabajos.trazas import crear_proveedor_de_trazas

registro = logging.getLogger(__name__)

ESPERA_SIN_TRABAJO_S = 1.0
# Cada cuánto se reconcilian los documentos sin trabajo. No es un umbral de `prompts/`: no cambia lo que se extrae.
INTERVALO_RECONCILIACION_S = 60.0


class EnCurso:
    """Tokens de los trabajos que este worker está ejecutando, para el latido."""

    def __init__(self) -> None:
        self._bloqueo = threading.Lock()
        self._tokens: set[UUID] = set()

    def agregar(self, token: UUID) -> None:
        with self._bloqueo:
            self._tokens.add(token)

    def quitar(self, token: UUID) -> None:
        with self._bloqueo:
            self._tokens.discard(token)

    def tokens(self) -> set[UUID]:
        with self._bloqueo:
            return set(self._tokens)


def _enlaces(traceparent: str | None) -> list[Link]:
    """Link al `traceparent` guardado al encolar, si es válido (ADR-009 §3.2)."""
    if traceparent is None:
        return []
    contexto = TraceContextTextMapPropagator().extract({"traceparent": traceparent})
    origen = trace.get_current_span(contexto).get_span_context()
    return [Link(origen)] if origen.is_valid else []


def _atributos(contenedor: Contenedor, trabajo: Trabajo) -> dict[str, str | int]:
    """Atributos del span raíz (ADR-009 §3.2): solo identificadores opacos, códigos y recuentos, nunca texto."""
    atributos: dict[str, str | int] = {
        "session.id": str(trabajo.ambito_id),
        "secopilot.propietario.tipo": trabajo.tipo_propietario.value,
        "secopilot.owner.id": str(trabajo.owner_id),
        "secopilot.trabajo.id": str(trabajo.id),
        "secopilot.trabajo.etapa": trabajo.etapa.value,
        "secopilot.trabajo.intento": trabajo.intentos,
        "secopilot.prompts.sha256": contenedor.huella_prompts,
    }
    if trabajo.ambito is Ambito.licitacion:
        atributos["secopilot.licitacion.id"] = str(trabajo.ambito_id)
    if trabajo.ambito is Ambito.postulacion:
        atributos["secopilot.postulacion.id"] = str(trabajo.ambito_id)
        atributos["secopilot.analisis.version"] = trabajo.version_ambito
    return atributos


Corrida = tuple[EstadoTrabajo, str | None, tuple[str, str] | None, ResultadoEtapa | None]


def _correr(contenedor: Contenedor, trabajo: Trabajo) -> Corrida:
    """Busca la ejecución y corre la función de la etapa.

    Devuelve el estado, la causa del trabajo, si falló (clase, causa) para el span y el resultado de la etapa. Todo lo
    que lanza, también encontrar la ejecución, se trata como un error del trabajo: nunca deja el trabajo `en_curso`
    sin cerrar. `EtapaFallida` es un fallo de datos: `fallido` con su causa, sin reintento.
    """
    try:
        ejecucion_id = ejecucion_del_trabajo(contenedor, trabajo)
        modelo = ClienteRegistrado(
            contenedor.cliente_modelo, contenedor.ejecuciones, ejecucion_id, trabajo.id, contenedor.reloj
        )
        contexto = Contexto(contenedor, trabajo, contenedor.tracer, modelo, ejecucion_id)
        resultado = contenedor.etapas.funcion(trabajo.etapa)(contexto, trabajo)
    except EtapaFallida as fallo:
        return EstadoTrabajo.fallido, fallo.causa, (type(fallo).__name__, fallo.causa), None
    except FalloModelo as fallo:
        causa = f"modelo:{fallo.causa}"
        return EstadoTrabajo.fallido, causa, (type(fallo).__name__, causa), None
    except Exception as error:
        causa = f"infraestructura:{type(error).__name__}"
        if trabajo.intentos < contenedor.umbrales.intentos_max:
            return EstadoTrabajo.pendiente, None, (type(error).__name__, causa), None
        return EstadoTrabajo.fallido, causa, (type(error).__name__, causa), None
    # Solo un `ResultadoEtapa` se escribe; lo que devuelva otra función (antes devolvían `None`) no cuenta.
    return EstadoTrabajo.hecho, None, None, resultado if isinstance(resultado, ResultadoEtapa) else None


def _ejecutar(contenedor: Contenedor, trabajo: Trabajo) -> tuple[EstadoTrabajo, str | None, ResultadoEtapa | None]:
    """Corre la etapa dentro del span raíz `trabajo {etapa}` y traduce el resultado.

    La causa nunca lleva el mensaje del error, ni el span: no se usa `record_exception` (ADR-009 §3.3).
    """
    with contenedor.tracer.start_as_current_span(
        f"trabajo {trabajo.etapa.value}",
        context=Context(),  # sin padre: cada ejecución del trabajo es su propia traza
        links=_enlaces(trabajo.traceparent),
        attributes=_atributos(contenedor, trabajo),
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        estado, causa, error, resultado = _correr(contenedor, trabajo)
        if error is not None:
            span.set_attribute("error.type", error[0])
            span.set_status(StatusCode.ERROR, error[1])
    return estado, causa, resultado


def procesar_siguiente(
    contenedor: Contenedor, *, etapas: set[str] | None = None, en_curso: EnCurso | None = None
) -> bool:
    """Reclama y ejecuta un trabajo. `False` si no había ninguno que reclamar."""
    registradas = contenedor.etapas.activas()
    permitidas = registradas if etapas is None else registradas & {Etapa(e) for e in etapas}
    trabajo = cola.reclamar(contenedor, permitidas)
    if trabajo is None:
        return False
    assert trabajo.token_reclamo is not None  # noqa: S101
    if en_curso is not None:
        en_curso.agregar(trabajo.token_reclamo)
    try:
        estado, causa, resultado = _ejecutar(contenedor, trabajo)
        cierre = cola.cerrar(contenedor, trabajo, estado, causa, resultado)
        if cierre is Cierre.perdido:
            registro.warning("trabajo %s reencolado mientras se ejecutaba: resultado descartado", trabajo.id)
        elif isinstance(resultado, ResultadoIndexacion):
            limpiar_si_retirado(
                contenedor, resultado
            )  # el cierre pudo dejarlo `documento_retirado` con puntos escritos
    finally:
        if en_curso is not None:
            en_curso.quitar(trabajo.token_reclamo)
    return True


def drenar(contenedor: Contenedor, *, etapas: set[str] | None = None) -> int:
    """Ejecuta en el mismo hilo los trabajos pendientes hasta vaciar la cola; devuelve cuántas ejecuciones hizo."""
    ejecutados = 0
    while procesar_siguiente(contenedor, etapas=etapas):
        ejecutados += 1
    return ejecutados


def _bucle_trabajo(contenedor: Contenedor, parar: threading.Event, en_curso: EnCurso) -> None:
    while not parar.is_set():
        try:
            if not procesar_siguiente(contenedor, en_curso=en_curso):
                parar.wait(ESPERA_SIN_TRABAJO_S)
        except Exception:
            registro.exception("error del worker; se reintenta")
            parar.wait(ESPERA_SIN_TRABAJO_S)


def _reconciliar(contenedor: Contenedor) -> None:
    try:
        cola.reconciliar_documentos_sin_trabajo(contenedor)
    except Exception:
        registro.exception("error al reconciliar; se reintenta")


def _bucle_latido(contenedor: Contenedor, parar: threading.Event, en_curso: EnCurso) -> None:
    """Late y reencola los vencidos; además reconcilia al arrancar y cada `INTERVALO_RECONCILIACION_S`."""
    intervalo = contenedor.umbrales.latido_intervalo_s
    _reconciliar(contenedor)
    reconciliado = monotonic()
    while not parar.wait(intervalo):
        try:
            contenedor.trabajos.latir(en_curso.tokens())
            cola.reencolar_vencidos(contenedor)
        except Exception:
            registro.exception("error en el latido; se reintenta")
        if monotonic() - reconciliado >= INTERVALO_RECONCILIACION_S:
            _reconciliar(contenedor)
            reconciliado = monotonic()


def ejecutar(contenedor: Contenedor, parar: threading.Event) -> None:
    """Corre `TRABAJOS_CONCURRENTES` hilos de trabajo y el hilo de latido hasta que `parar` se active."""
    en_curso = EnCurso()
    hilos = [
        threading.Thread(target=_bucle_trabajo, args=(contenedor, parar, en_curso), name=f"trabajo-{i}")
        for i in range(contenedor.umbrales.TRABAJOS_CONCURRENTES)
    ]
    hilos.append(threading.Thread(target=_bucle_latido, args=(contenedor, parar, en_curso), name="latido"))
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()


def preparar_worker(
    config: Config | None = None,
    *,
    variables: Mapping[str, str] | None = None,
    crear_exportador: Callable[[], SpanExporter] = OTLPSpanExporter,
) -> tuple[Contenedor, TracerProvider | None]:
    """El contenedor del worker y, si `OTEL_TRACES_EXPORTER=otlp`, el `TracerProvider` que usa para sus spans.

    El recurso lleva `service.version` = `SECOPILOT_COMMIT` y `deployment.environment.name` = `SECOPILOT_ENTORNO`
    (por defecto `desarrollo`), según ADR-009 §3.1 y §4.2.
    """
    config = config or Config()
    entorno = os.environ if variables is None else variables
    proveedor = crear_proveedor_de_trazas(
        version=config.commit,
        entorno=entorno.get("SECOPILOT_ENTORNO", "desarrollo"),
        huella_prompts=huella_prompts(directorio_de_prompts(config)),
        variables=entorno,
        crear_exportador=crear_exportador,
    )
    return Contenedor.desde_config(config, tracer_provider=proveedor), proveedor


def main() -> None:  # pragma: no cover - arranque del proceso, probado en G2
    logging.basicConfig(level=logging.INFO)
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    contenedor, proveedor = preparar_worker()
    if proveedor is not None:
        trace.set_tracer_provider(proveedor)  # también los spans `llamada modelo` de `ia`, que usan el global
    try:
        ejecutar(contenedor, parar)
    finally:
        contenedor.cerrar()
        if proveedor is not None:
            proveedor.shutdown()  # vacía el lote pendiente antes de salir


if __name__ == "__main__":  # pragma: no cover
    main()
