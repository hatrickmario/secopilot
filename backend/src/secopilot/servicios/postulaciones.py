"""Postulación de una empresa a una licitación publicada: abrirla, verla y asociarle evidencias (FR-01, FR-27, FR-31).

Todo recibe la empresa: la postulación, los vínculos y los documentos de otra no existen para ella (ADR-008 §3.4).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.cumplimiento import RequisitoFijado, ResultadoAnalisis
from secopilot.dominio.documentos import TipoContenido
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.postulaciones import (
    VERSION_INICIAL,
    EstadoPostulacion,
    EvidenciasCambiadas,
    Postulacion,
    PostulacionEnviada,
    PostulacionExistente,
    es_vinculable,
    evidencias_sin_valorar,
)
from secopilot.dominio.requisitos import ESTADOS_ACTIVOS, Requisito
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, DocumentoConEstado, RechazoArchivo
from secopilot.servicios.ejecuciones import abrir_ejecucion
from secopilot.servicios.licitaciones import LicitacionInexistente
from secopilot.servicios.precedencia import documentos_no_vigentes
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


class EvidenciasEnProceso(Exception):
    """Alguna evidencia vinculada todavía se está leyendo o indexando, y ninguna falló."""


class EvidenciaIlegible(Exception):
    """Alguna evidencia vinculada falló al leerse o al indexarse."""

    def __init__(self, documento_ids: list[UUID]) -> None:
        super().__init__(documento_ids)
        self.documento_ids = documento_ids


@dataclass(frozen=True)
class RequisitoConEvidencias:
    requisito: Requisito
    evidencias: list[UUID]


@dataclass(frozen=True)
class PostulacionConRequisitos:
    """Una postulación con los requisitos activos de documentos vigentes de su licitación y los documentos asociados a cada uno."""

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
    no_vigentes = documentos_no_vigentes(contenedor, postulacion.licitacion_id, owner_id=OWNER_ADMINISTRACION)
    requisitos, _ = contenedor.requisitos.listar(
        postulacion.licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        estados=ESTADOS_ACTIVOS,
        limite=None,
        excluidos=no_vigentes,
        solo_ultima=True,
    )
    evidencias: dict[UUID, list[UUID]] = {}
    for vinculo in contenedor.postulaciones.vinculos(postulacion.id, owner_id=owner_id):
        evidencias.setdefault(vinculo.requisito_id, []).append(vinculo.documento_id)
    return PostulacionConRequisitos(
        postulacion,
        [RequisitoConEvidencias(x.requisito, evidencias.get(x.requisito.id, [])) for x in requisitos],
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
    """Los documentos asociados al requisito de una postulación en borrador.

    `PostulacionInexistente`; `PostulacionEnviada` si ya se confirmó; `RequisitoInexistente` si no está activo.
    """
    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=owner_id)
    if detalle.postulacion.estado is EstadoPostulacion.enviada:
        raise PostulacionEnviada(postulacion_id)
    encontrado = next((x for x in detalle.requisitos if x.requisito.id == requisito_id), None)
    if encontrado is None:
        raise RequisitoInexistente(requisito_id)
    return encontrado.evidencias


def _trabajos_del_repositorio(contenedor: Contenedor, owner_id: OwnerId) -> list[Trabajo]:
    return contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )


def asociar_evidencias(
    contenedor: Contenedor,
    postulacion_id: UUID,
    requisito_id: UUID,
    documento_ids: Sequence[UUID],
    *,
    owner_id: OwnerId,
) -> list[UUID]:
    """Reemplaza las evidencias del requisito por los documentos pedidos y devuelve la lista guardada. Todo o nada.

    Los que salen de la lista se desvinculan y siguen en el repositorio. `DocumentoInexistente` si alguno no es de la
    empresa y `DocumentoNoVinculable` si alguno nuevo no está procesado e indexado.
    """
    pedidos = list(dict.fromkeys(documento_ids))
    while True:
        vinculados = _evidencias(contenedor, postulacion_id, requisito_id, owner_id)
        for documento_id in pedidos:
            if contenedor.documentos_empresa.obtener(documento_id, owner_id=owner_id) is None:
                raise DocumentoInexistente(documento_id)
        nuevos = [d for d in pedidos if d not in vinculados]
        trabajos = _trabajos_del_repositorio(contenedor, owner_id)
        for documento_id in nuevos:
            propios = [t for t in trabajos if t.unidad_id == documento_id]
            documento = contenedor.documentos_empresa.obtener(documento_id, owner_id=owner_id)
            es_zip = documento is not None and documento.tipo_contenido is TipoContenido.zip
            if es_zip or not es_vinculable(propios):
                raise DocumentoNoVinculable(documento_id, estado_documento(propios))
        try:
            contenedor.postulaciones.reemplazar(
                postulacion_id,
                requisito_id,
                pedidos,
                owner_id=owner_id,
                creado_en=contenedor.reloj(),
                conservados=[d for d in pedidos if d in vinculados],
            )
        except EvidenciasCambiadas:  # otra petición quitó uno que no se validó por estar ya vinculado
            continue
        return pedidos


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
    resultado = cargar(contenedor, archivos, owner_id=owner_id, admite_zip=False)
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


def confirmar_postulacion(contenedor: Contenedor, postulacion_id: UUID, *, owner_id: OwnerId) -> UUID:
    """Fija los requisitos activos y sus evidencias, deja la postulación `enviada` y encola una valoración por requisito.

    Devuelve la ejecución del análisis. `PostulacionInexistente`, `PostulacionEnviada` si ya se confirmó,
    `EvidenciaIlegible` si alguna evidencia falló o `EvidenciasEnProceso` si alguna aún no está `procesado`.
    """
    while True:
        detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=owner_id)
        if detalle.postulacion.estado is EstadoPostulacion.enviada:
            raise PostulacionEnviada(postulacion_id)
        vinculos = contenedor.postulaciones.vinculos(postulacion_id, owner_id=owner_id)
        trabajos = _trabajos_del_repositorio(contenedor, owner_id)
        impedimento = evidencias_sin_valorar(
            {v.documento_id: estado_documento([t for t in trabajos if t.unidad_id == v.documento_id]) for v in vinculos}
        )
        if impedimento is not None:
            if impedimento.ilegibles:
                raise EvidenciaIlegible(impedimento.ilegibles)
            raise EvidenciasEnProceso(postulacion_id)
        ejecucion_id = abrir_ejecucion(contenedor, _valoracion(contenedor, postulacion_id, postulacion_id, owner_id))
        requisitos = [x.requisito for x in detalle.requisitos]
        try:
            contenedor.postulaciones.confirmar(
                postulacion_id,
                [RequisitoFijado.de(r) for r in requisitos],
                vinculos,
                [_valoracion(contenedor, postulacion_id, r.id, owner_id) for r in requisitos],
                owner_id=owner_id,
                version_analisis=VERSION_INICIAL,
                confirmada_en=contenedor.reloj(),
            )
        except EvidenciasCambiadas:  # otra petición asoció o quitó una evidencia entre la lectura y la confirmación
            continue
        return ejecucion_id


def _valoracion(contenedor: Contenedor, postulacion_id: UUID, unidad_id: UUID, owner_id: OwnerId) -> NuevoTrabajo:
    return NuevoTrabajo(
        tipo_propietario=TipoPropietario.empresa,
        owner_id=owner_id,
        ambito=Ambito.postulacion,
        ambito_id=postulacion_id,
        etapa=Etapa.valoracion,
        unidad_id=unidad_id,
        version_prompt=contenedor.etapas.version_prompt(Etapa.valoracion),
        version_ambito=VERSION_INICIAL,
    )


def listar_resultados(
    contenedor: Contenedor, postulacion_id: UUID, *, owner_id: OwnerId, limite: int, desplazamiento: int = 0
) -> tuple[list[tuple[Requisito, ResultadoAnalisis]], int]:
    """Cada requisito fijado con su resultado, y cuántos hay en total. Vacío si la postulación no se ha confirmado.

    Los requisitos salen de la licitación, que publicada es de solo lectura. `PostulacionInexistente` si no es suya.
    """
    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=owner_id)
    # Sin filtrar por vigencia: se muestra todo lo que fijó la confirmación.
    requisitos, _ = contenedor.requisitos.listar(
        detalle.postulacion.licitacion_id, owner_id=OWNER_ADMINISTRACION, estados=ESTADOS_ACTIVOS, limite=None
    )
    por_id = {x.requisito.id: x.requisito for x in requisitos}
    resultados, total = contenedor.postulaciones.resultados(
        postulacion_id,
        version_analisis=VERSION_INICIAL,
        owner_id=owner_id,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    return [(por_id[x.fijado.requisito_id], x) for x in resultados], total
