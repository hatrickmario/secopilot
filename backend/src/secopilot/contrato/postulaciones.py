"""Postulaciones de la empresa y sus evidencias (FR-01, FR-27, FR-31)."""

from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.contrato.documentos import Documento, Rechazado
from secopilot.dominio.postulaciones import EstadoPostulacion
from secopilot.dominio.requisitos import CategoriaRequisito, TipoRequisito


class NuevaPostulacion(BaseModel):
    """Cuerpo de `POST /postulaciones`."""

    licitacion_id: UUID


class RequisitoPostulacion(BaseModel):
    """Un requisito activo de la licitación y los documentos que la empresa le ha asociado."""

    requisito_id: UUID
    texto_literal: str
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    evidencias: list[UUID] = Field(description="Documentos del repositorio, en el orden en que se asociaron.")


class Postulacion(BaseModel):
    """La postulación de la empresa de la sesión a una licitación publicada."""

    id: UUID
    licitacion_id: UUID
    estado: EstadoPostulacion
    requisitos: list[RequisitoPostulacion]
    sin_evidencia: int = Field(description="Cuántos requisitos no tienen ningún documento asociado.")


class ListaPostulaciones(BaseModel):
    """Las postulaciones de la empresa por orden de creación."""

    elementos: list[Postulacion]
    total: int


class Evidencias(BaseModel):
    """Los documentos del repositorio asociados a un requisito: lo que se pide y lo que queda guardado."""

    documento_ids: list[UUID] = Field(max_length=200)


class DocumentoEvidencia(Documento):
    """Un documento asociado al requisito; `existente` si ya estaba en el repositorio."""

    existente: bool


class ResultadoEvidencias(BaseModel):
    """Resultado de cargar evidencias: lo asociado y lo rechazado. Un rechazo no afecta a los demás archivos."""

    guardados: list[DocumentoEvidencia]
    rechazados: list[Rechazado]
