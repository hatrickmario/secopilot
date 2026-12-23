"""Etapa `validacion` en el servicio, con almacenes en memoria y `ClienteSimulado` (change `validar-requisitos`)."""

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.requisitos import EstadoRevision, Requisito, para_empresa
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import consultar_ejecucion, ultima_ejecucion_id
from secopilot.servicios.licitaciones import LicitacionInexistente
from secopilot.servicios.requisitos import obtener_requisito
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.rutas import RAIZ
from tests.unitarias.publicar import publicar_en_almacen
from tests.unitarias.test_almacen_trabajos_memoria import Reloj
from tests.unitarias.test_extraccion_servicio import (
    AHORA,
    LINEA,
    _adjuntar,
    _documento,
    _licitacion,
    _propuesta,
    _requisitos,
    _salida,
    _trabajo,
)

OTRA = "SINT El proponente debe aportar la oferta."
SI = {"respalda": True, "motivo": "SINT lo exige"}
NO = {"respalda": False, "motivo": "SINT el tipo no se desprende"}


def _contenedor(*respuestas: str | dict[str, Any], **extra: Any) -> Contenedor:
    cliente = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    return Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion"}, cliente_modelo=cliente, **extra)


def _preparar(contenedor: Contenedor) -> tuple[UUID, UUID]:
    licitacion_id = _licitacion(contenedor)
    return licitacion_id, _adjuntar(contenedor, licitacion_id, pliego_sint(1, f"{LINEA}\n{OTRA}"))


def _por_estado(contenedor: Contenedor, licitacion_id: UUID) -> dict[EstadoRevision, int] | None:
    ejecucion_id = ultima_ejecucion_id(contenedor, licitacion_id)
    assert ejecucion_id is not None
    registro = consultar_ejecucion(contenedor, licitacion_id, ejecucion_id)
    assert registro is not None
    return next(e.por_estado for e in registro.etapas if e.etapa is Etapa.validacion)


def _unico(contenedor: Contenedor, licitacion_id: UUID) -> Requisito:
    (requisito,), _ = _requisitos(contenedor, licitacion_id)
    return requisito


def test_cada_requisito_tiene_su_trabajo_y_queda_con_su_estado_y_motivo() -> None:
    contenedor = _contenedor(_salida(_propuesta(), _propuesta(OTRA)), SI, NO)
    licitacion_id, _ = _preparar(contenedor)

    drenar(contenedor)

    requisitos, _ = _requisitos(contenedor, licitacion_id)
    assert [(r.estado_revision, r.motivo_revision) for r in requisitos] == [
        (EstadoRevision.validado_automaticamente, "SINT lo exige"),
        (EstadoRevision.pendiente_revision, "SINT el tipo no se desprende"),
    ]
    assert _trabajo(contenedor, licitacion_id, Etapa.validacion).version_prompt == "v1"
    assert _por_estado(contenedor, licitacion_id) == {
        EstadoRevision.validado_automaticamente: 1,
        EstadoRevision.pendiente_revision: 1,
    }


@pytest.mark.parametrize(
    ("respuesta", "validados", "pendientes"), [(SI, 1, 0), (NO, 0, 1)], ids=["todos-validados", "todos-pendientes"]
)
def test_un_estado_sin_requisitos_cuenta_cero(respuesta: dict[str, Any], validados: int, pendientes: int) -> None:
    contenedor = _contenedor(_salida(_propuesta()), respuesta)
    licitacion_id, _ = _preparar(contenedor)

    drenar(contenedor)

    assert _por_estado(contenedor, licitacion_id) == {
        EstadoRevision.validado_automaticamente: validados,
        EstadoRevision.pendiente_revision: pendientes,
    }


def test_las_llamadas_de_la_validacion_quedan_en_el_registro_de_la_ejecucion() -> None:
    contenedor = _contenedor(_salida(_propuesta(), _propuesta(OTRA)), SI, NO)
    licitacion_id, _ = _preparar(contenedor)

    drenar(contenedor)

    dueno: Any = {
        "tipo_propietario": _trabajo(contenedor, licitacion_id, Etapa.validacion).tipo_propietario,
        "owner_id": OWNER_ADMINISTRACION,
    }
    ejecucion = contenedor.ejecuciones.ultima(Ambito.licitacion, licitacion_id, **dueno)
    assert ejecucion is not None
    llamadas = contenedor.ejecuciones.listar_llamadas(ejecucion.id, **dueno)
    assert [x.prompt_id for x in llamadas] == ["extraccion", "validacion", "validacion"]


