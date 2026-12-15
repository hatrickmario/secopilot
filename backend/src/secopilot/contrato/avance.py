"""Avance de un ámbito (ADR-008 §3.9)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from secopilot.dominio.trabajos import Ambito, EstadoDocumento, Etapa


class FalloAvance(BaseModel):
    """Una unidad cuyo trabajo falló, con la causa (nunca el texto del error)."""

    unidad_id: UUID
    causa: str


class EtapaAvance(BaseModel):
    """Trabajos de una etapa por estado."""

    etapa: Etapa
    pendiente: int
    en_curso: int
    hecho: int
    fallido: int
    total: int
    fallidos: list[FalloAvance]


class DocumentoAvance(BaseModel):
    """Estado de procesamiento de un documento y, si falló, la causa del trabajo fallido."""

    documento_id: UUID
    estado: EstadoDocumento
    causa: str | None = None


class Avance(BaseModel):
    """Avance de una licitación, un repositorio o una postulación."""

    ambito: Ambito
    ambito_id: UUID
    version_ambito: int
    actualizado_en: datetime
    etapa_en_curso: Etapa | None
    etapas: list[EtapaAvance]
    documentos: list[DocumentoAvance]
