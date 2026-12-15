"""Error de la API según RFC 9457 (`application/problem+json`), común a todas las historias."""

from pydantic import BaseModel


class Problema(BaseModel):
    """Cuerpo de toda respuesta de error. `type` es `https://secopilot.local/problemas/<codigo>`."""

    type: str
    title: str
    status: int
    detail: str
