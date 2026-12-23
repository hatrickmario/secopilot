"""Corregir la ficha (EBI-81): reglas del dominio, ida y vuelta de la fila y escritura en el borrador."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import (
    EstadoLicitacion,
    FichaSecop,
    Licitacion,
    LicitacionPublicada,
    validar_fecha_usuario,
    validar_presupuesto_usuario,
)
from secopilot.persistencia.licitaciones import a_fila, a_licitacion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ficha import corregir_ficha
from secopilot.servicios.licitaciones import LicitacionInexistente

AHORA = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
INDIA = timezone(timedelta(hours=5, minutes=30))
CIERRE = datetime(2027, 1, 15, 23, 45, 30, 123456, tzinfo=INDIA)


def _licitacion() -> Licitacion:
    ficha = FichaSecop("SINT-001", None, None, None, None, None, None, Decimal(100), "https://x")
    return Licitacion(uuid4(), "SINT-001", EstadoLicitacion.borrador, ficha, AHORA, None)


def _guardada(contenedor: Contenedor) -> Licitacion:
    licitacion = _licitacion()
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion


@pytest.mark.parametrize("valor", ["0", "-1", "100.001", "1E+22", "NaN", "Infinity"])
def test_un_presupuesto_no_valido_se_rechaza(valor: str) -> None:
    with pytest.raises(ValueError, match="presupuesto"):
        validar_presupuesto_usuario(Decimal(valor))


def test_el_presupuesto_valido_queda_sin_ceros_a_la_derecha() -> None:
    assert str(validar_presupuesto_usuario(Decimal("170000000.00"))) == "170000000"
    assert str(validar_presupuesto_usuario(Decimal("1234567.330"))) == "1234567.33"
    assert str(validar_presupuesto_usuario(Decimal("9999999999999999999999.99"))) == "9999999999999999999999.99"


@pytest.mark.parametrize(
    "fecha",
    [
        datetime(2027, 1, 15, 10, 0),  # noqa: DTZ001 - sin zona a propósito
        datetime(999, 1, 1, tzinfo=UTC),
        datetime(1, 1, 1, tzinfo=INDIA),
        datetime(2027, 1, 15, 10, 0, tzinfo=timezone(timedelta(seconds=30))),
    ],
)
def test_una_fecha_que_no_se_puede_guardar_igual_se_rechaza(fecha: datetime) -> None:
    with pytest.raises(ValueError, match="fecha"):
        validar_fecha_usuario(fecha)


def test_la_fila_conserva_el_instante_el_desfase_y_el_decimal() -> None:
    licitacion = Licitacion(
        **{**_licitacion().__dict__, "fecha_cierre_usuario": CIERRE, "presupuesto_usuario": Decimal("1234567.33")}
    )

    fila = a_fila(licitacion, OWNER_ADMINISTRACION)
    leida = a_licitacion(fila)

    assert fila.fecha_cierre_usuario == datetime(2027, 1, 15, 18, 15, 30, 123456)  # noqa: DTZ001 - UTC sin zona
    assert fila.fecha_cierre_usuario_desfase_min == 330
    assert leida == licitacion
    assert leida.fecha_cierre_usuario is not None
    assert leida.fecha_cierre_usuario.utcoffset() == timedelta(minutes=330)
    assert str(leida.presupuesto_usuario) == "1234567.33"


def test_corregir_campos_distintos_no_pierde_ninguno() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion = _guardada(contenedor)

    corregir_ficha(contenedor, licitacion.id, {"fecha_cierre": CIERRE}, owner_id=OWNER_ADMINISTRACION)
    corregida = corregir_ficha(
        contenedor, licitacion.id, {"presupuesto_oficial": Decimal(5)}, owner_id=OWNER_ADMINISTRACION
    )

    assert (corregida.fecha_cierre_usuario, corregida.presupuesto_usuario) == (CIERRE, Decimal(5))
    assert (corregida.fecha_cierre_efectiva, corregida.presupuesto_efectivo) == (CIERRE, Decimal(5))
    assert corregida.version_cambios == 2


def test_una_publicacion_entre_la_anotacion_y_la_escritura_no_recibe_la_correccion() -> None:
    contenedor = Contenedor.en_memoria()
    licitacion = _guardada(contenedor)
    repositorio = contenedor.licitaciones
    anotar = repositorio.anotar_cambio

    def anotar_y_publicar(*args: Any, **kwargs: Any) -> bool:
        anotado = anotar(*args, **kwargs)
        repositorio.publicar(licitacion.id, owner_id=OWNER_ADMINISTRACION, publicada_en=AHORA, version_cambios=1)
        return anotado

    repositorio.anotar_cambio = anotar_y_publicar  # type: ignore[method-assign]

    with pytest.raises(LicitacionPublicada):
        corregir_ficha(contenedor, licitacion.id, {"presupuesto_oficial": Decimal(5)}, owner_id=OWNER_ADMINISTRACION)

    publicada = repositorio.obtener(licitacion.id, owner_id=OWNER_ADMINISTRACION)
    assert publicada is not None
    assert publicada.estado is EstadoLicitacion.publicada
    assert publicada.presupuesto_usuario is None


def test_corregir_una_que_no_existe() -> None:
    with pytest.raises(LicitacionInexistente):
        corregir_ficha(Contenedor.en_memoria(), uuid4(), {"fecha_cierre": None}, owner_id=OWNER_ADMINISTRACION)
