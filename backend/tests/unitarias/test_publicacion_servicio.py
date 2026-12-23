"""Resolver requisitos y publicar con almacenes en memoria: las carreras que la API no puede provocar."""

from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.dominio.requisitos import DecisionExistente
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente, LicitacionPublicada
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.servicios.requisitos import (
    RequisitoInexistente,
    TransicionNoValida,
    confirmar_pendientes,
    resolver_requisito,
)
from secopilot.trabajos.worker import drenar
from tests.unitarias.test_extraccion_servicio import _propuesta, _salida
from tests.unitarias.test_validacion_servicio import NO, SI, _contenedor, _preparar, _unico

CUENTA = uuid4()


def _con_requisito(validacion: dict[str, Any]) -> tuple[Contenedor, UUID]:
    contenedor = _contenedor(_salida(_propuesta()), validacion)
    licitacion_id, _ = _preparar(contenedor)
    drenar(contenedor)
    return contenedor, licitacion_id


def _resolver(contenedor: Contenedor, licitacion_id: UUID, requisito_id: UUID) -> None:
    resolver_requisito(contenedor, licitacion_id, requisito_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=CUENTA)


def test_si_otra_peticion_decide_a_la_vez_no_se_pisa(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, licitacion_id = _con_requisito(NO)

    def decidir(*_: Any, **__: Any) -> None:
        raise DecisionExistente

    monkeypatch.setattr(contenedor.requisitos, "decidir", decidir)

    with pytest.raises(TransicionNoValida):
        _resolver(contenedor, licitacion_id, _unico(contenedor, licitacion_id).id)
    with pytest.raises(TransicionNoValida):
        confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=CUENTA)


def test_el_almacen_guarda_todas_las_decisiones_o_ninguna() -> None:
    contenedor, licitacion_id = _con_requisito(NO)
    requisito = _unico(contenedor, licitacion_id)
    _resolver(contenedor, licitacion_id, requisito.id)

    with pytest.raises(TransicionNoValida):
        _resolver(contenedor, licitacion_id, requisito.id)
    assert confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=uuid4()) == 0
    assert _unico(contenedor, licitacion_id).decidido_por == CUENTA


def test_lo_que_no_existe() -> None:
    contenedor, licitacion_id = _con_requisito(SI)

    with pytest.raises(RequisitoInexistente):
        _resolver(contenedor, licitacion_id, uuid4())
    with pytest.raises(LicitacionInexistente):
        _resolver(contenedor, uuid4(), uuid4())
    with pytest.raises(LicitacionInexistente):
        publicar_licitacion(contenedor, uuid4(), owner_id=OWNER_ADMINISTRACION)


def test_si_otra_peticion_la_publica_a_la_vez_se_informa(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, licitacion_id = _con_requisito(SI)
    monkeypatch.setattr(contenedor.licitaciones, "publicar", lambda *_, **__: ResultadoPublicar.no_es_borrador)

    with pytest.raises(LicitacionPublicada):
        publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
