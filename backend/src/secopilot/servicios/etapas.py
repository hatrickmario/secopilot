"""Registro de las funciones de cada etapa (`cola-trabajos`, respuesta 5). No es global: vive en el `Contenedor`."""

from collections.abc import Callable
from typing import Any

from secopilot.dominio.trabajos import Etapa, Trabajo

FuncionEtapa = Callable[[Any, Trabajo], None]


class RegistroEtapas:
    """Etapas registradas. `activas` limita las que el worker ejecuta; `None` las activa todas."""

    def __init__(self, activas: set[str] | None = None) -> None:
        self._activas = {Etapa(nombre) for nombre in activas} if activas is not None else None
        self._funciones: dict[Etapa, FuncionEtapa] = {}

    def registrar(self, etapa: Etapa, funcion: FuncionEtapa) -> None:
        self._funciones[etapa] = funcion

    def activas(self) -> frozenset[Etapa]:
        """Etapas registradas y activas: las únicas que reclama el worker y a las que encadena la cola."""
        return frozenset(e for e in self._funciones if self._activas is None or e in self._activas)

    def funcion(self, etapa: Etapa) -> FuncionEtapa:
        return self._funciones[etapa]
