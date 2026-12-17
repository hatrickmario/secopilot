"""Postulación de una empresa a una licitación publicada y sus evidencias (FR-01, FR-27, FR-31). Reglas puras, sin E/S."""

from collections.abc import Collection, Iterable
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
    """Las evidencias cambiaron mientras se confirmaba."""


class PostulacionExistente(Exception):
    """La empresa ya tiene una postulación a esa licitación."""


def es_vinculable(trabajos: Iterable[Trabajo]) -> bool:
    """Un documento leído y con su `indexacion` hecha, según sus trabajos."""
    propios = list(trabajos)
    indexado = any(t.etapa is Etapa.indexacion and t.estado is EstadoTrabajo.hecho for t in propios)
    return indexado and estado_documento(propios) is EstadoDocumento.procesado


def quita_evidencias(vinculados: Collection[UUID], pedidos: Collection[UUID]) -> bool:
    """La lista pedida deja fuera alguna evidencia ya vinculada (quitarlas llega en S5-04)."""
    return not set(vinculados) <= set(pedidos)
