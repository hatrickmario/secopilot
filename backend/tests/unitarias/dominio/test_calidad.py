"""`dominio.calidad`: la heurística de calidad de lectura (change `calidad-lectura`, tabla de casos del `design.md`)."""

import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from secopilot.dominio.calidad import (
    calidad_documento,
    calidad_unidad,
    es_deficiente,
    paginas_deficientes,
)


@pytest.mark.parametrize(
    ("texto", "calidad"),
    [
        ("El proponente debe aportar el RUT.", 1.0),
        ("Valor: $ 1.234.567,89 (15 %) hasta 2026-12-19", 1.0),
        ("Proceso CO1.NTC.10633812 · SAMC-014-2026", 1.0),
        ("(cid:3)(cid:4)(cid:5) texto", 0.25),
        ("\ufffd\ufffd válido", 0.333),
        ("a o y e u", 1.0),
        ("x z q", 0.0),
        ("\u2013 · /", 1.0),
    ],
)
def test_tabla_de_casos_del_design(texto: str, calidad: float) -> None:
    assert calidad_unidad(texto) == calidad


@pytest.mark.parametrize("texto", ["", "  \n\t "])
def test_un_texto_sin_nada_imprimible_no_tiene_calidad(texto: str) -> None:
    assert calidad_unidad(texto) is None
    assert calidad_unidad(texto, tabla_sin_estructura=True) is None


def test_una_tabla_sin_estructura_deja_la_calidad_en_la_mitad_como_mucho() -> None:
    assert calidad_unidad("El proponente", tabla_sin_estructura=True) == 0.5
    assert calidad_unidad("x z q", tabla_sin_estructura=True) == 0.0


@pytest.mark.parametrize(
    "palabra",
    [
        "S.A.S",
        "S.A.S.",
        "N.I.T",
        "Nº",
        "N°",
        "No",
        "¿Cumple?",
        "«Pliego»",
        "muy",
        "más",
        "sí",
        "él",
        "según",
        '"casa"',
        "'casa'",
        "[casa]",
        "{casa}",
        "¡casa!",
        "PINGÜINO",
        "año",
        "Y",
        "+57",
        "-3,5",
        "$1.000",
        "15%",
        "19/12/2026",
        "2025-2026",
        "A1",
        "IP_67",
        "nu\u0301mero",  # tilde combinada (NFD): la misma palabra
        "o\ufb01cina",  # ligadura de la fuente
    ],
)
def test_palabras_legibles(palabra: str) -> None:
    assert calidad_unidad(palabra) == 1.0


@pytest.mark.parametrize(
    "palabra",
    [
        "i",
        '"x"',
        "'x'",
        "[x]",
        "{x}",
        "x!",
        "x",
        "xyz",
        "ççç",
        "(cid:12)",
        "(cid:abc)",
        "pro\x00ponente",
        "\x07",
        "@@@",
        "1//2",
        "A..1",
    ],
)
def test_palabras_ilegibles(palabra: str) -> None:
    assert calidad_unidad(palabra) == 0.0


def test_un_glifo_sin_texto_pegado_a_otra_palabra_se_cuenta_aparte() -> None:
    assert calidad_unidad("casa(cid:1)") == 0.5
    assert calidad_unidad("abc\ufffd") == 0.5


def test_los_signos_sueltos_no_suman_ni_restan() -> None:
    assert calidad_unidad("casa xz | $ % # ° º ª ≥ ≤ < > = + ± * _ - \u2013 \u2014 • · / : ; , . ( )") == 0.5


@pytest.mark.parametrize(
    "palabra",
    [
        "a" * 20_000,
        "b" * 20_000 + "!a",
        "1" * 20_000 + "x",
        "1-" * 10_000 + "-",
        "a." * 10_000 + "..b1!",
        "a1." * 10_000 + ".",
        "(cid:" * 5_000,
        "." * 20_000,
    ],
)
def test_una_palabra_enorme_no_dispara_el_tiempo_de_las_expresiones(palabra: str) -> None:
    antes = time.perf_counter()

    calidad_unidad(palabra)

    assert time.perf_counter() - antes < 1.0


@given(st.text(), st.booleans())
def test_la_calidad_esta_siempre_entre_0_y_1(texto: str, tabla_sin_estructura: bool) -> None:
    calidad = calidad_unidad(texto, tabla_sin_estructura=tabla_sin_estructura)

    assert calidad is None or 0.0 <= calidad <= 1.0


def test_la_del_documento_es_la_peor_de_las_que_tienen() -> None:
    assert calidad_documento([1.0, None, 0.4]) == 0.4
    assert calidad_documento([None, None]) is None
    assert calidad_documento([]) is None


def test_deficiente_es_estrictamente_por_debajo_del_umbral() -> None:
    assert es_deficiente(0.79, 0.8)
    assert not es_deficiente(0.8, 0.8)
    assert not es_deficiente(None, 0.8)
    assert paginas_deficientes([0.5, None, 0.8, 0.0], 0.8) == [1, 4]
