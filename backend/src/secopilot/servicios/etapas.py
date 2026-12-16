"""Registro de las funciones de cada etapa (`cola-trabajos`, respuesta 5). No es global: vive en el `Contenedor`."""

from collections.abc import Callable
from typing import Any

from secopilot.dominio.resultados import ResultadoEtapa
from secopilot.dominio.trabajos import Etapa, Trabajo

# La etapa devuelve su resultado y `cerrar` lo escribe con el estado del trabajo (ADR-008 §3.7): `ResultadoEtapa`.
FuncionEtapa = Callable[[Any, Trabajo], ResultadoEtapa | None]


class EtapaFallida(Exception):
    """El trabajo no puede completarse y repetirlo no lo arregla: pasa a `fallido` con esta `causa`, sin reintento.

    Es un fallo de los datos (un PDF ilegible), no de la infraestructura: el documento queda `error_lectura` o `indexacion_fallida` y los demás
    trabajos siguen.
    """

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


class RegistroEtapas:
    """Etapas registradas. `activas` limita las que el worker ejecuta; `None` las activa todas."""

    def __init__(self, activas: set[str] | None = None) -> None:
        self._activas = {Etapa(nombre) for nombre in activas} if activas is not None else None
        self._funciones: dict[Etapa, FuncionEtapa] = {}
        self._versiones: dict[Etapa, str] = {}

    def registrar(self, etapa: Etapa, funcion: FuncionEtapa, *, version_prompt: str = "-") -> None:
        """`version_prompt` es la del prompt que usa la etapa; `"-"` si no llama al modelo."""
        self._funciones[etapa] = funcion
        self._versiones[etapa] = version_prompt

    def version_prompt(self, etapa: Etapa) -> str:
        """La versión del prompt con la que se encola un trabajo de esa etapa: entra en su huella (ADR-008 §3.7)."""
        return self._versiones[etapa]

    def activas(self) -> frozenset[Etapa]:
        """Etapas registradas y activas: las únicas que reclama el worker y a las que encadena la cola."""
        return frozenset(e for e in self._funciones if self._activas is None or e in self._activas)

    def funcion(self, etapa: Etapa) -> FuncionEtapa:
        return self._funciones[etapa]
