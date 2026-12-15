"""G2: una sola licitación por código y listados por perfil contra MariaDB (change `borrador-desde-secop`)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import ZONA_BOGOTA, EstadoLicitacion, FichaSecop, Licitacion, LicitacionExistente
from secopilot.persistencia.licitaciones import CatalogoPublicado, LicitacionRepositorio

EMPRESA = OwnerId(uuid4())


def _licitacion(codigo: str, estado: EstadoLicitacion = EstadoLicitacion.borrador) -> Licitacion:
    ficha = FichaSecop(
        codigo=codigo,
        nombre=f"Proceso {codigo}",
        descripcion=None,
        referencia="REF",
        entidad="SINT-ENTIDAD",
        fase="Presentación de oferta",
        fecha_cierre=datetime(2027, 1, 15, 10, 0, tzinfo=ZONA_BOGOTA),
        presupuesto_oficial=Decimal(170000000),
        url=f"https://community.secop.gov.co/x?noticeUID={codigo}",
    )
    publicada = datetime(2026, 12, 16, tzinfo=UTC) if estado is EstadoLicitacion.publicada else None
    return Licitacion(uuid4(), codigo, estado, ficha, datetime(2026, 12, 15, 10, 0, tzinfo=UTC), publicada)


def test_la_licitacion_guardada_vuelve_igual(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    licitacion = _licitacion("SINT-G2-001")

    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    leida = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert leida == licitacion
    assert leida is not None
    assert leida.ficha.fecha_cierre is not None
    assert leida.ficha.fecha_cierre.utcoffset() == ZONA_BOGOTA.utcoffset(None)


def test_una_sola_licitacion_por_codigo(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    repositorio.crear(_licitacion("SINT-G2-002"), owner_id=OWNER_ADMINISTRACION)

    with pytest.raises(LicitacionExistente):
        repositorio.crear(_licitacion("SINT-G2-002"), owner_id=OWNER_ADMINISTRACION)

    propias = [x for x in repositorio.listar(owner_id=OWNER_ADMINISTRACION) if x.codigo == "SINT-G2-002"]
    assert len(propias) == 1


def test_listados_por_perfil(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    catalogo = CatalogoPublicado(repositorio)
    borrador = _licitacion("SINT-G2-003")
    publicada = _licitacion("SINT-G2-004", EstadoLicitacion.publicada)
    repositorio.crear(borrador, owner_id=OWNER_ADMINISTRACION)
    repositorio.crear(publicada, owner_id=OWNER_ADMINISTRACION)

    de_administracion = {x.codigo for x in repositorio.listar(owner_id=OWNER_ADMINISTRACION)}
    de_una_empresa = {x.codigo for x in catalogo.listar()}

    assert {"SINT-G2-003", "SINT-G2-004"} <= de_administracion
    assert "SINT-G2-004" in de_una_empresa
    assert "SINT-G2-003" not in de_una_empresa
    assert catalogo.obtener(borrador.id) is None
    assert catalogo.obtener(publicada.id) == publicada
    assert repositorio.listar(owner_id=EMPRESA) == []
    assert repositorio.obtener(borrador.id, owner_id=EMPRESA) is None
