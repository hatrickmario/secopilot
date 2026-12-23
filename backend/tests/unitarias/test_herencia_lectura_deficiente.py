"""La marca «Lectura deficiente» en `Documento` y `Requisito`, y lo que hereda la propuesta (change `calidad-lectura`)."""

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from secopilot.api.app import crear_app
from secopilot.contrato.documentos import CalidadPagina, Documento
from secopilot.dominio.bloques import ResumenLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.requisitos import Requisito, para_empresa
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.requisitos import RequisitoFila, a_requisito, valores_de_requisitos
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.requisitos import confirmar_pendientes, listar_requisitos
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.rutas import RAIZ
from tests.unitarias.publicar import publicar_en_almacen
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
from tests.unitarias.test_persistencia_requisitos import _resultado
from tests.unitarias.test_postulaciones_servicio import EMPRESA, _con_postulacion

# Seis palabras ilegibles. En una página con `LINEA` y el pie de la fábrica, la calidad es 0,647.
BORROSA = "xz qk zzt\nxz qk zzt"


def _contenedor(*respuestas: str | dict[str, Any]) -> Contenedor:
    cliente = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    return Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion"}, cliente_modelo=cliente)


def _con_umbral(contenedor: Contenedor, umbral: float) -> None:
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"calidad_lectura_umbral": umbral})


def _extraido(contenedor: Contenedor, texto: str = f"{LINEA}\n{BORROSA}") -> tuple[UUID, Requisito]:
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(1, texto))
    drenar(contenedor)
    (requisito,), _ = _requisitos(contenedor, licitacion_id)
    return licitacion_id, requisito


def test_el_documento_trae_su_calidad_y_las_paginas_bajo_el_umbral() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, _ = _extraido(contenedor)
    listado = _documento(contenedor, licitacion_id)
    lectura = ResumenLectura(3, (2,), calidades=(0.9, None, 0.5))

    documento = Documento.desde_dominio(listado.documento, listado.estado, lectura, umbral_calidad=0.8)

    assert documento.calidad == 0.5
    assert documento.calidades == [
        CalidadPagina(pagina=1, calidad=0.9),
        CalidadPagina(pagina=2, calidad=None),
        CalidadPagina(pagina=3, calidad=0.5),
    ]
    assert documento.paginas_lectura_deficiente == [3]


def test_sin_leer_o_leido_antes_de_la_calidad_los_tres_campos_son_nulos() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, _ = _extraido(contenedor)
    listado = _documento(contenedor, licitacion_id)

    for lectura in (None, ResumenLectura(3, ())):
        documento = Documento.desde_dominio(listado.documento, listado.estado, lectura, umbral_calidad=0.8)
        assert (documento.calidad, documento.calidades, documento.paginas_lectura_deficiente) == (None, None, None)


def test_la_propuesta_de_una_pagina_deficiente_queda_pendiente_sin_llamar_al_validador() -> None:
    contenedor = _contenedor(_salida(_propuesta()))  # una sola respuesta: validar fallaría

    licitacion_id, requisito = _extraido(contenedor)

    assert requisito.lectura_deficiente
    assert (requisito.estado_revision, requisito.motivo_revision) == ("pendiente_revision", "lectura_deficiente")
    trabajo = _trabajo(contenedor, licitacion_id, Etapa.validacion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.hecho, None)
    dueno: Any = {"tipo_propietario": TipoPropietario.administracion, "owner_id": OWNER_ADMINISTRACION}
    ejecucion = contenedor.ejecuciones.ultima(Ambito.licitacion, licitacion_id, **dueno)
    assert ejecucion is not None
    assert [x.prompt_id for x in contenedor.ejecuciones.listar_llamadas(ejecucion.id, **dueno)] == ["extraccion"]
    assert not cola.reclamar(contenedor, {Etapa.validacion})


def test_el_umbral_que_marca_la_propuesta_es_el_de_la_extraccion() -> None:
    contenedor = _contenedor(_salida(_propuesta()), {"respalda": True, "motivo": "SINT"})
    _con_umbral(contenedor, 0.4)  # la página vale 0,647: no está por debajo

    licitacion_id, requisito = _extraido(contenedor)
    _con_umbral(contenedor, 0.9)

    assert not requisito.lectura_deficiente
    (despues,), _ = _requisitos(contenedor, licitacion_id)
    assert not despues.lectura_deficiente


