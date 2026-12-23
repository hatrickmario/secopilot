"""Cuándo se puede publicar una licitación (FR-01). Reglas puras, sin E/S."""

from collections.abc import Collection, Iterable
from enum import StrEnum
from uuid import UUID

from secopilot.dominio.trabajos import EstadoDocumento, EstadoTrabajo, Trabajo, estado_documento


class CondicionPublicacion(StrEnum):
    """Lo que falta para publicar, en el orden en que se informa."""

    sin_documentos_vigentes = "sin_documentos_vigentes"
    documentos_en_proceso = "documentos_en_proceso"
    requisitos_pendientes = "requisitos_pendientes"
    # Solo aparece sola: alguien escribió en el borrador mientras se comprobaban las demás.
    cambios_concurrentes = "cambios_concurrentes"


class ResultadoPublicar(StrEnum):
    """Lo que hizo el almacén al intentar publicar."""

    publicada = "publicada"
    cambios_concurrentes = "cambios_concurrentes"
    no_es_borrador = "no_es_borrador"


_EN_PROCESO = (EstadoDocumento.en_cola, EstadoDocumento.en_procesamiento)


def condiciones_incumplidas(
    documentos: Collection[UUID],
    trabajos: Iterable[Trabajo],
    *,
    hay_pendientes: bool,
    contenedores: Collection[UUID] = (),
) -> list[CondicionPublicacion]:
    """Las condiciones que no se cumplen; vacía si se puede publicar.

    `trabajos` son los de la versión vigente de la licitación. Hay documentos en proceso si queda algún trabajo por
    terminar, también de validación, o si algún documento sigue en cola porque le falta el trabajo. Un documento
    cuya lectura o extracción falló no impide publicar. `contenedores` son los ZIP: no son documentos vigentes (cuentan
    sus hijos), pero mientras no se han expandido siguen en proceso.
    """
    todos = list(trabajos)
    activos = any(t.estado in (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso) for t in todos)
    en_proceso = any(
        estado_documento(t for t in todos if t.unidad_id == d) in _EN_PROCESO for d in (*documentos, *contenedores)
    )
    incumplidas = []
    if not documentos:
        incumplidas.append(CondicionPublicacion.sin_documentos_vigentes)
    if activos or en_proceso:
        incumplidas.append(CondicionPublicacion.documentos_en_proceso)
    if hay_pendientes:
        incumplidas.append(CondicionPublicacion.requisitos_pendientes)
    return incumplidas