def test_un_fallo_del_modelo_deja_el_requisito_pendiente_y_el_documento_procesado() -> None:
    contenedor = _contenedor(_salida(_propuesta()), "SINT no es JSON", "SINT no es JSON")
    licitacion_id, _ = _preparar(contenedor)

    drenar(contenedor)

    requisito = _unico(contenedor, licitacion_id)
    assert (requisito.estado_revision, requisito.motivo_revision) == (
        EstadoRevision.pendiente_revision,
        "validación fallida",
    )
    trabajo = _trabajo(contenedor, licitacion_id, Etapa.validacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "modelo:json_invalido")
    assert _documento(contenedor, licitacion_id).estado is EstadoDocumento.procesado


def test_un_error_de_infraestructura_agotado_tambien_lo_deja_pendiente() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, _ = _preparar(contenedor)
    drenar(contenedor, etapas={"lectura", "extraccion"})

    class Roto:
        def completar_json(self, peticion: Any) -> Any:
            raise OSError

    contenedor.cliente_modelo = Roto()
    assert _unico(contenedor, licitacion_id).estado_revision is None
    drenar(contenedor)

    assert _trabajo(contenedor, licitacion_id, Etapa.validacion).causa_fallo == "infraestructura:OSError"
    assert _unico(contenedor, licitacion_id).motivo_revision == "validación fallida"


def test_un_worker_muerto_sin_mas_intentos_tambien_lo_deja_pendiente() -> None:
    reloj = Reloj()
    contenedor = _contenedor(_salida(_propuesta()), reloj=reloj)
    licitacion_id, _ = _preparar(contenedor)
    drenar(contenedor, etapas={"lectura", "extraccion"})

    for _intento in range(contenedor.umbrales.intentos_max):
        assert _unico(contenedor, licitacion_id).estado_revision is None
        assert cola.reclamar(contenedor, {Etapa.validacion}) is not None
        reloj.ahora += timedelta(seconds=contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contenedor) == 1

    assert _unico(contenedor, licitacion_id).estado_revision is EstadoRevision.pendiente_revision


def test_un_documento_retirado_no_gasta_llamadas_ni_deja_requisitos_a_la_vista() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, documento_id = _preparar(contenedor)
    drenar(contenedor, etapas={"lectura", "extraccion"})
    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    drenar(contenedor)

    trabajo = _trabajo(contenedor, licitacion_id, Etapa.validacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "validacion:documento_retirado")
    assert _requisitos(contenedor, licitacion_id) == ([], 0)


def test_el_detalle_respeta_quien_puede_ver_la_licitacion() -> None:
    contenedor = _contenedor(_salida(_propuesta()), _salida(_propuesta()), SI, SI)
    borrador, _ = _preparar(contenedor)
    publicada, _ = _preparar(contenedor)
    drenar(contenedor)
    publicar_en_almacen(contenedor, publicada, AHORA)
    del_borrador, de_la_publicada = _unico(contenedor, borrador), _unico(contenedor, publicada)

    visible = obtener_requisito(contenedor, Perfil.EMPRESA, publicada, de_la_publicada.id)
    assert visible is not None
    assert (visible.requisito, visible.documento_nombre) == (para_empresa(de_la_publicada), "SINT-a.pdf")
    assert obtener_requisito(contenedor, Perfil.EMPRESA, publicada, del_borrador.id) is None
    assert obtener_requisito(contenedor, Perfil.ADMINISTRACION, publicada, uuid4()) is None
    with pytest.raises(LicitacionInexistente):
        obtener_requisito(contenedor, Perfil.EMPRESA, borrador, del_borrador.id)


def test_sin_validacion_activa_no_se_encola_nada() -> None:
    cliente = ClienteValidado(
        ClienteSimulado([_salida(_propuesta())]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    contenedor = Contenedor.en_memoria(etapas={"lectura", "extraccion"}, cliente_modelo=cliente)
    licitacion_id, _ = _preparar(contenedor)

    assert drenar(contenedor) == 2
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.etapa for t in trabajos} == {Etapa.lectura, Etapa.extraccion}
    assert _unico(contenedor, licitacion_id).estado_revision is None
