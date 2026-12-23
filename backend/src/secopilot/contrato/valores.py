"""Esquemas comunes de datos que el usuario puede corregir (S2-plan §4.7)."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ValorCorregible[T](BaseModel):
    """Un dato con el valor del sistema, el del usuario y el que vale. Manda el del usuario si no es `null`."""

    sistema: T | None = Field(description="En la ficha, el de SECOP II; en un documento, el del modelo o la regla.")
    usuario: T | None
    efectivo: T | None


class FechaCorregible(ValorCorregible[datetime]):
    """Una fecha corregible, siempre con zona."""


class ImporteCorregible(ValorCorregible[Decimal]):
    """Un importe corregible; se serializa como cadena."""
