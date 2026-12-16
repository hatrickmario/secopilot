"""Requisitos extraídos de una licitación (FR-07, FR-08)."""

from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.dominio.requisitos import CategoriaRequisito, EstadoRevision, TipoRequisito
from secopilot.dominio.requisitos import Requisito as RequisitoDominio


class Requisito(BaseModel):
    """Una propuesta de requisito con su texto literal y el lugar del documento donde está."""

    id: UUID
    documento_id: UUID
    texto_literal: str = Field(description="Copia del texto del documento; aparece en la página citada.")
    pagina: int = Field(description="Número de página, desde 1.")
    bloque_id: UUID = Field(description="El bloque donde empieza el texto literal.")
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    estado_revision: EstadoRevision | None = Field(
        default=None, description="`null` mientras el requisito no se ha validado."
    )
    huella: str = Field(description="SHA-256 del documento, la página y el texto literal normalizado.")

    @classmethod
    def desde_dominio(cls, requisito: RequisitoDominio) -> "Requisito":
        return cls(
            id=requisito.id,
            documento_id=requisito.documento_id,
            texto_literal=requisito.texto_literal,
            pagina=requisito.pagina,
            bloque_id=requisito.bloque_id,
            tipo=requisito.tipo,
            categoria=requisito.categoria,
            estado_revision=requisito.estado_revision,
            huella=requisito.huella,
        )


class ListaRequisitos(BaseModel):
    """Requisitos por documento y orden de aparición. `total` cuenta los que cumplen el filtro, sin paginar."""

    elementos: list[Requisito]
    total: int
