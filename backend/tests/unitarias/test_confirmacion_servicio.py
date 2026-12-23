"""Confirmación y etapa `valoracion` en memoria: lo que la aceptación no puede provocar por la API (EBI-98)."""

import io
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cumplimiento import EstadoCumplimiento, OrigenResultado, Valoracion
from secopilot.dominio.postulaciones import VERSION_INICIAL, EstadoPostulacion, PostulacionEnviada
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.postulaciones import (
    asociar_evidencias,
    cargar_evidencias,
    confirmar_postulacion,
    listar_resultados,
    obtener_postulacion,
)
from secopilot.servicios.valoracion import ValoradorFijo, valorar_requisito
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_experiencia_sint_a
from tests.unitarias.test_postulaciones_servicio import EMPRESA, _con_postulacion, _pdf


def _con_evidencia() -> tuple[Contenedor, UUID, UUID, UUID]:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    cargadas = cargar_evidencias(contenedor, postulacion_id, requisito_id, [_pdf()], owner_id=EMPRESA)
    drenar(contenedor)
    return contenedor, postulacion_id, requisito_id, cargadas.guardadas[0].documento.documento.id


def _resultado(contenedor: Contenedor, postulacion_id: UUID) -> Any:
    ((_, resultado),), total = listar_resultados(contenedor, postulacion_id, owner_id=EMPRESA, limite=50)
    assert total == 1
    return resultado


