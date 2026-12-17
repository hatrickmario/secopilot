"""Estado de cumplimiento de un requisito en una postulación (FR-14, PRD §5.2). Reglas puras, sin E/S."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import Requisito
from secopilot.dominio.trabajos import TipoPropietario

MOTIVO_COMPUESTO = "faltan subcondiciones por valorar"
MOTIVO_CITA_NO_VERIFICADA = "cita no verificada"


class EstadoCumplimiento(StrEnum):
    """Lo que se sabe de un requisito al terminar su valoración."""

    cumple = "cumple"
    no_cumple = "no_cumple"
    insuficiente = "insuficiente"
    sin_evidencia = "sin_evidencia"
    incierto = "incierto"
    no_analizado = "no_analizado"


class OrigenResultado(StrEnum):
    """Quién decidió el estado: el modelo o una regla del código."""

    ia = "ia"
    regla = "regla"


class ResultadoSubcondicion(StrEnum):
    cumple = "cumple"
    no_cumple = "no_cumple"
    incierto = "incierto"


@dataclass(frozen=True)
class Cita:
    """Un texto copiado de una página de un documento."""

    documento_id: UUID
    pagina: int
    texto: str


@dataclass(frozen=True)
class Subcondicion:
    """Una parte de un requisito compuesto, con su propio resultado."""

    nombre: str
    resultado: ResultadoSubcondicion
    explicacion: str
    cita: Cita | None = None


@dataclass(frozen=True)
class Valoracion:
    """El estado de un requisito y en qué se apoya."""

    estado: EstadoCumplimiento
    explicacion: str | None = None
    cita_evidencia: Cita | None = None
    confianza: float | None = None
    subcondiciones: Sequence[Subcondicion] = ()
    motivo: str | None = None


@dataclass(frozen=True)
class RequisitoFijado:
    """Un requisito tal como quedó al confirmar la postulación."""

    requisito_id: UUID
    huella: str

    @classmethod
    def de(cls, requisito: Requisito) -> "RequisitoFijado":
        return cls(requisito.id, requisito.huella)


@dataclass(frozen=True)
class ResultadoAnalisis:
    """El resultado de un requisito en una versión del análisis. Sin `valoracion` mientras su trabajo no termina."""

    fijado: RequisitoFijado
    version_analisis: int
    documento_ids: tuple[UUID, ...]
    valoracion: Valoracion | None = None
    origen: OrigenResultado | None = None


@dataclass(frozen=True)
class ResultadoValoracion:
    """El resultado de la etapa `valoracion` de un requisito: lo escribe `cerrar` con el estado del trabajo."""

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID  # la postulación
    version_analisis: int
    requisito_id: UUID
    valoracion: Valoracion
    origen: OrigenResultado


def estado_sin_modelo(evidencias: int) -> EstadoCumplimiento | None:
    """`sin_evidencia` si no hay evidencias; `None` si hay que valorarlas."""
    return EstadoCumplimiento.sin_evidencia if evidencias == 0 else None


def valoracion_fallida(causa: str | None) -> Valoracion:
    """Un trabajo que no se pudo valorar deja el requisito «No analizado» con su causa, nunca otro estado (FR-14)."""
    return Valoracion(EstadoCumplimiento.no_analizado, motivo=causa)


def estado_final(
    propuesta: EstadoCumplimiento, citas_verificadas: bool, es_compuesto: bool
) -> tuple[EstadoCumplimiento, str | None]:
    """El estado que se guarda y su motivo, a partir del que propone el modelo (FR-14).

    Un requisito compuesto queda `incierto` mientras no se valoren todas sus subcondiciones. Sin cita verificada, nada se
    da por cumplido ni por incumplido.
    """
    if es_compuesto:
        return EstadoCumplimiento.incierto, MOTIVO_COMPUESTO
    if not citas_verificadas:
        return EstadoCumplimiento.incierto, MOTIVO_CITA_NO_VERIFICADA
    return propuesta, None
