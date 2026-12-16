"""Documentos adjuntos a una licitación (FR-02)."""

from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.dominio.documentos import Causa
from secopilot.dominio.documentos import Documento as DocumentoDominio
from secopilot.dominio.trabajos import EstadoDocumento


class Documento(BaseModel):
    """Un documento adjuntado, con su huella y su estado de procesamiento (`en_cola` al adjuntar)."""

    id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    estado: EstadoDocumento

    @classmethod
    def desde_dominio(cls, documento: DocumentoDominio, estado: EstadoDocumento) -> "Documento":
        return cls(
            id=documento.id,
            nombre=documento.nombre,
            huella_sha256=documento.huella_sha256,
            tamano_bytes=documento.tamano_bytes,
            estado=estado,
        )


class Rechazado(BaseModel):
    """Un archivo que no se guardó, con su causa."""

    nombre: str
    causa: Causa


class ResultadoSubida(BaseModel):
    """Resultado de una subida: lo guardado y lo rechazado. Un rechazo no afecta a los demás archivos."""

    guardados: list[Documento]
    rechazados: list[Rechazado] = Field(
        description="Vacío si todo se guardó. Si todo se rechaza, `guardados` va vacío."
    )


class ListaDocumentos(BaseModel):
    """Documentos de una licitación, por orden de adjunto."""

    elementos: list[Documento]
    total: int
