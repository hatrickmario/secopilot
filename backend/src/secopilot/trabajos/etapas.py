"""Registro de etapas: cada historia registra la suya con `registrar_etapa` (ADR-008 §3.7)."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from opentelemetry.trace import Tracer

from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import Etapa, Trabajo
from secopilot.ia.modelo import ClienteModelo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.etapas import RegistroEtapas


@dataclass(frozen=True)
class Contexto:
    """Lo que recibe la función de una etapa: el trabajo, el modelo que registra sus llamadas y su ejecución."""

    contenedor: Contenedor
    trabajo: Trabajo
    tracer: Tracer | None = None
    modelo: ClienteModelo | None = None
    ejecucion_id: UUID | None = None


FuncionEtapa = Callable[[Contexto, Trabajo], ResultadoEtapa | None]


def registrar_etapa(registro: RegistroEtapas, etapa: Etapa | str, funcion: FuncionEtapa) -> None:
    """Registra la función de una etapa en `contenedor.etapas`. Si lanza, cuenta como fallo de esa ejecución."""
    registro.registrar(Etapa(etapa), funcion)
