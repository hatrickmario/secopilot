"""Trabajos, etapas y estado de los documentos (ADR-008 §3.7). Reglas puras, sin E/S."""

import hashlib
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID


class Ambito(StrEnum):
    """Conjunto de trabajos que se sigue junto: un proceso, el repositorio de una empresa o una postulación."""

    licitacion = "licitacion"
    repositorio = "repositorio"
    postulacion = "postulacion"


class Etapa(StrEnum):
    """Etapas de trabajo, en el orden global de ADR-008 §3.7."""

    lectura = "lectura"
    clasificacion = "clasificacion"
    extraccion = "extraccion"
    validacion = "validacion"
    indexacion = "indexacion"
    valoracion = "valoracion"
    resumen = "resumen"


class Cierre(StrEnum):
    """Lo que hizo `AlmacenTrabajos.cerrar`."""

    escrito = "escrito"
    # La licitación se publicó: el trabajo queda `hecho` sin escribir requisitos ni encolar nada (EBI-141).
    descartado = "descartado"
    # El token ya no es el del trabajo (se reencoló): no se escribió nada.
    perdido = "perdido"


class EstadoTrabajo(StrEnum):
    """Estado de un trabajo."""

    pendiente = "pendiente"
    en_curso = "en_curso"
    hecho = "hecho"
    fallido = "fallido"


@dataclass(frozen=True)
class DocumentoSinTrabajo:
    """Un documento no retirado que no tiene ningún trabajo en la versión vigente de su ámbito (reconciliación)."""

    tipo_propietario: "TipoPropietario"
    owner_id: UUID
    ambito_id: UUID  # la licitación o, en el repositorio, la empresa
    documento_id: UUID
    revision: int = 1


class TipoPropietario(StrEnum):
    """Quién es dueño de un trabajo."""

    administracion = "administracion"
    empresa = "empresa"


class EstadoDocumento(StrEnum):
    """Estado de procesamiento de un documento, derivado de sus trabajos."""

    en_cola = "en_cola"
    en_procesamiento = "en_procesamiento"
    procesado = "procesado"
    error_lectura = "error_lectura"
    sin_clasificar = "sin_clasificar"
    extraccion_fallida = "extraccion_fallida"
    indexacion_fallida = "indexacion_fallida"


ETAPAS_POR_AMBITO: dict[Ambito, tuple[Etapa, ...]] = {
    Ambito.licitacion: (Etapa.lectura, Etapa.clasificacion, Etapa.extraccion, Etapa.validacion),
    # La clasificación del repositorio llega en S4 (ADR-008 §3.7).
    Ambito.repositorio: (Etapa.lectura, Etapa.indexacion),
    Ambito.postulacion: (Etapa.valoracion, Etapa.resumen),
}

# Etapas cuya unidad es el documento; las demás trabajan sobre requisitos o postulaciones.
ETAPAS_DE_DOCUMENTO: tuple[Etapa, ...] = (Etapa.lectura, Etapa.clasificacion, Etapa.extraccion, Etapa.indexacion)

_ESTADO_POR_ETAPA_FALLIDA: dict[Etapa, EstadoDocumento] = {
    Etapa.lectura: EstadoDocumento.error_lectura,
    Etapa.clasificacion: EstadoDocumento.sin_clasificar,
    Etapa.extraccion: EstadoDocumento.extraccion_fallida,
    Etapa.indexacion: EstadoDocumento.indexacion_fallida,
}


@dataclass(frozen=True)
class NuevoTrabajo:
    """Lo necesario para encolar un trabajo."""

    tipo_propietario: TipoPropietario
    owner_id: UUID
    ambito: Ambito
    ambito_id: UUID
    etapa: Etapa
    unidad_id: UUID
    version_prompt: str = "-"
    version_ambito: int = 1
    traceparent: str | None = None
    revision_unidad: int = 1  # la revisión del documento: sube al reextraerlo (EBI-156)


