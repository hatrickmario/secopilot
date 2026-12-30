"""Reextraer un documento (EBI-156): lo que la aceptación no mira."""

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.documentos import DocumentoEnProceso, DocumentoNoReextraible, Vigencia
from secopilot.dominio.licitaciones import LicitacionPublicada
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    EstadoRevision,
    Requisito,
    ResultadoExtraccion,
    TipoRequisito,
    huella_requisito,
)
from secopilot.dominio.revision import ResultadoValidacion
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.servicios.avance import obtener_avance
from secopilot.servicios.documentos import reextraer_documento
from secopilot.servicios.memoria import AlmacenTrabajosMemoria
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.servicios.trabajos import TrabajoNoFallido, reintentar_trabajo
from secopilot.trabajos.cola import cerrar, reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.zip import zip_sint
from tests.unitarias.test_operar_documentos_servicio import ADMIN, _Montaje, _pdf


def _reextraer(montaje: _Montaje, documento_id: UUID) -> Any:
    return reextraer_documento(montaje.contenedor, montaje.id, documento_id, owner_id=ADMIN)


def _de_revision(montaje: _Montaje, revision: int) -> list[Trabajo]:
    return [t for t in montaje.trabajos() if t.revision_unidad == revision]


def _requisito(documento_id: UUID, texto: str = "SINT cita") -> Requisito:
    return Requisito(
        uuid4(),
        documento_id,
        texto,
        1,
        uuid4(),
        TipoRequisito.habilitante,
        CategoriaRequisito.documental,
        huella_requisito(documento_id, 1, texto),
        texto,
        "p. 1",
    )


def _extraccion(montaje: _Montaje, documento_id: UUID, revision: int, *requisitos: Requisito) -> ResultadoExtraccion:
    return ResultadoExtraccion(
        TipoPropietario.administracion, ADMIN, montaje.id, documento_id, requisitos, 0, revision=revision
    )


def _cerrar_extraccion(montaje: _Montaje, resultado: ResultadoExtraccion) -> None:
    trabajo = montaje.contenedor.trabajos.reclamar({Etapa.extraccion})
    assert trabajo is not None
    cerrar(montaje.contenedor, trabajo, EstadoTrabajo.hecho, resultado=resultado)


def _requisitos(montaje: _Montaje) -> list[Requisito]:
    elementos, _ = montaje.contenedor.requisitos.listar(montaje.id, owner_id=ADMIN, limite=None)
    return [x.requisito for x in elementos]


def test_el_almacen_comprueba_de_nuevo_y_no_sube_dos_revisiones() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    lectura = NuevoTrabajo(
        TipoPropietario.administracion, ADMIN, Ambito.licitacion, montaje.id, Etapa.lectura, documento
    )

    assert montaje.contenedor.trabajos.reextraer(lectura) == 2
    with pytest.raises(DocumentoEnProceso):
        montaje.contenedor.trabajos.reextraer(lectura)

    assert montaje.estado(documento).documento.revision == 2


def test_si_falla_el_encolado_no_cambia_la_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    assert isinstance(montaje.contenedor.trabajos, AlmacenTrabajosMemoria)

    def fallar(nuevo: NuevoTrabajo) -> UUID:
        raise RuntimeError("SINT sin base de datos")

    monkeypatch.setattr(montaje.contenedor.trabajos, "_insertar", fallar)
    with pytest.raises(RuntimeError):
        _reextraer(montaje, documento)

    assert montaje.estado(documento).documento.revision == 1
    assert [t.revision_unidad for t in montaje.trabajos()] == [1]


def test_un_zip_no_se_reextrae() -> None:
    montaje = _Montaje("lectura")
    contenedor_zip = montaje.adjuntar("SINT.zip", zip_sint({"SINT-a.pdf": _pdf()}))

    with pytest.raises(DocumentoNoReextraible):  # también antes de expandirse
        _reextraer(montaje, contenedor_zip)


def test_la_reconciliacion_encola_la_lectura_de_la_revision_actual() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor)
    montaje.contenedor.documentos.fijar_revision(documento, 2)  # type: ignore[attr-defined]

    assert reconciliar_documentos_sin_trabajo(montaje.contenedor) == 1
    assert [(t.etapa, t.unidad_id) for t in _de_revision(montaje, 2)] == [(Etapa.lectura, documento)]
    assert reconciliar_documentos_sin_trabajo(montaje.contenedor) == 0


