"""Postulación de una empresa a una licitación publicada: abrirla, verla y asociarle evidencias (FR-01, FR-27, FR-31).

Todo recibe la empresa: la postulación, los vínculos y los documentos de otra no existen para ella (ADR-008 §3.4).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.postulaciones import (
    EstadoPostulacion,
    Postulacion,
    PostulacionExistente,
    es_vinculable,
    quita_evidencias,
)
from secopilot.dominio.requisitos import ESTADOS_ACTIVOS, Requisito
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, TipoPropietario, estado_documento
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, DocumentoConEstado, RechazoArchivo
from secopilot.servicios.licitaciones import LicitacionInexistente
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.servicios.requisitos import RequisitoInexistente


class PostulacionInexistente(Exception):
    """La postulación no existe o es de otra empresa."""


class DocumentoInexistente(Exception):
    """El documento no existe o es de otra empresa."""


class DocumentoNoVinculable(Exception):
    """El documento todavía no está procesado e indexado, o falló."""

    def __init__(self, documento_id: UUID, estado: EstadoDocumento) -> None:
        super().__init__(str(documento_id))
        self.estado = estado


class QuitarNoDisponible(Exception):
    """La lista deja fuera una evidencia ya vinculada."""


@dataclass(frozen=True)
class RequisitoConEvidencias:
    requisito: Requisito
    evidencias: list[UUID]


@dataclass(frozen=True)
class PostulacionConRequisitos:
    """Una postulación con los requisitos activos de su licitación y los documentos asociados a cada uno."""

    postulacion: Postulacion
    requisitos: list[RequisitoConEvidencias]

    @property
    def sin_evidencia(self) -> int:
        return sum(1 for x in self.requisitos if not x.evidencias)


@dataclass(frozen=True)
class EvidenciaGuardada:
    documento: DocumentoConEstado
    existente: bool  # ya estaba en el repositorio


@dataclass(frozen=True)
class ResultadoEvidencias:
    guardadas: list[EvidenciaGuardada]
    rechazadas: list[RechazoArchivo]


def _con_requisitos(contenedor: Contenedor, postulacion: Postulacion, owner_id: OwnerId) -> PostulacionConRequisitos:
    requisitos, _ = contenedor.requisitos.listar(
        postulacion.licitacion_id, owner_id=OWNER_ADMINISTRACION, estados=ESTADOS_ACTIVOS, limite=None
    )
    evidencias: dict[UUID, list[UUID]] = {}
    for vinculo in contenedor.postulaciones.vinculos(postulacion.id, owner_id=owner_id):
        evidencias.setdefault(vinculo.requisito_id, []).append(vinculo.documento_id)
    return PostulacionConRequisitos(
        postulacion, [RequisitoConEvidencias(r, evidencias.get(r.id, [])) for r in requisitos]
    )


def abrir_postulacion(
    contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId
) -> tuple[PostulacionConRequisitos, bool]:
    """Crea la postulación de la empresa en `borrador` o recupera la que ya tiene; el `bool` dice si se creó.

    `LicitacionInexistente` si la licitación no existe o no está publicada.
    """
    if contenedor.catalogo.obtener(licitacion_id) is None:
        raise LicitacionInexistente(licitacion_id)
    existente = contenedor.postulaciones.obtener_por_licitacion(licitacion_id, owner_id=owner_id)
    if existente is not None:
        return _con_requisitos(contenedor, existente, owner_id), False
    postulacion = Postulacion(uuid4(), licitacion_id, EstadoPostulacion.borrador, en_utc(contenedor.reloj()))
    try:
        contenedor.postulaciones.crear(postulacion, owner_id=owner_id)
    except PostulacionExistente:  # otra petición la abrió entre la consulta y la inserción
        existente = contenedor.postulaciones.obtener_por_licitacion(licitacion_id, owner_id=owner_id)
        assert existente is not None  # noqa: S101 - la excepción garantiza que existe
        return _con_requisitos(contenedor, existente, owner_id), False
    return _con_requisitos(contenedor, postulacion, owner_id), True


def listar_postulaciones(contenedor: Contenedor, *, owner_id: OwnerId) -> list[PostulacionConRequisitos]:
    """Las postulaciones de la empresa por orden de creación."""
    return [_con_requisitos(contenedor, p, owner_id) for p in contenedor.postulaciones.listar(owner_id=owner_id)]


def obtener_postulacion(contenedor: Contenedor, postulacion_id: UUID, *, owner_id: OwnerId) -> PostulacionConRequisitos:
    """La postulación de la empresa; `PostulacionInexistente` si no existe o es de otra."""
    postulacion = contenedor.postulaciones.obtener(postulacion_id, owner_id=owner_id)
    if postulacion is None:
        raise PostulacionInexistente(postulacion_id)
    return _con_requisitos(contenedor, postulacion, owner_id)


def _evidencias(contenedor: Contenedor, postulacion_id: UUID, requisito_id: UUID, owner_id: OwnerId) -> list[UUID]:
    """Los documentos asociados al requisito. `PostulacionInexistente`, o `RequisitoInexistente` si no está activo."""
    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=owner_id)
    encontrado = next((x for x in detalle.requisitos if x.requisito.id == requisito_id), None)
    if encontrado is None:
        raise RequisitoInexistente(requisito_id)
    return encontrado.evidencias


def asociar_evidencias(
    contenedor: Contenedor,
    postulacion_id: UUID,
    requisito_id: UUID,
    documento_ids: Sequence[UUID],
    *,
    owner_id: OwnerId,
) -> list[UUID]:
    """Deja como evidencias del requisito los documentos pedidos y devuelve la lista guardada. Todo o nada.

    Solo añade: `QuitarNoDisponible` si falta alguno de los vinculados. `DocumentoInexistente` si alguno no es de la
    empresa y `DocumentoNoVinculable` si alguno nuevo no está procesado e indexado.
    """
    vinculados = _evidencias(contenedor, postulacion_id, requisito_id, owner_id)
    pedidos = list(dict.fromkeys(documento_ids))
    for documento_id in pedidos:
        if contenedor.documentos_empresa.obtener(documento_id, owner_id=owner_id) is None:
            raise DocumentoInexistente(documento_id)
    if quita_evidencias(vinculados, pedidos):
        raise QuitarNoDisponible(requisito_id)
    nuevos = [d for d in pedidos if d not in vinculados]
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    for documento_id in nuevos:
        propios = [t for t in trabajos if t.unidad_id == documento_id]
        if not es_vinculable(propios):
            raise DocumentoNoVinculable(documento_id, estado_documento(propios))
    contenedor.postulaciones.vincular(
        postulacion_id, requisito_id, nuevos, owner_id=owner_id, creado_en=contenedor.reloj()
    )
    return _evidencias(contenedor, postulacion_id, requisito_id, owner_id)


def cargar_evidencias(
    contenedor: Contenedor,
    postulacion_id: UUID,
    requisito_id: UUID,
    archivos: Sequence[ArchivoSubido],
    *,
    owner_id: OwnerId,
) -> ResultadoEvidencias:
    """Guarda los archivos en el repositorio de la empresa, como `repositorio.cargar`, y los asocia al requisito.

    Se asocian al momento, aunque falte procesarlos. Un archivo que ya estaba en el repositorio no se rechaza: se
    asocia el documento existente.
    """
    _evidencias(contenedor, postulacion_id, requisito_id, owner_id)  # antes de guardar nada
    resultado = cargar(contenedor, archivos, owner_id=owner_id)
    existentes = {x.existente_id for x in resultado.rechazados if x.existente_id is not None}
    nuevos = {x.documento.id for x in resultado.guardados}
    guardadas = [EvidenciaGuardada(x, existente=False) for x in resultado.guardados]
    if existentes - nuevos:
        guardadas += [
            EvidenciaGuardada(x, existente=True)
            for x in listar_documentos(contenedor, owner_id=owner_id)
            if x.documento.id in existentes - nuevos
        ]
    contenedor.postulaciones.vincular(
        postulacion_id,
        requisito_id,
        [x.documento.documento.id for x in guardadas],
        owner_id=owner_id,
        creado_en=contenedor.reloj(),
    )
    return ResultadoEvidencias(guardadas, [x for x in resultado.rechazados if x.existente_id is None])