@dataclass(frozen=True)
class Trabajo:
    """Fila de `trabajos` (ADR-008 §3.7)."""

    id: UUID
    tipo_propietario: TipoPropietario
    owner_id: UUID
    ambito: Ambito
    ambito_id: UUID
    version_ambito: int
    etapa: Etapa
    unidad_id: UUID
    version_prompt: str
    estado: EstadoTrabajo
    intentos: int
    token_reclamo: UUID | None
    latido: datetime | None
    huella_trabajo: str
    causa_fallo: str | None
    traceparent: str | None
    creado_en: datetime
    actualizado_en: datetime
    revision_unidad: int = 1


def hora_utc_sin_zona(momento: datetime) -> datetime:
    """La hora en UTC y sin zona: así la guardan y la comparan todos los almacenes de trabajos."""
    return momento.astimezone(UTC).replace(tzinfo=None) if momento.tzinfo else momento


def huella_trabajo(nuevo: NuevoTrabajo) -> str:
    """SHA-256 de (ámbito, etapa, unidad, versión del prompt, versión del ámbito) y, desde la 2, revisión de la unidad.

    La revisión 1 no entra: las huellas de los trabajos que ya existían no cambian.
    """
    partes = [
        nuevo.ambito.value,
        str(nuevo.ambito_id),
        nuevo.etapa.value,
        str(nuevo.unidad_id),
        nuevo.version_prompt,
        str(nuevo.version_ambito),
    ]
    if nuevo.revision_unidad > 1:
        partes.append(str(nuevo.revision_unidad))
    return hashlib.sha256("|".join(partes).encode()).hexdigest()


def crear_trabajo(nuevo: NuevoTrabajo, trabajo_id: UUID, ahora: datetime) -> Trabajo:
    """El `Trabajo` `pendiente` y sin intentos que resulta de encolar `nuevo` a las `ahora`."""
    return Trabajo(
        id=trabajo_id,
        tipo_propietario=nuevo.tipo_propietario,
        owner_id=nuevo.owner_id,
        ambito=nuevo.ambito,
        ambito_id=nuevo.ambito_id,
        version_ambito=nuevo.version_ambito,
        etapa=nuevo.etapa,
        unidad_id=nuevo.unidad_id,
        version_prompt=nuevo.version_prompt,
        estado=EstadoTrabajo.pendiente,
        intentos=0,
        token_reclamo=None,
        latido=None,
        huella_trabajo=huella_trabajo(nuevo),
        causa_fallo=None,
        traceparent=nuevo.traceparent,
        creado_en=ahora,
        actualizado_en=ahora,
        revision_unidad=nuevo.revision_unidad,
    )


def de_la_ultima_revision(trabajos: Iterable[Trabajo]) -> list[Trabajo]:
    """Los trabajos de la revisión más alta de cada unidad: los de las anteriores ya no dicen nada de ella."""
    todos = list(trabajos)
    ultima: dict[UUID, int] = {}
    for trabajo in todos:
        ultima[trabajo.unidad_id] = max(trabajo.revision_unidad, ultima.get(trabajo.unidad_id, 1))
    return [t for t in todos if t.revision_unidad == ultima[t.unidad_id]]


def escribe_en_borrador(etapa: Etapa, revision_unidad: int) -> bool:
    """Si cerrar ese trabajo de una licitación escribe en ella y, por tanto, se descarta si ya está publicada.

    La `lectura` de una relectura (revisión 2 o más) sustituye bloques que la licitación ya usa; la primera, no.
    """
    return etapa in ETAPAS_DE_BORRADOR or (etapa is Etapa.lectura and revision_unidad > 1)


