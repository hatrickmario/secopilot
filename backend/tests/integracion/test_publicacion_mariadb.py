"""G2: resolver requisitos y publicar contra MariaDB, con el estado de los documentos de la cola real (EBI-75)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.licitaciones import EstadoLicitacion
from secopilot.dominio.publicacion import CondicionPublicacion
from secopilot.dominio.requisitos import Decision, DecisionExistente, EstadoRevision
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.licitaciones import LicitacionPublicada
from secopilot.servicios.publicacion import PublicacionNoPermitida, publicar_licitacion
from secopilot.servicios.requisitos import confirmar_pendientes, listar_requisitos, resolver_requisito
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.test_extraccion_mariadb import LINEA, _contenedor, _salida
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion

OTRA = "SINT El proponente debe aportar la oferta."
TERCERA = "SINT El proponente debe aportar la garantia."
CUENTA = uuid4()


def test_resolver_y_publicar(fabrica_cola: sessionmaker[Session]) -> None:
    si, no = {"respalda": True, "motivo": "SINT si"}, {"respalda": False, "motivo": "SINT duda"}
    contenedor = _contenedor(fabrica_cola, _salida(LINEA, OTRA, TERCERA), si, no, no, validar=True)
    licitacion_id = _licitacion(contenedor)

    def condiciones() -> list[CondicionPublicacion]:
        with pytest.raises(PublicacionNoPermitida) as error:
            publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
        return error.value.condiciones

    assert condiciones() == [CondicionPublicacion.sin_documentos_vigentes]
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, f"{LINEA}\n{OTRA}\n{TERCERA}")))
    assert condiciones() == [CondicionPublicacion.documentos_en_proceso]
    drenar(contenedor)
    assert condiciones() == [CondicionPublicacion.requisitos_pendientes]

    repositorio = RequisitoRepositorio(fabrica_cola)
    assert repositorio.pendientes(licitacion_id, owner_id=OwnerId(uuid4())) == []
    descartado, _ = repositorio.pendientes(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    resuelto = resolver_requisito(
        contenedor,
        licitacion_id,
        descartado.id,
        owner_id=OWNER_ADMINISTRACION,
        cuenta_id=CUENTA,
        motivo_descarte="SINT no aplica",
    ).requisito
    assert (resuelto.estado_revision, resuelto.motivo_descarte, resuelto.decidido_por) == (
        EstadoRevision.descartado,
        "SINT no aplica",
        CUENTA,
    )
    assert resuelto.decidido_en is not None
    assert resuelto.decidido_en.tzinfo is not None
    assert confirmar_pendientes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION, cuenta_id=CUENTA) == 1

    publicada = publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)

    assert publicada.estado is EstadoLicitacion.publicada
    assert publicada.publicada_en is not None
    with pytest.raises(LicitacionPublicada):
        _adjuntar(contenedor, licitacion_id, ("SINT-b.pdf", pliego_sint(1)))
    visibles = listar_requisitos(contenedor, Perfil.EMPRESA, licitacion_id, limite=50)
    assert visibles is not None
    assert {x.requisito.estado_revision for x in visibles[0]} == {
        EstadoRevision.validado_automaticamente,
        EstadoRevision.confirmado,
    }
    assert visibles[1] == 2
    assert not contenedor.licitaciones.publicar(
        licitacion_id, owner_id=OWNER_ADMINISTRACION, publicada_en=datetime(2026, 12, 16, tzinfo=UTC)
    )


def test_decidir_es_todo_o_nada(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, _salida(LINEA, OTRA))
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, f"{LINEA}\n{OTRA}")))
    drenar(contenedor)
    repositorio = RequisitoRepositorio(fabrica_cola)
    una, otra = (
        Decision(licitacion_id, r.huella, EstadoRevision.confirmado, None, CUENTA, datetime(2026, 12, 16, tzinfo=UTC))
        for r in repositorio.pendientes(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    )
    repositorio.decidir([otra], owner_id=OWNER_ADMINISTRACION)

    with pytest.raises(DecisionExistente):
        repositorio.decidir([una, otra], owner_id=OWNER_ADMINISTRACION)

    assert [r.huella for r in repositorio.pendientes(licitacion_id, owner_id=OWNER_ADMINISTRACION)] == [una.huella]
