"""Worker de la cola: `python -m secopilot.trabajos.worker` (ADR-008 §3.7).

Cada trabajo pasa por reclamar, procesar (sin transacción abierta) y cerrar. Un hilo aparte envía el latido.
"""

import logging
import signal
import threading
from uuid import UUID

from secopilot.dominio.trabajos import EstadoTrabajo, Etapa, Trabajo
from secopilot.ia.modelo import FalloModelo
from secopilot.servicios.contenedor import Contenedor
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto

registro = logging.getLogger(__name__)

ESPERA_SIN_TRABAJO_S = 1.0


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


def _ejecutar(contenedor: Contenedor, trabajo: Trabajo) -> tuple[EstadoTrabajo, str | None]:
    """Corre la función de la etapa y traduce el resultado. La causa nunca lleva el mensaje del error."""
    try:
        contenedor.etapas.funcion(trabajo.etapa)(Contexto(contenedor, trabajo), trabajo)
    except FalloModelo as fallo:
        return EstadoTrabajo.fallido, f"modelo:{fallo.causa}"
    except Exception as error:
        if trabajo.intentos < contenedor.umbrales.intentos_max:
            return EstadoTrabajo.pendiente, None
        return EstadoTrabajo.fallido, f"infraestructura:{type(error).__name__}"
    return EstadoTrabajo.hecho, None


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
        estado, causa = _ejecutar(contenedor, trabajo)
        if not cola.cerrar(contenedor, trabajo, estado, causa):
            registro.warning("trabajo %s reencolado mientras se ejecutaba: resultado descartado", trabajo.id)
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


def _bucle_latido(contenedor: Contenedor, parar: threading.Event, en_curso: EnCurso) -> None:
    intervalo = contenedor.umbrales.latido_intervalo_s
    while not parar.wait(intervalo):
        try:
            contenedor.trabajos.latir(en_curso.tokens())
            cola.reencolar_vencidos(contenedor)
        except Exception:
            registro.exception("error en el latido; se reintenta")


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


def main() -> None:  # pragma: no cover - arranque del proceso, probado en G2
    logging.basicConfig(level=logging.INFO)
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    ejecutar(Contenedor.desde_config(), parar)


if __name__ == "__main__":  # pragma: no cover
    main()