def etapa_siguiente(ambito: Ambito, etapa: Etapa, registradas: Collection[Etapa]) -> Etapa | None:
    """Siguiente etapa registrada para la misma unidad (el documento); `None` si no hay o cambia la unidad."""
    orden = ETAPAS_POR_AMBITO[ambito]
    if etapa not in orden or etapa not in ETAPAS_DE_DOCUMENTO:
        return None
    for candidata in orden[orden.index(etapa) + 1 :]:
        if candidata not in ETAPAS_DE_DOCUMENTO:
            return None
        if candidata in registradas:
            return candidata
    return None


def _de_documento(trabajos: Iterable[Trabajo], rol_fijado: bool) -> list[Trabajo]:
    """Los trabajos que deciden el estado de un documento.

    Con el rol fijado por el usuario, el fallo de su clasificación deja de contar, pero solo si su extracción ya está
    encolada: así nunca queda «procesado» un documento cuyos requisitos no se han pedido.
    """
    propios = de_la_ultima_revision(t for t in trabajos if t.etapa in ETAPAS_DE_DOCUMENTO)
    if rol_fijado and any(t.etapa is Etapa.extraccion for t in propios):
        return [t for t in propios if (t.etapa, t.estado) != (Etapa.clasificacion, EstadoTrabajo.fallido)]
    return propios


def estado_documento(trabajos: Iterable[Trabajo], *, rol_fijado: bool = False) -> EstadoDocumento:
    """Estado de un documento según sus trabajos de documento (los demás no cuentan), por precedencia.

    Solo cuentan los de su revisión más alta.
    """
    propios = _de_documento(trabajos, rol_fijado)
    fallidas = [t.etapa for t in propios if t.estado is EstadoTrabajo.fallido]
    if fallidas:
        primera = min(fallidas, key=ETAPAS_DE_DOCUMENTO.index)
        return _ESTADO_POR_ETAPA_FALLIDA[primera]
    estados = {t.estado for t in propios}
    if EstadoTrabajo.en_curso in estados:
        return EstadoDocumento.en_procesamiento
    if EstadoTrabajo.pendiente in estados:
        return EstadoDocumento.en_cola
    if estados:
        return EstadoDocumento.procesado
    return EstadoDocumento.en_cola


def causa_fallo_documento(trabajos: Iterable[Trabajo], *, rol_fijado: bool = False) -> str | None:
    """La causa del trabajo fallido que decide el estado del documento (`estado_documento`), o `None` si no falló."""
    fallido = trabajo_fallido_documento(trabajos, rol_fijado=rol_fijado)
    return fallido.causa_fallo if fallido is not None else None


def trabajo_fallido_documento(trabajos: Iterable[Trabajo], *, rol_fijado: bool = False) -> Trabajo | None:
    """El trabajo `fallido` de la etapa más temprana entre los que deciden el estado del documento, o `None`."""
    fallidos = [t for t in _de_documento(trabajos, rol_fijado) if t.estado is EstadoTrabajo.fallido]
    return min(fallidos, key=lambda t: ETAPAS_DE_DOCUMENTO.index(t.etapa), default=None)


CAUSA_INDEXACION_PREFIJO = "indexacion:"


def causa_indexacion_fallida(trabajos: Iterable[Trabajo]) -> str | None:
    """La causa de un documento en `indexacion_fallida`, siempre con el prefijo `indexacion:`.

    La etapa falla con su propia causa (`indexacion:documento_retirado`) o, si el embebedor o el índice no responden y se
    agotan los intentos, con la de infraestructura (`infraestructura:RuntimeError`), que aquí se completa.
    """
    causa = next(
        (t.causa_fallo for t in trabajos if t.etapa is Etapa.indexacion and t.estado is EstadoTrabajo.fallido), None
    )
    if causa is None or causa.startswith(CAUSA_INDEXACION_PREFIJO):
        return causa
    return f"{CAUSA_INDEXACION_PREFIJO}{causa}"


# Etapas cuyo cierre escribe en la licitación (la clasificación de un documento o sus requisitos): en una publicada no
# escriben.
ETAPAS_DE_BORRADOR = (Etapa.clasificacion, Etapa.extraccion, Etapa.validacion)
