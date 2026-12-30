"""Trabajos de la cola (ADR-008 §3.5)."""

from uuid import UUID

from pydantic import BaseModel

from secopilot.dominio.trabajos import EstadoTrabajo


class TrabajoReintentado(BaseModel):
    """El trabajo que volvió a la cola: el mismo id que tenía, `pendiente`."""

    trabajo_id: UUID
    estado: EstadoTrabajo
