"""Licitaciones y fichas de SECOP II en la API (FR-01, FR-28). `null` en la ficha es «No informado»."""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from secopilot.contrato.valores import FechaCorregible, ImporteCorregible
from secopilot.dominio import licitaciones as dominio
from secopilot.dominio.licitaciones import EstadoLicitacion
from secopilot.dominio.precedencia import Aviso as AvisoDominio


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


class CorreccionFicha(BaseModel):
    """Cuerpo de `PATCH /licitaciones/{l}`: al menos un campo. Un campo ausente no cambia; `null` borra la corrección."""

    fecha_cierre: datetime | None = Field(default=None, description="Con zona horaria.")
    presupuesto_oficial: Decimal | None = Field(
        default=None, description="Cadena decimal con punto, mayor que 0 y con 2 decimales como mucho."
    )

    @field_validator("fecha_cierre", mode="before")
    @classmethod
    def _texto_iso(cls, valor: object) -> datetime | None:
        """Solo texto ISO 8601: Pydantic leería además un número, o una cadena numérica, como tiempo Unix."""
        if valor is None:
            return None
        if not isinstance(valor, str):
            raise ValueError("la fecha debe ser texto ISO 8601 con zona horaria")
        return datetime.fromisoformat(valor)

    @field_validator("fecha_cierre")
    @classmethod
    def _fecha(cls, valor: datetime | None) -> datetime | None:
        return None if valor is None else dominio.validar_fecha_usuario(valor)

    @field_validator("presupuesto_oficial")
    @classmethod
    def _presupuesto(cls, valor: Decimal | None) -> Decimal | None:
        return None if valor is None else dominio.validar_presupuesto_usuario(valor)

    @model_validator(mode="after")
    def _algun_campo(self) -> "CorreccionFicha":
        if not self.model_fields_set:
            raise ValueError("indica `fecha_cierre` o `presupuesto_oficial`")
        return self

    def cambios(self) -> dominio.CorreccionUsuario:
        """Solo los campos que venían en el cuerpo."""
        cambios: dominio.CorreccionUsuario = {}
        if "fecha_cierre" in self.model_fields_set:
            cambios["fecha_cierre"] = self.fecha_cierre
        if "presupuesto_oficial" in self.model_fields_set:
            cambios["presupuesto_oficial"] = self.presupuesto_oficial
        return cambios


class Aviso(BaseModel):
    """Algo del borrador que el análisis no cubre o que administración debe revisar."""

    codigo: str = Field(
        description="`fuente_faltante_cuestionario`, `proponentes_plurales`, `versiones_ambiguas` o "
        "`propuestas_de_documento_no_vigente`."
    )
    texto: str
    detalle: dict[str, Any] | None = Field(
        description="`{rol}` en `versiones_ambiguas`; `{documento_id, propuestas}` en "
        "`propuestas_de_documento_no_vigente`; `null` en los demás."
    )


class Licitacion(BaseModel):
    """Una licitación con su ficha."""

    id: UUID
    codigo: str
    estado: EstadoLicitacion
    ficha: Ficha
    fecha_cierre: FechaCorregible = Field(description="`sistema` es la de SECOP II; la vigente es `efectivo`.")
    presupuesto_oficial: ImporteCorregible = Field(description="`sistema` es el de SECOP II; el vigente es `efectivo`.")
    creada_en: datetime
    publicada_en: datetime | None
    ultima_ejecucion_id: UUID | None = Field(
        default=None, description="Solo para administración: la ejecución más reciente de la licitación, si hay."
    )

    avisos: list[Aviso] = Field(
        default_factory=list, description="Solo para administración: los avisos del borrador; vacía para una empresa."
    )

    @classmethod
    def desde_dominio(
        cls,
        licitacion: dominio.Licitacion,
        ultima_ejecucion_id: UUID | None = None,
        avisos: Sequence[AvisoDominio] = (),
    ) -> "Licitacion":
        return cls(
            avisos=[Aviso(codigo=a.codigo, texto=a.texto, detalle=a.detalle) for a in avisos],
            id=licitacion.id,
            codigo=licitacion.codigo,
            estado=licitacion.estado,
            ficha=Ficha.desde_dominio(licitacion.ficha),
            fecha_cierre=FechaCorregible(
                sistema=licitacion.ficha.fecha_cierre,
                usuario=licitacion.fecha_cierre_usuario,
                efectivo=licitacion.fecha_cierre_efectiva,
            ),
            presupuesto_oficial=ImporteCorregible(
                sistema=licitacion.ficha.presupuesto_oficial,
                usuario=licitacion.presupuesto_usuario,
                efectivo=licitacion.presupuesto_efectivo,
            ),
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
    fecha_cierre: datetime | None = Field(description="La efectiva: la corregida si la hay; si no, la de SECOP II.")
    creada_en: datetime

    @classmethod
    def desde_dominio(cls, licitacion: dominio.Licitacion) -> "LicitacionResumen":
        return cls(
            id=licitacion.id,
            codigo=licitacion.codigo,
            estado=licitacion.estado,
            entidad=licitacion.ficha.entidad,
            objeto=licitacion.ficha.descripcion,
            fecha_cierre=licitacion.fecha_cierre_efectiva,
            creada_en=licitacion.creada_en,
        )


class ListaLicitaciones(BaseModel):
    """Listado de licitaciones."""

    elementos: list[LicitacionResumen]
    total: int
