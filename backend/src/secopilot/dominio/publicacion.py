"""Cuándo se puede publicar una licitación (FR-01). Reglas puras, sin E/S."""

from collections.abc import Collection, Iterable
from enum import StrEnum
from uuid import UUID

from secopilot.dominio.trabajos import (
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    Trabajo,
    de_la_ultima_revision,
    estado_documento,
)


class CondicionPublicacion(StrEnum):
    """Lo que falta para publicar, en el orden en que se informa."""

    sin_documentos_vigentes = "sin_documentos_vigentes"
    documentos_en_proceso = "documentos_en_proceso"
    documentos_sin_clasificar = "documentos_sin_clasificar"
    requisitos_pendientes = "requisitos_pendientes"
    # Solo aparece sola: alguien escribió en el borrador mientras se comprobaban las demás.
    cambios_concurrentes = "cambios_concurrentes"


class ResultadoPublicar(StrEnum):
    """Lo que hizo el almacén al intentar publicar."""

    publicada = "publicada"
    cambios_concurrentes = "cambios_concurrentes"
    no_es_borrador = "no_es_borrador"


_EN_PROCESO = (EstadoDocumento.en_cola, EstadoDocumento.en_procesamiento)


def sin_extraccion_pedida(listos: Iterable[UUID], trabajos: Iterable[Trabajo]) -> set[UUID]:
    """De los documentos listos para extraer, los que no tienen un trabajo de `extraccion` en ningún estado.

    `trabajos` son los de la versión vigente de la licitación; de cada documento cuentan los de su revisión más alta.
    """
    return set(listos) - {t.unidad_id for t in de_la_ultima_revision(trabajos) if t.etapa is Etapa.extraccion}


def clasificaciones_sin_terminar(documentos: Iterable[UUID], trabajos: Iterable[Trabajo]) -> set[UUID]:
    """De esos documentos, los que esperan aún su `clasificacion`: ni terminada ni fallida, haya trabajo o no.

    Con la `lectura` fallida ya no la esperan: como cualquier documento así, no impide publicar. `trabajos` son los de
    la licitación, de cualquier versión; de cada documento cuentan los de su revisión más alta.
    """
    acabados = {
        t.unidad_id
        for t in de_la_ultima_revision(trabajos)
        if (t.etapa is Etapa.clasificacion and t.estado in (EstadoTrabajo.hecho, EstadoTrabajo.fallido))
        or (t.etapa is Etapa.lectura and t.estado is EstadoTrabajo.fallido)
    }
    return set(documentos) - acabados


def condiciones_incumplidas(
    documentos: Collection[UUID],
    trabajos: Iterable[Trabajo],
    *,
    hay_pendientes: bool,
    contenedores: Collection[UUID] = (),
    con_rol_fijado: Collection[UUID] = (),
    listos_para_extraer: Collection[UUID] = (),
    esperan_clasificacion: bool = False,
) -> list[CondicionPublicacion]:
    """Las condiciones que no se cumplen; vacía si se puede publicar.

    `documentos` son los vigentes y `trabajos`, los de la versión vigente de la licitación sin los de documentos no
    vigentes. Hay documentos en proceso si queda algún trabajo por
    terminar, también de validación, o si algún documento sigue en cola porque le falta el trabajo, o si a alguno de
    `listos_para_extraer` (de `documentos`; vacío sin la etapa `extraccion`) no se le ha pedido la extracción. Un documento
    cuya lectura o extracción falló no impide publicar. `contenedores` son los ZIP: no son documentos vigentes (cuentan
    sus hijos), pero mientras no se han expandido siguen en proceso. Un documento `sin_clasificar` impide publicar;
    `con_rol_fijado` son los que tienen rol del usuario. `esperan_clasificacion`: hay un reemplazo que aún no se
    clasificó y cuyo rol heredado es provisional.
    """
    todos = list(trabajos)
    activos = any(t.estado in (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso) for t in todos)
    estados = {
        d: estado_documento((t for t in todos if t.unidad_id == d), rol_fijado=d in con_rol_fijado)
        for d in (*documentos, *contenedores)
    }
    en_proceso = any(estado in _EN_PROCESO for estado in estados.values())
    incumplidas = []
    if not documentos:
        incumplidas.append(CondicionPublicacion.sin_documentos_vigentes)
    # Un `sin_clasificar` ya impide publicar por su propia condición.
    sin_pedir = any(
        estados[d] is not EstadoDocumento.sin_clasificar for d in sin_extraccion_pedida(listos_para_extraer, todos)
    )
    if activos or en_proceso or sin_pedir or esperan_clasificacion:
        incumplidas.append(CondicionPublicacion.documentos_en_proceso)
    if EstadoDocumento.sin_clasificar in estados.values():
        incumplidas.append(CondicionPublicacion.documentos_sin_clasificar)
    if hay_pendientes:
        incumplidas.append(CondicionPublicacion.requisitos_pendientes)
    return incumplidas
