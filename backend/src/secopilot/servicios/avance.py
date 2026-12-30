"""Avance por ámbito, con ETag (ADR-008 §3.9)."""

import hashlib
import json
from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from secopilot.contrato.avance import Avance, DocumentoAvance, EtapaAvance, FalloAvance
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import (
    ETAPAS_DE_DOCUMENTO,
    Ambito,
    EstadoTrabajo,
    Etapa,
    TipoPropietario,
    Trabajo,
    causa_fallo_documento,
    de_la_ultima_revision,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor


class AmbitoNoEncontrado(Exception):
    """El ámbito no tiene trabajos: no existe, o es de otro propietario."""


@dataclass(frozen=True)
class ResultadoAvance:
    """`avance` es `None` cuando `no_modificado`."""

    avance: Avance | None
    etag: str
    no_modificado: bool


def _contar(trabajos: list[Trabajo], etapa: Etapa) -> EtapaAvance:
    propios = [t for t in trabajos if t.etapa is etapa]

    def cuantos(estado: EstadoTrabajo) -> int:
        return sum(1 for t in propios if t.estado is estado)

    return EtapaAvance(
        etapa=etapa,
        pendiente=cuantos(EstadoTrabajo.pendiente),
        en_curso=cuantos(EstadoTrabajo.en_curso),
        hecho=cuantos(EstadoTrabajo.hecho),
        fallido=cuantos(EstadoTrabajo.fallido),
        total=len(propios),
        fallidos=[
            FalloAvance(unidad_id=t.unidad_id, causa=t.causa_fallo or "")
            for t in propios
            if t.estado is EstadoTrabajo.fallido
        ],
    )


def _documentos(trabajos: list[Trabajo], ambito: Ambito, con_rol_fijado: Collection[UUID]) -> list[DocumentoAvance]:
    if ambito is Ambito.postulacion:
        return []
    por_documento: dict[UUID, list[Trabajo]] = {}
    for trabajo in trabajos:
        if trabajo.etapa in ETAPAS_DE_DOCUMENTO:
            por_documento.setdefault(trabajo.unidad_id, []).append(trabajo)
    documentos = []
    for documento_id, propios in por_documento.items():
        rol_fijado = documento_id in con_rol_fijado
        documentos.append(
            DocumentoAvance(
                documento_id=documento_id,
                estado=estado_documento(propios, rol_fijado=rol_fijado),
                causa=causa_fallo_documento(propios, rol_fijado=rol_fijado),
            )
        )
    return sorted(documentos, key=lambda d: str(d.documento_id))


def construir_avance(
    ambito: Ambito, ambito_id: UUID, trabajos: list[Trabajo], con_rol_fijado: Collection[UUID] = ()
) -> Avance:
    """Avance agregado de los trabajos de un ámbito (no vacío); de cada unidad, los de su revisión más alta."""
    trabajos = de_la_ultima_revision(trabajos)
    etapas = [_contar(trabajos, etapa) for etapa in Etapa if any(t.etapa is etapa for t in trabajos)]
    en_curso = next((e.etapa for e in etapas if e.pendiente + e.en_curso > 0), None)
    return Avance(
        ambito=ambito,
        ambito_id=ambito_id,
        version_ambito=max(t.version_ambito for t in trabajos),
        actualizado_en=max(t.actualizado_en for t in trabajos),
        etapa_en_curso=en_curso,
        etapas=etapas,
        documentos=_documentos(trabajos, ambito, con_rol_fijado),
    )


def calcular_etag(avance: Avance) -> str:
    """`"` + 32 hex del SHA-256 del JSON canónico del avance + `"`."""
    canonico = json.dumps(avance.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return '"' + hashlib.sha256(canonico.encode()).hexdigest()[:32] + '"'


def _coincide(si_no_coincide: str | None, etag: str) -> bool:
    if si_no_coincide is None:
        return False
    candidatos = {c.strip().removeprefix("W/") for c in si_no_coincide.split(",")}
    return etag in candidatos or "*" in candidatos


def _resultado(
    ambito: Ambito,
    ambito_id: UUID,
    trabajos: list[Trabajo],
    si_no_coincide: str | None,
    con_rol_fijado: Collection[UUID] = (),
) -> ResultadoAvance:
    if not trabajos:
        raise AmbitoNoEncontrado(f"{ambito.value}:{ambito_id}")
    avance = construir_avance(ambito, ambito_id, trabajos, con_rol_fijado)
    etag = calcular_etag(avance)
    if _coincide(si_no_coincide, etag):
        return ResultadoAvance(avance=None, etag=etag, no_modificado=True)
    return ResultadoAvance(avance=avance, etag=etag, no_modificado=False)


def _sin_validaciones_que_no_cuentan(
    contenedor: Contenedor, licitacion_id: UUID, trabajos: list[Trabajo], *, owner_id: OwnerId
) -> list[Trabajo]:
    """Quita las `validacion` de las propuestas que la última extracción de su documento ya no hizo (EBI-156)."""
    if all(t.revision_unidad == 1 for t in trabajos):  # sin reextracciones no hay ninguna
        return trabajos
    requisitos, _ = contenedor.requisitos.listar(licitacion_id, owner_id=owner_id, limite=None)
    fuera = {x.requisito.id for x in requisitos if not x.requisito.en_ultima_extraccion}
    return [t for t in trabajos if t.etapa is not Etapa.validacion or t.unidad_id not in fuera]


def obtener_avance_de(
    contenedor: Contenedor,
    ambito: Ambito,
    ambito_id: UUID,
    *,
    tipo_propietario: TipoPropietario,
    owner_id: OwnerId,
    si_no_coincide: str | None,
) -> ResultadoAvance:
    """Avance del ámbito y su ETag, contando solo los trabajos de ese propietario (ADR-008 §3.4). Es el que usan las rutas.

    Lanza `AmbitoNoEncontrado` si el propietario no tiene trabajos en el ámbito: no existe, o es de otro.
    """
    trabajos = contenedor.trabajos.listar_ambito(
        ambito, ambito_id, tipo_propietario=tipo_propietario, owner_id=owner_id
    )
    con_rol_fijado: set[UUID] = set()
    if ambito is Ambito.licitacion:
        documentos = contenedor.documentos.listar(ambito_id, owner_id=owner_id)
        con_rol_fijado = {d.id for d in documentos if d.clasificacion.rol_usuario is not None}
        trabajos = _sin_validaciones_que_no_cuentan(contenedor, ambito_id, trabajos, owner_id=owner_id)
    return _resultado(ambito, ambito_id, trabajos, si_no_coincide, con_rol_fijado)


def obtener_avance(
    contenedor: Contenedor, ambito: Ambito, ambito_id: UUID, *, si_no_coincide: str | None
) -> ResultadoAvance:
    """Avance del ámbito con la firma del `design.md`, sin propietario: solo para pruebas y herramientas internas.

    Ninguna ruta lo llama (una prueba lo comprueba): las rutas usan `obtener_avance_de`.
    Lanza `AmbitoNoEncontrado` si no hay trabajos.
    """
    trabajos = contenedor.trabajos.listar_ambito_global(ambito, ambito_id)
    return _resultado(ambito, ambito_id, trabajos, si_no_coincide)
