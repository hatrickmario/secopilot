"""Salida de la salud pública del API (ADR-008 §3.5)."""

from typing import Literal

from pydantic import BaseModel


class Salud(BaseModel):
    """Estado del proceso del API."""

    estado: Literal["ok"]
