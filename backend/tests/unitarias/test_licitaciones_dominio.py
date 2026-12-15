"""Reglas de la ficha de SECOP II: qué fila es del código y cómo se leen sus datos (FR-28)."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from secopilot.dominio.licitaciones import (
    ZONA_BOGOTA,
    codigo_valido,
    coincide_codigo,
    en_utc,
    ficha_desde_fila,
    filas_del_codigo,
    leer_fecha,
    leer_presupuesto,
    normalizar_codigo,
    normalizar_decimal,
    texto_informado,
    url_de_fila,
)

BASE = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="


@pytest.mark.parametrize("codigo", ["CO1.NTC.10633812", "SINT-VARIAS-001", "A"])
def test_codigos_validos(codigo: str) -> None:
    assert codigo_valido(codigo)


@pytest.mark.parametrize("codigo", ["", " CO1", "a b", "x'; DROP", "a%", "../x", ".a", "a_b", "a" * 65])
def test_codigos_no_validos(codigo: str) -> None:
    assert not codigo_valido(codigo)


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        (f"{BASE}SINT-001", True),
        (f"{BASE}SINT-001&otra=1", True),
        (f"{BASE}SINT-0011", False),
        (f"{BASE}XSINT-001", False),
        (f"{BASE}.SINT-001", False),
        (f"{BASE}SINT-001.", True),
        (f"{BASE}OTRO", False),
    ],
)
def test_coincidencia_exacta_del_codigo(url: str, esperado: bool) -> None:
    assert coincide_codigo(url, "SINT-001") is esperado


def test_el_punto_del_codigo_no_es_un_comodin() -> None:
    assert not coincide_codigo(f"{BASE}CO1xNTC.1", "CO1.NTC.1")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("Texto", "Texto"), ("  Texto ", "Texto"), ("", None), ("  ", None), ("No Definido", None), ("NO DEFINIDO", None)],
)
def test_texto_informado(valor: str, esperado: str | None) -> None:
    assert texto_informado(valor) == esperado


@pytest.mark.parametrize("valor", [None, 5, {"a": 1}])
def test_un_valor_que_no_es_texto_no_esta_informado(valor: object) -> None:
    assert texto_informado(valor) is None


def test_un_cero_es_un_cero() -> None:
    assert leer_presupuesto("0") == Decimal(0)
    assert leer_presupuesto("0") is not None


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("170000000", "170000000"), ("1500.50", "1500.5"), ("100.00", "100"), ("", None), ("No Definido", None)],
)
def test_leer_presupuesto(valor: str, esperado: str | None) -> None:
    assert leer_presupuesto(valor) == (Decimal(esperado) if esperado is not None else None)


@pytest.mark.parametrize("valor", ["abc", "NaN", "Infinity", None])
def test_un_presupuesto_que_no_es_un_numero_no_esta_informado(valor: object) -> None:
    assert leer_presupuesto(valor) is None


def test_normalizar_decimal_no_usa_notacion_cientifica() -> None:
    assert str(normalizar_decimal(Decimal("170000000.00"))) == "170000000"
    assert str(normalizar_decimal(Decimal("1.50"))) == "1.5"


@pytest.mark.parametrize(
    "valor", ["1E+30", "12345678901234567890123456789", "1E+22", "-1E+22", "1E+99999999999999999999"]
)
def test_un_presupuesto_que_no_cabe_en_la_columna_no_esta_informado(valor: str) -> None:
    assert leer_presupuesto(valor) is None


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("9999999999999999999999.99", "9999999999999999999999.99"), ("-5", "-5"), ("1E+3", "1000"), ("0.000", "0")],
)
def test_un_presupuesto_dentro_del_limite_se_lee(valor: str, esperado: str) -> None:
    leido = leer_presupuesto(valor)

    assert leido == Decimal(esperado)
    assert "E" not in str(leido)


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(170000000, "170000000"), (0, "0"), (1500.5, "1500.5"), (100.0, "100"), (1e30, None), (float("nan"), None)],
)
def test_el_presupuesto_puede_ser_un_numero_json(valor: object, esperado: str | None) -> None:
    assert leer_presupuesto(valor) == (Decimal(esperado) if esperado is not None else None)


@pytest.mark.parametrize("valor", [True, False, float("inf"), 10**22, [1], {"a": 1}])
def test_un_booleano_o_un_numero_fuera_de_limite_no_es_presupuesto(valor: object) -> None:
    assert leer_presupuesto(valor) is None


def test_normalizar_decimal_no_falla_con_muchos_digitos() -> None:
    assert normalizar_decimal(Decimal("12345678901234567890123456789")) == Decimal("12345678901234567890123456789")
    assert str(normalizar_decimal(Decimal("1E+30"))) == "1000000000000000000000000000000"


@pytest.mark.parametrize(
    ("codigo", "esperado"),
    [("co1.ntc.10633812", "CO1.NTC.10633812"), ("  sint-001\t", "SINT-001"), ("CO1.NTC.1", "CO1.NTC.1")],
)
def test_el_codigo_se_normaliza_sin_espacios_y_en_mayusculas(codigo: str, esperado: str) -> None:
    assert normalizar_codigo(codigo) == esperado


def test_la_fecha_sin_zona_es_hora_de_bogota() -> None:
    fecha = leer_fecha("2026-08-06T08:00:00.000")

    assert fecha is not None
    assert fecha.utcoffset() == timedelta(hours=-5)
    assert fecha.tzinfo is ZONA_BOGOTA
    assert (fecha.hour, fecha.minute) == (8, 0)


def test_la_fecha_con_zona_se_respeta() -> None:
    fecha = leer_fecha("2026-08-06T08:00:00+00:00")

    assert fecha is not None
    assert fecha.utcoffset() == timedelta(0)


@pytest.mark.parametrize("valor", [None, "", "No Definido", "ayer"])
def test_una_fecha_no_informada_es_nula(valor: object) -> None:
    assert leer_fecha(valor) is None


def test_url_de_fila() -> None:
    assert url_de_fila({"urlproceso": {"url": "https://x"}}) == "https://x"
    assert url_de_fila({"urlproceso": "https://y"}) == "https://y"
    assert url_de_fila({"urlproceso": {"url": ""}}) is None
    assert url_de_fila({"urlproceso": {}}) is None
    assert url_de_fila({}) is None


def test_filas_del_codigo_conserva_el_orden_y_descarta_prefijos_y_filas_sin_url() -> None:
    filas: list[dict[str, Any]] = [
        {"nombre": "1", "urlproceso": {"url": f"{BASE}SINT-001"}},
        {"nombre": "sin url"},
        {"nombre": "prefijo", "urlproceso": {"url": f"{BASE}SINT-0011"}},
        {"nombre": "2", "urlproceso": {"url": f"{BASE}SINT-001&x=1"}},
    ]

    assert [f["nombre"] for f in filas_del_codigo(filas, "SINT-001")] == ["1", "2"]


def test_ficha_desde_fila_lee_las_columnas_del_spike() -> None:
    fila = {
        "nombre_del_procedimiento": "Nombre",
        "descripci_n_del_procedimiento": "Descripción",
        "referencia_del_proceso": "REF-1",
        "entidad": "ENTIDAD",
        "fase": "Presentación de oferta",
        "fecha_de_recepcion_de": "2027-01-15T10:00:00.000",
        "precio_base": "100",
        "urlproceso": {"url": f"{BASE}SINT-001"},
    }

    ficha = ficha_desde_fila("SINT-001", fila)

    assert (ficha.codigo, ficha.nombre, ficha.descripcion, ficha.referencia) == (
        "SINT-001",
        "Nombre",
        "Descripción",
        "REF-1",
    )
    assert (ficha.entidad, ficha.fase, ficha.presupuesto_oficial) == ("ENTIDAD", "Presentación de oferta", Decimal(100))
    assert ficha.fecha_cierre is not None
    assert ficha.fecha_cierre.utcoffset() == timedelta(hours=-5)
    assert ficha.url == f"{BASE}SINT-001"


def test_ficha_desde_una_fila_vacia_no_supone_nada() -> None:
    ficha = ficha_desde_fila("SINT-001", {})

    assert (ficha.nombre, ficha.descripcion, ficha.referencia, ficha.entidad, ficha.fase) == (None,) * 5
    assert (ficha.fecha_cierre, ficha.presupuesto_oficial, ficha.url) == (None, None, "")


def test_en_utc() -> None:
    from datetime import datetime

    assert en_utc(datetime(2026, 1, 1, 12, 0)).utcoffset() == timedelta(0)  # noqa: DTZ001
    assert en_utc(datetime(2026, 1, 1, 12, 0, tzinfo=ZONA_BOGOTA)).hour == 17
