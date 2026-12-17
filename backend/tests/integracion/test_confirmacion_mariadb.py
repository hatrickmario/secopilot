"""G2: confirmar una postulación y valorar sus requisitos con la cola real sobre MariaDB (EBI-98)."""

import io
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.cumplimiento import Cita, EstadoCumplimiento, OrigenResultado, Valoracion
from secopilot.dominio.postulaciones import EstadoPostulacion, EvidenciasCambiadas, PostulacionEnviada
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.postulaciones import (
    EvidenciasEnProceso,
    abrir_postulacion,
    asociar_evidencias,
    cargar_evidencias,
    confirmar_postulacion,
    listar_resultados,
    obtener_postulacion,
)
from secopilot.servicios.valoracion import ValoradorFijo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a
from tests.integracion.test_postulaciones_mariadb import _contenedor, _publicada


def _preparada(fabrica: sessionmaker[Session], empresa: OwnerId) -> tuple[Contenedor, UUID, list[UUID], UUID]:
    """Una postulación con dos requisitos y una evidencia sin procesar en el primero."""
    contenedor = _contenedor(fabrica)
    detalle, _ = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=empresa)
    requisitos = [x.requisito.id for x in detalle.requisitos]
    cargadas = cargar_evidencias(
        contenedor,
        detalle.postulacion.id,
        requisitos[0],
        [ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a()))],
        owner_id=empresa,
    )
    return contenedor, detalle.postulacion.id, requisitos, cargadas.guardadas[0].documento.documento.id


def test_confirmar_fija_encola_y_la_valoracion_se_guarda_con_el_trabajo(fabrica_cola: sessionmaker[Session]) -> None:
    empresa = OwnerId(uuid4())
    contenedor, postulacion_id, requisitos, documento_id = _preparada(fabrica_cola, empresa)
    with pytest.raises(EvidenciasEnProceso):
        confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)
    drenar(contenedor)
    valoracion = Valoracion(
        EstadoCumplimiento.cumple, "SINT explicación", Cita(documento_id, 1, "SINT ñandú"), confianza=0.75
    )
    contenedor.valorador = ValoradorFijo({requisitos[0]: valoracion})

    confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)

    pendientes, total = listar_resultados(contenedor, postulacion_id, owner_id=empresa, limite=50)
    assert total == 2
    assert [(x.documento_ids, x.valoracion) for _, x in pendientes] == [((documento_id,), None), ((), None)]
    with pytest.raises(PostulacionEnviada):
        confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)
    with pytest.raises(PostulacionEnviada):
        asociar_evidencias(contenedor, postulacion_id, requisitos[1], [documento_id], owner_id=empresa)
    with pytest.raises(PostulacionEnviada):  # también si la comprobación previa no lo vio
        contenedor.postulaciones.vincular(
            postulacion_id, requisitos[1], [documento_id], owner_id=empresa, creado_en=contenedor.reloj()
        )

    contenedor.etapas._activas = None
    assert drenar(contenedor, etapas={"valoracion"}) == 2

    ((_, primero), (_, segundo)), _ = listar_resultados(contenedor, postulacion_id, owner_id=empresa, limite=50)
    assert (primero.valoracion, primero.origen) == (valoracion, OrigenResultado.ia)
    assert (segundo.valoracion, segundo.origen) == (
        Valoracion(EstadoCumplimiento.sin_evidencia),
        OrigenResultado.regla,
    )
    ultima, total = listar_resultados(contenedor, postulacion_id, owner_id=empresa, limite=1, desplazamiento=1)
    assert ([x for _, x in ultima], total) == ([segundo], 2)
    ajenos = contenedor.postulaciones.resultados(
        postulacion_id, version_analisis=1, owner_id=OwnerId(uuid4()), limite=50
    )
    assert ajenos == ([], 0)


def test_un_fallo_del_valorador_deja_no_analizado(fabrica_cola: sessionmaker[Session]) -> None:
    empresa = OwnerId(uuid4())
    contenedor, postulacion_id, _, _ = _preparada(fabrica_cola, empresa)
    drenar(contenedor)
    confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)
    contenedor.etapas._activas = None
    drenar(contenedor, etapas={"valoracion"})

    ((_, primero), _), _ = listar_resultados(contenedor, postulacion_id, owner_id=empresa, limite=50)

    assert primero.valoracion == Valoracion(EstadoCumplimiento.no_analizado, motivo="modelo:sin_valoracion")
    assert primero.origen is OrigenResultado.regla


def test_si_las_evidencias_no_son_las_leidas_no_se_confirma_nada(fabrica_cola: sessionmaker[Session]) -> None:
    empresa = OwnerId(uuid4())
    contenedor, postulacion_id, _, _ = _preparada(fabrica_cola, empresa)

    with pytest.raises(EvidenciasCambiadas):
        contenedor.postulaciones.confirmar(
            postulacion_id, [], [], [], owner_id=empresa, version_analisis=1, confirmada_en=contenedor.reloj()
        )

    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=empresa)
    assert detalle.postulacion.estado is EstadoPostulacion.borrador
