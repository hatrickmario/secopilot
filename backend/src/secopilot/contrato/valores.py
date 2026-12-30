"""Esquemas comunes de datos que el usuario puede corregir (S2-plan §4.7)."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from secopilot.dominio.documentos import RolDocumento, VersionDocumento, Vigencia
from secopilot.dominio.requisitos import CategoriaRequisito


class ValorCorregible[T](BaseModel):
    """Un dato con el valor del sistema, el del usuario y el que vale. Manda el del usuario si no es `null`."""

    sistema: T | None = Field(description="En la ficha, el de SECOP II; en un documento, el del modelo o la regla.")
    usuario: T | None
    efectivo: T | None


class FechaCorregible(ValorCorregible[datetime]):
    """Una fecha corregible, siempre con zona."""


class ImporteCorregible(ValorCorregible[Decimal]):
    """Un importe corregible; se serializa como cadena."""


class RolCorregible(ValorCorregible[RolDocumento]):
    """El rol corregible de un documento."""


class VersionCorregible(ValorCorregible[VersionDocumento]):
    """La versión corregible de un documento."""


class CategoriasCorregibles(ValorCorregible[list[CategoriaRequisito]]):
    """Las categorías de requisito corregibles de un documento."""


class VigenciaCorregible(ValorCorregible[Vigencia]):
    """La vigencia corregible de un documento."""