def test_la_extraccion_de_una_revision_anterior_se_omite() -> None:
    montaje = _Montaje("lectura", "extraccion", "validacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor, etapas={"lectura"})
    montaje.contenedor.documentos.fijar_revision(documento, 2)  # type: ignore[attr-defined]

    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 1, _requisito(documento)))

    assert _requisitos(montaje) == []
    assert [t.etapa for t in montaje.trabajos()] == [Etapa.lectura], "sin trabajo ni validaciones que encadenar"


@pytest.mark.parametrize("estado", [EstadoTrabajo.hecho, EstadoTrabajo.fallido])
def test_la_validacion_de_una_extraccion_anterior_no_pisa_la_fila_reescrita(estado: EstadoTrabajo) -> None:
    montaje = _Montaje("lectura", "extraccion", "validacion")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    drenar(montaje.contenedor, etapas={"lectura"})
    propuesta = _requisito(documento)
    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 1, propuesta))
    vieja = montaje.contenedor.trabajos.reclamar({Etapa.validacion})
    assert vieja is not None
    _reextraer(montaje, documento)
    drenar(montaje.contenedor, etapas={"lectura"})
    _cerrar_extraccion(montaje, _extraccion(montaje, documento, 2, replace(propuesta, id=uuid4())))

    resultado = ResultadoValidacion(
        TipoPropietario.administracion,
        ADMIN,
        montaje.id,
        documento,
        propuesta.id,
        EstadoRevision.validado_automaticamente,
        "SINT",
    )
    cerrar(montaje.contenedor, vieja, estado, "modelo:SINT", resultado if estado is EstadoTrabajo.hecho else None)

    (fila,) = _requisitos(montaje)
    assert (fila.id, fila.revision_extraccion) == (propuesta.id, 2), "conserva el id que ya tenía"
    assert (fila.estado_revision, fila.motivo_revision) == (None, None)


def test_una_relectura_de_un_documento_sustituido_no_escribe_en_una_publicada() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    vigente = montaje.adjuntar("SINT-otro.pdf", _pdf("SINT dos"))
    drenar(montaje.contenedor)
    montaje.contenedor.documentos.corregir(
        documento, {"vigencia": Vigencia.sustituido}, licitacion_id=montaje.id, owner_id=ADMIN
    )
    bloques, _ = montaje.contenedor.bloques.listar(documento, ambito_id=montaje.id, owner_id=ADMIN, limite=50)
    _reextraer(montaje, documento)

    publicar_licitacion(montaje.contenedor, montaje.id, owner_id=ADMIN)  # no está vigente: no la impide
    drenar(montaje.contenedor)

    despues, _ = montaje.contenedor.bloques.listar(documento, ambito_id=montaje.id, owner_id=ADMIN, limite=50)
    assert despues == bloques
    assert {t.estado for t in montaje.trabajos()} == {EstadoTrabajo.hecho}
    assert vigente != documento
    with pytest.raises(LicitacionPublicada):
        _reextraer(montaje, documento)


def test_reintentar_el_trabajo_de_una_revision_anterior_y_el_avance_no_lo_cuenta() -> None:
    montaje = _Montaje("lectura")
    documento = montaje.adjuntar("SINT.pdf", _pdf())
    montaje.fallar(Etapa.lectura)
    (fallido,) = montaje.trabajos()
    _reextraer(montaje, documento)

    with pytest.raises(TrabajoNoFallido):
        reintentar_trabajo(montaje.contenedor, montaje.id, fallido.id, owner_id=ADMIN)
    almacen = montaje.contenedor.trabajos
    assert almacen.reabrir(fallido.id, ambito_id=montaje.id, documento_id=documento, owner_id=ADMIN) is None

    avance = obtener_avance(montaje.contenedor, Ambito.licitacion, montaje.id, si_no_coincide=None).avance
    assert avance is not None
    (lectura,) = avance.etapas
    assert (lectura.total, lectura.fallido, lectura.pendiente) == (1, 0, 1)