def test_si_las_evidencias_cambian_al_confirmar_se_vuelve_a_leer(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, postulacion_id, _, documento_id = _con_evidencia()
    original = contenedor.postulaciones.vinculos
    viejas: list[Any] = [[]]  # la primera lectura todavía no ve la evidencia
    llamadas: list[int] = []

    def vinculos(*a: Any, **k: Any) -> Any:
        llamadas.append(1)
        # 1.ª: el detalle; 2.ª: la lectura que se fija
        return viejas.pop() if len(llamadas) == 2 else original(*a, **k)

    monkeypatch.setattr(contenedor.postulaciones, "vinculos", vinculos)

    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    assert viejas == []
    assert _resultado(contenedor, postulacion_id).documento_ids == (documento_id,)


def test_si_se_quita_una_evidencia_al_confirmar_no_se_fija(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, postulacion_id, requisito_id, _ = _con_evidencia()
    original = contenedor.postulaciones.confirmar
    llamadas: list[int] = []

    def confirmar(*a: Any, **k: Any) -> None:
        if not llamadas:  # otra petición la quita entre la lectura y la confirmación
            asociar_evidencias(contenedor, postulacion_id, requisito_id, [], owner_id=EMPRESA)
        llamadas.append(1)
        original(*a, **k)

    monkeypatch.setattr(contenedor.postulaciones, "confirmar", confirmar)

    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    assert len(llamadas) == 2
    assert _resultado(contenedor, postulacion_id).documento_ids == ()


def _dos_evidencias() -> tuple[Contenedor, UUID, UUID, list[UUID]]:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    archivos = [_pdf(), ArchivoSubido("SINT-b.pdf", io.BytesIO(certificado_experiencia_sint_a()))]
    cargadas = cargar_evidencias(contenedor, postulacion_id, requisito_id, archivos, owner_id=EMPRESA)
    drenar(contenedor)
    return contenedor, postulacion_id, requisito_id, [x.documento.documento.id for x in cargadas.guardadas]


def _antes_de_confirmar(monkeypatch: pytest.MonkeyPatch, contenedor: Contenedor, accion: Callable[[], object]) -> None:
    """`accion` es otra petición que llega entre la lectura y la primera escritura de la confirmación."""
    original = contenedor.postulaciones.confirmar
    pendientes = [accion]

    def confirmar(*a: Any, **k: Any) -> None:
        if pendientes:
            pendientes.pop()()
        original(*a, **k)

    monkeypatch.setattr(contenedor.postulaciones, "confirmar", confirmar)


def test_si_se_reordenan_las_evidencias_al_confirmar_se_fija_el_orden_nuevo(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, postulacion_id, requisito_id, (uno, otro) = _dos_evidencias()
    _antes_de_confirmar(
        monkeypatch,
        contenedor,
        lambda: asociar_evidencias(contenedor, postulacion_id, requisito_id, [otro, uno], owner_id=EMPRESA),
    )

    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    assert _resultado(contenedor, postulacion_id).documento_ids == (otro, uno)


def test_si_se_cambia_un_documento_por_otro_al_confirmar_se_fija_el_nuevo(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, postulacion_id, requisito_id, (uno, otro) = _dos_evidencias()
    asociar_evidencias(contenedor, postulacion_id, requisito_id, [uno], owner_id=EMPRESA)
    _antes_de_confirmar(
        monkeypatch,
        contenedor,
        # Por el repositorio: sin la etapa `indexacion` el servicio no deja asociar un documento nuevo.
        lambda: contenedor.postulaciones.reemplazar(
            postulacion_id, requisito_id, [otro], owner_id=EMPRESA, creado_en=contenedor.reloj()
        ),
    )

    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    assert _resultado(contenedor, postulacion_id).documento_ids == (otro,)


def test_quitar_no_alcanza_a_una_postulacion_confirmada_a_la_vez() -> None:
    contenedor, postulacion_id, requisito_id, documento_id = _con_evidencia()
    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    with pytest.raises(PostulacionEnviada):  # la comprobación previa del servicio no lo vio
        contenedor.postulaciones.reemplazar(
            postulacion_id, requisito_id, [], owner_id=EMPRESA, creado_en=contenedor.reloj()
        )

    (requisito,) = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).requisitos
    assert requisito.evidencias == [documento_id]


def test_no_se_asocia_si_se_confirma_entre_la_comprobacion_y_la_escritura() -> None:
    contenedor, postulacion_id, requisito_id, documento_id = _con_evidencia()
    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)

    with pytest.raises(PostulacionEnviada):
        contenedor.postulaciones.vincular(
            postulacion_id, requisito_id, [documento_id], owner_id=EMPRESA, creado_en=contenedor.reloj()
        )
    detalle = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)
    assert detalle.postulacion.estado is EstadoPostulacion.enviada


def test_el_resultado_del_valorador_se_guarda_con_el_trabajo() -> None:
    contenedor, postulacion_id, requisito_id, _ = _con_evidencia()
    valoracion = Valoracion(EstadoCumplimiento.cumple, "SINT explicación")
    contenedor.valorador = ValoradorFijo({requisito_id: valoracion})
    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)
    contenedor.etapas._activas = None

    assert drenar(contenedor, etapas={"valoracion"}) == 1

    resultado = _resultado(contenedor, postulacion_id)
    assert (resultado.valoracion, resultado.origen) == (valoracion, OrigenResultado.ia)


def test_un_worker_que_muere_sin_intentos_deja_el_requisito_no_analizado() -> None:
    contenedor, postulacion_id, _, _ = _con_evidencia()
    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)
    assert contenedor.trabajos.reclamar({Etapa.valoracion}) is not None

    assert contenedor.trabajos.reencolar_vencidos(-1, 1) == 1

    resultado = _resultado(contenedor, postulacion_id)
    assert resultado.valoracion == Valoracion(EstadoCumplimiento.no_analizado, motivo="infraestructura:LatidoVencido")
    assert resultado.origen is OrigenResultado.regla


def test_un_trabajo_de_un_requisito_no_fijado_falla_sin_reintento() -> None:
    contenedor, postulacion_id, _, _ = _con_evidencia()
    confirmar_postulacion(contenedor, postulacion_id, owner_id=EMPRESA)
    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.postulacion, postulacion_id, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA
    )
    assert (trabajo.estado, trabajo.version_ambito) == (EstadoTrabajo.pendiente, VERSION_INICIAL)

    with pytest.raises(EtapaFallida):
        valorar_requisito(contenedor, replace(trabajo, unidad_id=uuid4()), None)
