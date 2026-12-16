"""Error de la API según RFC 9457 (`application/problem+json`), común a todas las historias."""

from pydantic import BaseModel, Field

from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.trabajos import EstadoDocumento


class Problema(BaseModel):
    """Cuerpo de toda respuesta de error. `type` es `https://secopilot.local/problemas/<codigo>`."""

    type: str
    title: str
    status: int
    detail: str
    condiciones_incumplidas: list[CondicionPublicacion] | None = Field(
        default=None, description="Solo en `publicacion-no-permitida`: lo que falta para publicar, en orden fijo."
    )
    estado: EstadoDocumento | None = Field(
        default=None, description="Solo en `documento-no-vinculable`: el estado del documento."
    )
