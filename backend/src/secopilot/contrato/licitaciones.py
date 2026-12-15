"""Licitaciones y fichas de SECOP II en la API (FR-01, FR-28). `null` en la ficha es «No informado»."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.dominio import licitaciones as dominio
from secopilot.dominio.licitaciones import EstadoLicitacion


class Ficha(BaseModel):
    """Los datos de FR-28 de un proceso de SECOP II. Cada dato que la fuente no informa es `null`."""

    codigo: str
    nombre: str | None
    descripcion: str | None
    referencia: str | None
    entidad: str | None
    fase: str | None
    fecha_cierre: datetime | None = Field(description="Con zona: la fuente da hora de Bogotá (`-05:00`).")
    presupuesto_oficial: Decimal | None = Field(description="Se serializa como cadena.")
    url: str = Field(description="`urlproceso.url` de la fila de la fuente; identifica la ficha entre varias.")

    @classmethod
    def desde_dominio(cls, ficha: dominio.FichaSecop) -> "Ficha":
        return cls(
            codigo=ficha.codigo,
            nombre=ficha.nombre,
            descripcion=ficha.descripcion,
            referencia=ficha.referencia,
            entidad=ficha.entidad,
            fase=ficha.fase,
            fecha_cierre=ficha.fecha_cierre,
            presupuesto_oficial=ficha.presupuesto_oficial,
            url=ficha.url,
        )


class FichasProceso(BaseModel):
    """Las fichas que la fuente devuelve para un código, en su orden."""

    fichas: list[Ficha]


class NuevaLicitacion(BaseModel):
    """Cuerpo de `POST /licitaciones`: el código y el `url` de la ficha elegida (el servidor vuelve a consultarla)."""

    codigo: str = Field(min_length=1, max_length=64)
    url_proceso: str = Field(min_length=1, max_length=1000)


class Licitacion(BaseModel):
    """Una licitación con su ficha."""

    id: UUID
    codigo: str
    estado: EstadoLicitacion
    ficha: Ficha
    creada_en: datetime
    publicada_en: datetime | None
    ultima_ejecucion_id: UUID | None = Field(
        default=None, description="Solo para administración: la ejecución más reciente de la licitación, si hay."
    )

    @classmethod
    def desde_dominio(cls, licitacion: dominio.Licitacion, ultima_ejecucion_id: UUID | None = None) -> "Licitacion":
        return cls(
            id=licitacion.id,
            codigo=licitacion.codigo,
            estado=licitacion.estado,
            ficha=Ficha.desde_dominio(licitacion.ficha),
            creada_en=licitacion.creada_en,
            publicada_en=licitacion.publicada_en,
            ultima_ejecucion_id=ultima_ejecucion_id,
        )


class LicitacionResumen(BaseModel):
    """Una licitación en un listado."""

    id: UUID
    codigo: str
    estado: EstadoLicitacion
    entidad: str | None
    objeto: str | None = Field(description="La descripción del proceso en la ficha.")
    fecha_cierre: datetime | None
    creada_en: datetime

    @classmethod
    def desde_dominio(cls, licitacion: dominio.Licitacion) -> "LicitacionResumen":
        return cls(
            id=licitacion.id,
            codigo=licitacion.codigo,
            estado=licitacion.estado,
            entidad=licitacion.ficha.entidad,
            objeto=licitacion.ficha.descripcion,
            fecha_cierre=licitacion.ficha.fecha_cierre,
            creada_en=licitacion.creada_en,
        )


class ListaLicitaciones(BaseModel):
    """Listado de licitaciones."""

    elementos: list[LicitacionResumen]
    total: int