def test_la_propuesta_deficiente_se_confirma_como_las_demas_y_la_empresa_no_ve_la_marca() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, requisito = _extraido(contenedor)

    assert confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=uuid4()) == 1

    encontrados = listar_requisitos(contenedor, Perfil.ADMINISTRACION, licitacion_id, limite=10)
    assert encontrados is not None
    (confirmado,) = [x.requisito for x in encontrados[0]]
    assert (confirmado.estado_revision, confirmado.lectura_deficiente) == ("confirmado", True)
    assert confirmado.id == requisito.id
    visible = para_empresa(confirmado)
    assert (visible.lectura_deficiente, visible.motivo_revision) == (False, None)


def _cliente_empresa(contenedor: Contenedor, empresa_id: UUID) -> TestClient:
    contenedor.crear_cuenta("SINT-A", "SINT-clave", "empresa", empresa_id=empresa_id)
    cliente = TestClient(crear_app(contenedor), headers={"X-Requested-With": "secopilot-web"})
    assert cliente.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": "SINT-clave"}).status_code == 200
    return cliente


def test_extraer_desde_una_lectura_anterior_a_la_calidad_no_marca_y_valida(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _contenedor(_salida(_propuesta()), {"respalda": True, "motivo": "SINT"})
    resumen = contenedor.bloques.resumen

    def anterior(*args: Any, **kwargs: Any) -> ResumenLectura | None:
        lectura = resumen(*args, **kwargs)
        return None if lectura is None else replace(lectura, calidades=None)

    monkeypatch.setattr(contenedor.bloques, "resumen", anterior)

    _, requisito = _extraido(contenedor)

    assert not requisito.lectura_deficiente
    assert (requisito.estado_revision, requisito.motivo_revision) == ("validado_automaticamente", "SINT")


def test_la_empresa_no_ve_la_marca_en_el_detalle_del_requisito() -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id, requisito = _extraido(contenedor)
    confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=uuid4())
    assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
    cliente = _cliente_empresa(contenedor, uuid4())

    detalle = cliente.get(f"/api/v1/licitaciones/{licitacion_id}/requisitos/{requisito.id}")

    assert detalle.status_code == 200
    assert (detalle.json()["lectura_deficiente"], detalle.json()["motivo_revision"]) == (False, None)


def test_el_repositorio_y_las_evidencias_marcan_con_el_umbral_vigente() -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    cliente = _cliente_empresa(contenedor, EMPRESA)
    pdf = pliego_sint(1, f"{LINEA}\n{BORROSA}")
    archivos = [("archivos", ("SINT-a.pdf", pdf, "application/pdf"))]
    repositorio = "/api/v1/repositorio/documentos"
    evidencias = f"/api/v1/postulaciones/{postulacion_id}/requisitos/{requisito_id}/evidencias"
    assert cliente.post(repositorio, files=archivos).status_code == 201
    drenar(contenedor)

    for umbral, marcadas in ((0.6, []), (0.9, [1])):
        _con_umbral(contenedor, umbral)
        (listado,) = [d for d in cliente.get(repositorio).json()["elementos"] if d["nombre"] == "SINT-a.pdf"]
        (evidencia,) = cliente.post(evidencias, files=archivos).json()["guardados"]
        assert (listado["calidad"], listado["paginas_lectura_deficiente"]) == (0.647, marcadas)
        assert (evidencia["existente"], evidencia["paginas_lectura_deficiente"]) == (True, marcadas)


def test_la_marca_se_guarda_con_el_requisito_y_una_fila_antigua_no_la_tiene() -> None:
    resultado = _resultado(1)
    marcado = replace(resultado, requisitos=(replace(resultado.requisitos[0], lectura_deficiente=True),))
    (fila,) = valores_de_requisitos(marcado)
    fila.pop("orden")

    assert fila["lectura_deficiente"] is True
    assert a_requisito(RequisitoFila(**fila)).lectura_deficiente is True
    del fila["lectura_deficiente"]
    assert a_requisito(RequisitoFila(**fila)).lectura_deficiente is False
