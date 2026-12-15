"""Registro de etapas: cada historia registra la suya con `registrar_etapa` (ADR-008 §3.7)."""

from collections.abc import Callable
from dataclasses import dataclass

from secopilot.dominio.trabajos import Etapa, Trabajo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.etapas import RegistroEtapas


@dataclass(frozen=True)
class Contexto:
    """Lo que recibe la función de una etapa. S1-12b añade `modelo` y `ejecucion_id`."""

    contenedor: Contenedor
    trabajo: Trabajo
    tracer: object | None = None


FuncionEtapa = Callable[[Contexto, Trabajo], None]


def registrar_etapa(registro: RegistroEtapas, etapa: Etapa | str, funcion: FuncionEtapa) -> None:
    """Registra la función de una etapa en `contenedor.etapas`. Si lanza, cuenta como fallo de esa ejecución."""
    registro.registrar(Etapa(etapa), funcion)
