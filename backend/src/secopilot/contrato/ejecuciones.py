"""Registro de una ejecución en la API (ADR-008 §3.10 y §3.12), para que el harness lo lea."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from secopilot.dominio import ejecuciones as dominio
from secopilot.dominio.licitaciones import en_utc


class RequisitosPorEstado(BaseModel):
    """Cuántos requisitos dejó la etapa `validacion` en cada estado de revisión."""

    validado_automaticamente: int
    pendiente_revision: int


class EtapaEjecucion(BaseModel):
    """Lo que una etapa hizo en la ejecución."""

    etapa: str
    elementos: int = Field(description="Trabajos de la etapa que terminaron `hecho`.")
    duracion_s: float
    reintentos: int = Field(description="Ejecuciones de más que tuvieron los trabajos de la etapa.")
    fallidos: int
    por_estado: RequisitosPorEstado | None = Field(
        default=None,
        description="Solo en `validacion`: en qué estado dejó la etapa cada requisito. Una validación fallida cuenta como "
        "`pendiente_revision`. No cambia con la revisión posterior de una persona.",
    )


class Ejecucion(BaseModel):
    """Registro de una ejecución: qué código, modelos y prompts la hicieron y cuánto costó."""

    id: UUID
    commit: str
    modelos: list[str]
    prompts: dict[str, str] = Field(description="Versión de cada prompt usado, por `prompt_id`.")
    hash_prompts: str
    parametros: dict[str, Any] = Field(
        description="Con qué corrió: `hash_umbrales`, `hash_precios` y los `umbrales` que aplicaron al abrirla."
    )
    inicio: datetime
    fin: datetime | None = Field(description="`null` mientras queden trabajos `pendiente` o `en_curso`.")
    duracion_s: float | None
    etapas: list[EtapaEjecucion]
    tokens_entrada: int
    tokens_salida: int
    coste_usd: float | None = Field(description="`0.0` sin llamadas; `null` solo si alguna llamada no tiene precio.")
    precios_fecha: str | None = Field(description="Fecha de los precios con los que se calculó el coste.")
    ocr_segundos_por_pagina: float | None = Field(
        default=None,
        description="Media de segundos del motor de OCR por página leída en la ejecución, sin las de la caché; `null` "
        "si no hizo OCR.",
    )
    ocr_paginas_en_paralelo: int | None = Field(
        default=None, description="El máximo de páginas en OCR a la vez; `null` si la ejecución no hizo OCR."
    )

    @classmethod
    def desde_dominio(cls, registro: dominio.RegistroEjecucion) -> "Ejecucion":
        return cls(
            id=registro.id,
            commit=registro.commit,
            modelos=list(registro.modelos),
            prompts=registro.prompts,
            hash_prompts=registro.hash_prompts,
            parametros=registro.parametros,
            inicio=en_utc(registro.inicio),
            fin=en_utc(registro.fin) if registro.fin is not None else None,
            duracion_s=registro.duracion_s,
            etapas=[
                EtapaEjecucion(
                    etapa=e.etapa.value,
                    elementos=e.elementos,
                    duracion_s=e.duracion_s,
                    reintentos=e.reintentos,
                    fallidos=e.fallidos,
                    por_estado=(
                        RequisitosPorEstado(**{estado.value: n for estado, n in e.por_estado.items()})
                        if e.por_estado is not None
                        else None
                    ),
                )
                for e in registro.etapas
            ],
            tokens_entrada=registro.tokens_entrada,
            tokens_salida=registro.tokens_salida,
            coste_usd=registro.coste_usd,
            precios_fecha=registro.precios_fecha,
            ocr_segundos_por_pagina=registro.ocr_segundos_por_pagina,
            ocr_paginas_en_paralelo=registro.ocr_paginas_en_paralelo,
        )
