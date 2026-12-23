"""Lectura de `prompts/umbrales.yaml` (ADR-008 §3.12)."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

RUTA_UMBRALES = Path(__file__).resolve().parents[4] / "prompts" / "umbrales.yaml"


class Umbrales(BaseModel):
    """Límites operativos. Una clave desconocida es un error."""

    model_config = ConfigDict(extra="forbid")

    TRABAJOS_CONCURRENTES: int
    MODELO_CONCURRENCIA_MAX: int
    OCR_CONCURRENCIA_MAX: int
    intentos_max: int
    modelo_timeout_s: int
    latido_intervalo_s: int
    latido_vencimiento_s: int
    sesion_inactividad_h: int
    sesion_maxima_h: int
    subida_max_archivo_mb: int
    subida_max_peticion_mb: int
    formatos_admitidos: list[str]  # en una licitación
    formatos_admitidos_repositorio: list[str]
    zip_entradas_max: int
    zip_anidamiento_max: int
    zip_descomprimido_max_gb: int
    zip_razon_compresion_max: int
    calidad_lectura_umbral: float = Field(ge=0, le=1, allow_inf_nan=False)


def cargar_umbrales(ruta: Path = RUTA_UMBRALES) -> Umbrales:
    """Carga y valida los umbrales con `yaml.safe_load`."""
    return Umbrales.model_validate(yaml.safe_load(ruta.read_text(encoding="utf-8")))
