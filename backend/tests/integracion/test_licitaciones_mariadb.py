"""G2: una sola licitación por código y listados por perfil contra MariaDB (change `borrador-desde-secop`)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import (
    ZONA_BOGOTA,
    EstadoLicitacion,
    FichaSecop,
    Licitacion,
    LicitacionExistente,
    LicitacionPublicada,
)
from secopilot.dominio.publicacion import ResultadoPublicar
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


def test_las_horas_guardan_microsegundos(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    base = _licitacion("SINT-G2-005", EstadoLicitacion.publicada)
    cierre = datetime(2027, 1, 15, 10, 0, 0, 123456, tzinfo=ZONA_BOGOTA)
    licitacion = replace(
        base,
        ficha=replace(base.ficha, fecha_cierre=cierre),
        creada_en=datetime(2026, 12, 15, 10, 0, 0, 654321, tzinfo=UTC),
        publicada_en=datetime(2026, 12, 16, 8, 30, 0, 111111, tzinfo=UTC),
    )

    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    assert repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION) == licitacion


def test_una_entidad_y_una_fase_largas_se_guardan_enteras(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    base = _licitacion("SINT-G2-006")
    ficha = replace(base.ficha, entidad="SINT-ENTIDAD " * 100, fase="SINT-FASE " * 100)
    licitacion = replace(base, ficha=ficha)

    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    leida = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert leida is not None
    assert (leida.ficha.entidad, leida.ficha.fase) == (ficha.entidad, ficha.fase)


@pytest.mark.parametrize(
    ("codigo", "presupuesto", "cierre"),
    [
        ("SINT-G2-007", "1234567.33", datetime(2027, 1, 15, 17, 30, tzinfo=timezone(timedelta(hours=-5)))),
        (
            "SINT-G2-008",
            "9999999999999999999999.99",
            datetime(2027, 1, 15, 23, 45, 30, 123456, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        ),
    ],
)
def test_la_correccion_vuelve_exacta_con_su_desfase(
    fabrica: sessionmaker[Session], codigo: str, presupuesto: str, cierre: datetime
) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    licitacion = _licitacion(codigo)
    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    # Dos escrituras de campos distintos: ninguna pisa a la otra.
    repositorio.corregir_ficha(licitacion.id, {"fecha_cierre": cierre}, owner_id=OWNER_ADMINISTRACION)
    repositorio.corregir_ficha(
        licitacion.id, {"presupuesto_oficial": Decimal(presupuesto)}, owner_id=OWNER_ADMINISTRACION
    )

    leida = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert leida is not None
    assert str(leida.presupuesto_usuario) == presupuesto
    assert leida.fecha_cierre_usuario == cierre
    assert leida.fecha_cierre_usuario is not None
    assert leida.fecha_cierre_usuario.utcoffset() == cierre.utcoffset()
    assert leida.ficha == licitacion.ficha

    # Escribir el mismo valor no es un fallo, y `null` borra solo ese.
    repositorio.corregir_ficha(
        licitacion.id, {"presupuesto_oficial": Decimal(presupuesto)}, owner_id=OWNER_ADMINISTRACION
    )
    repositorio.corregir_ficha(licitacion.id, {"fecha_cierre": None}, owner_id=OWNER_ADMINISTRACION)
    sin_fecha = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert sin_fecha is not None
    assert (sin_fecha.fecha_cierre_usuario, str(sin_fecha.presupuesto_usuario)) == (None, presupuesto)


def test_un_presupuesto_entero_vuelve_con_la_misma_cadena_que_en_memoria(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    licitacion = _licitacion("SINT-G2-011")
    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    repositorio.corregir_ficha(licitacion.id, {"presupuesto_oficial": Decimal(5)}, owner_id=OWNER_ADMINISTRACION)

    leida = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert leida is not None
    assert str(leida.presupuesto_usuario) == "5"


def test_una_correccion_tras_leer_la_version_impide_publicar(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    licitacion = _licitacion("SINT-G2-012")
    repositorio.crear(licitacion, owner_id=OWNER_ADMINISTRACION)

    repositorio.corregir_ficha(licitacion.id, {"presupuesto_oficial": Decimal(5)}, owner_id=OWNER_ADMINISTRACION)
    resultado = repositorio.publicar(
        licitacion.id,
        owner_id=OWNER_ADMINISTRACION,
        publicada_en=datetime(2026, 12, 23, tzinfo=UTC),
        version_cambios=licitacion.version_cambios,
    )

    assert resultado is ResultadoPublicar.cambios_concurrentes
    leida = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert leida is not None
    assert (leida.estado, leida.version_cambios) == (EstadoLicitacion.borrador, licitacion.version_cambios + 1)


def test_una_publicada_o_ajena_no_recibe_correcciones(fabrica: sessionmaker[Session]) -> None:
    repositorio = LicitacionRepositorio(fabrica)
    publicada = _licitacion("SINT-G2-009", EstadoLicitacion.publicada)
    borrador = _licitacion("SINT-G2-010")
    repositorio.crear(publicada, owner_id=OWNER_ADMINISTRACION)
    repositorio.crear(borrador, owner_id=OWNER_ADMINISTRACION)

    for licitacion_id, dueno in ((publicada.id, OWNER_ADMINISTRACION), (borrador.id, EMPRESA)):
        with pytest.raises(LicitacionPublicada):
            repositorio.corregir_ficha(licitacion_id, {"presupuesto_oficial": Decimal(1)}, owner_id=dueno)

    assert repositorio.obtener(publicada.id, owner_id=OWNER_ADMINISTRACION) == publicada
    assert repositorio.obtener(borrador.id, owner_id=OWNER_ADMINISTRACION) == borrador
