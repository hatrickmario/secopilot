"""Postulación de una empresa a una licitación publicada y sus evidencias (FR-01, FR-27, FR-31). Reglas puras, sin E/S."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from secopilot.dominio.trabajos import EstadoDocumento, EstadoTrabajo, Etapa, Trabajo, estado_documento

VERSION_INICIAL = 1  # la del análisis que abre la confirmación; un reanálisis la sube


class EstadoPostulacion(StrEnum):
    """Solo el borrador admite evidencias; `enviada` es de solo lectura."""

    borrador = "borrador"
    enviada = "enviada"


@dataclass(frozen=True)
class Postulacion:
    """La postulación de una empresa a una licitación: una sola por empresa y licitación."""

    id: UUID
    licitacion_id: UUID
    estado: EstadoPostulacion
    creada_en: datetime


@dataclass(frozen=True)
class Vinculo:
    """Un documento del repositorio de la empresa como evidencia de un requisito, dentro de una postulación."""

    requisito_id: UUID
    documento_id: UUID


class PostulacionEnviada(Exception):
    """La postulación ya se confirmó: es de solo lectura."""


class EvidenciasCambiadas(Exception):
    """Las evidencias cambiaron entre su lectura y la escritura que depende de ellas."""


class PostulacionExistente(Exception):
    """La empresa ya tiene una postulación a esa licitación."""


def es_vinculable(trabajos: Iterable[Trabajo]) -> bool:
    """Un documento leído y con su `indexacion` hecha, según sus trabajos."""
    propios = list(trabajos)
    indexado = any(t.etapa is Etapa.indexacion and t.estado is EstadoTrabajo.hecho for t in propios)
    return indexado and estado_documento(propios) is EstadoDocumento.procesado


ESTADOS_ILEGIBLES = frozenset({EstadoDocumento.error_lectura, EstadoDocumento.indexacion_fallida})


@dataclass(frozen=True)
class EvidenciasSinValorar:
    """Por qué no se pueden valorar todavía las evidencias de una postulación."""

    ilegibles: list[UUID]  # ordenadas por id; vacía: solo hay que esperar a que terminen de procesarse


def evidencias_sin_valorar(estados: Mapping[UUID, EstadoDocumento]) -> EvidenciasSinValorar | None:
    """Lo que impide confirmar, según el estado de cada documento vinculado; `None` si todos están procesados.

    Las ilegibles ganan a las que están en proceso: son las que exigen que la empresa haga algo.
    """
    ilegibles = sorted(d for d, estado in estados.items() if estado in ESTADOS_ILEGIBLES)
    if not ilegibles and all(estado is EstadoDocumento.procesado for estado in estados.values()):
        return None
    return EvidenciasSinValorar(ilegibles)
