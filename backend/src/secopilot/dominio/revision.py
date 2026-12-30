"""Estado de revisión de un requisito tras la validación por agente (FR-30, ADR-008 §3.7). Reglas puras, sin E/S."""

from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.dominio.trabajos import TipoPropietario

MOTIVO_VALIDACION_FALLIDA = "validación fallida"
MOTIVO_AUSENTE = "el agente no dio un motivo"
# La cita viene de una página mal leída: la revisa administración, diga lo que diga el agente (FR-05, FR-30).
MOTIVO_LECTURA_DEFICIENTE = "lectura_deficiente"


@dataclass(frozen=True)
class RespuestaValidacion:
    """Lo que contesta el agente sobre una propuesta."""

    respalda: bool
    motivo: str


@dataclass(frozen=True)
class ResultadoValidacion:
    """El resultado de la etapa `validacion` de un requisito: lo escribe `cerrar` con el estado del trabajo."""

    causa_retirado: ClassVar[str] = "validacion:documento_retirado"

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    requisito_id: UUID
    estado: EstadoRevision
    motivo: str
    revision: int = 1  # la del trabajo: no se escribe sobre una propuesta de una extracción posterior


def estado_tras_validacion(respuesta: RespuestaValidacion | None) -> tuple[EstadoRevision, str]:
    """El estado y su motivo. Solo un «respalda» del agente valida; cualquier duda, o `None` por un fallo, no."""
    if respuesta is None:
        return EstadoRevision.pendiente_revision, MOTIVO_VALIDACION_FALLIDA
    motivo = respuesta.motivo if respuesta.motivo.strip() else MOTIVO_AUSENTE
    if respuesta.respalda:
        return EstadoRevision.validado_automaticamente, motivo
    return EstadoRevision.pendiente_revision, motivo
