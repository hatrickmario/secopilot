"""Requisitos extraídos de una licitación y su revisión (FR-07 a FR-09, FR-20)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from secopilot.dominio.requisitos import CategoriaRequisito, EstadoRevision, TipoRequisito
from secopilot.dominio.requisitos import Requisito as RequisitoDominio


class Requisito(BaseModel):
    """Una propuesta de requisito con su texto literal y el lugar del documento donde está."""

    id: UUID
    documento_id: UUID
    documento_nombre: str
    texto_literal: str = Field(description="Copia del texto del documento; aparece en la página citada.")
    pagina: int = Field(description="Unidad de extracción, desde 1; en un PDF, la página.")
    localizador: str = Field(description="El localizador del bloque donde empieza el texto literal.")
    bloque_id: UUID = Field(description="El bloque donde empieza el texto literal.")
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    fragmento_citado: str = Field(
        description="El bloque donde empieza el texto literal, el anterior y el siguiente de su página, uno por línea."
    )
    estado_revision: EstadoRevision | None = Field(
        default=None, description="`null` mientras el requisito no se ha validado."
    )
    motivo_revision: str | None = Field(
        default=None,
        description="Por qué tiene ese estado de revisión. `lectura_deficiente` si la cita sale de una página mal leída.",
    )
    lectura_deficiente: bool = Field(
        default=False,
        description="Solo para administración: sale de una página con «Lectura deficiente» al extraerlo.",
    )
    decidido_por: UUID | None = Field(
        default=None, description="Solo para administración: la cuenta que confirmó o descartó el requisito."
    )
    decidido_en: datetime | None = Field(default=None, description="Cuándo se confirmó o descartó.")
    motivo_descarte: str | None = Field(default=None, description="Solo para administración.")
    documento_vigente: bool = Field(
        default=True,
        description="`false` si su documento está sustituido o retirado, o si la propuesta no está en la última "
        "extracción: se conserva, pero no cuenta.",
    )
    en_ultima_extraccion: bool = Field(
        default=True,
        description="`false` si la última extracción de su documento ya no la propuso. Mientras dura una reextracción "
        "siguen las de la anterior.",
    )
    huella: str = Field(
        description="SHA-256 del linaje del documento, la unidad y el texto literal normalizado y, si la cita no "
        "cubre filas de tabla enteras, los pares citados."
    )

    @classmethod
    def desde_dominio(
        cls, requisito: RequisitoDominio, documento_nombre: str, documento_vigente: bool = True
    ) -> "Requisito":
        return cls(
            id=requisito.id,
            documento_id=requisito.documento_id,
            documento_nombre=documento_nombre,
            texto_literal=requisito.texto_literal,
            pagina=requisito.pagina,
            localizador=requisito.localizador,
            bloque_id=requisito.bloque_id,
            tipo=requisito.tipo,
            categoria=requisito.categoria,
            fragmento_citado=requisito.fragmento_citado,
            estado_revision=requisito.estado_revision,
            motivo_revision=requisito.motivo_revision,
            lectura_deficiente=requisito.lectura_deficiente,
            decidido_por=requisito.decidido_por,
            decidido_en=requisito.decidido_en,
            motivo_descarte=requisito.motivo_descarte,
            documento_vigente=documento_vigente,
            en_ultima_extraccion=requisito.en_ultima_extraccion,
            huella=requisito.huella,
        )


class ConfirmarRequisito(BaseModel):
    """El requisito pendiente es correcto."""

    accion: Literal["confirmar"]


class DescartarRequisito(BaseModel):
    """El requisito pendiente no es un requisito; hay que decir por qué."""

    accion: Literal["descartar"]
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


ResolucionRequisito = Annotated[ConfirmarRequisito | DescartarRequisito, Field(discriminator="accion")]


class PendientesConfirmados(BaseModel):
    """Cuántos requisitos pendientes se confirmaron."""

    confirmados: int


class ListaRequisitos(BaseModel):
    """Requisitos por documento y orden de aparición. `total` cuenta los que cumplen el filtro, sin paginar."""

    elementos: list[Requisito]
    total: int
