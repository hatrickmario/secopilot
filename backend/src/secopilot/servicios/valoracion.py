"""Etapa `valoracion` (FR-14, FR-32): decide el estado de cada requisito de una postulación confirmada.

Hay un trabajo por requisito. «Sin evidencia» lo decide el código; el resto, el `Valorador` del contenedor. La etapa no
escribe: devuelve el `ResultadoValoracion` y `cerrar` lo guarda. Si el trabajo termina `fallido`, el almacén de trabajos
deja el requisito `no_analizado` con su causa en la misma transacción (ADR-008 §3.7).
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.cumplimiento import (
    OrigenResultado,
    RequisitoFijado,
    ResultadoValoracion,
    Valoracion,
    estado_sin_modelo,
)
from secopilot.dominio.trabajos import Trabajo
from secopilot.ia.modelo import FalloModelo
from secopilot.servicios.etapas import EtapaFallida

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor

__all__ = ["CAUSA_SIN_RESULTADO", "Valoracion", "Valorador", "ValoradorFijo", "etapa_valoracion", "valorar_requisito"]

CAUSA_SIN_RESULTADO = "valoracion:requisito_no_fijado"


class Valorador(Protocol):
    """Valora un requisito con las evidencias que la empresa le asoció. S1-11b lo implementa con el modelo."""

    def valorar(self, requisito: RequisitoFijado, documento_ids: list[UUID], contexto: Any) -> Valoracion:
        """`contexto` es el `Contexto` de la etapa (`trabajos.etapas`). Un `FalloModelo` deja «No analizado»."""
        ...


class ValoradorFijo:
    """Devuelve la valoración ya escrita de cada requisito; sin ella, `FalloModelo("sin_valoracion")`."""

    def __init__(self, valoraciones: Mapping[UUID, Valoracion]) -> None:
        self._valoraciones = dict(valoraciones)

    def valorar(self, requisito: RequisitoFijado, documento_ids: list[UUID], contexto: Any) -> Valoracion:
        valoracion = self._valoraciones.get(requisito.requisito_id)
        if valoracion is None:
            raise FalloModelo("sin_valoracion", prompt_id="-", huella="-")  # no llega a haber petición
        return valoracion


def valorar_requisito(contenedor: "Contenedor", trabajo: Trabajo, contexto: Any) -> ResultadoValoracion:
    """Valora el requisito del trabajo. `EtapaFallida` si no es de los que fijó la confirmación."""
    propietario = OwnerId(trabajo.owner_id)
    fijado = contenedor.postulaciones.resultado(
        trabajo.ambito_id, trabajo.unidad_id, version_analisis=trabajo.version_ambito, owner_id=propietario
    )
    if fijado is None:
        raise EtapaFallida(CAUSA_SIN_RESULTADO)
    estado = estado_sin_modelo(len(fijado.documento_ids))
    if estado is not None:
        valoracion, origen = Valoracion(estado), OrigenResultado.regla
    else:
        valoracion = contenedor.valorador.valorar(fijado.fijado, list(fijado.documento_ids), contexto)
        origen = OrigenResultado.ia
    return ResultadoValoracion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=trabajo.ambito_id,
        version_analisis=trabajo.version_ambito,
        requisito_id=trabajo.unidad_id,
        valoracion=valoracion,
        origen=origen,
    )


def etapa_valoracion(contexto: Any, trabajo: Trabajo) -> ResultadoValoracion:
    """La función de la etapa `valoracion` que registra el `Contenedor`."""
    resultado: ResultadoValoracion = valorar_requisito(contexto.contenedor, trabajo, contexto)
    return resultado
