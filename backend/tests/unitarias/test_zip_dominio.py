"""Reglas puras de la expansión de un ZIP (`dominio.zip`) y del contenedor en `dominio.documentos`."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from secopilot.dominio.documentos import (
    Causa,
    causa_de_rechazo,
    firma_de_zip,
    nombre_con_ruta,
)
from secopilot.dominio.zip import (
    es_ignorada,
    limites_zip,
    nombre_de_entrada,
    razon_excedida,
    ruta_insegura,
)

ENLACE = 0o120777


@pytest.mark.parametrize(
    "ruta",
    [
        "../SINT.pdf",
        "a/../../SINT.pdf",
        "a/..",
        "..\\SINT.pdf",
        "/SINT.pdf",
        "\\SINT.pdf",
        "\\\\servidor\\SINT.pdf",
        "C:/SINT.pdf",
        "c:SINT.pdf",
        "",
        ".",
        "./",
    ],
)
def test_rutas_inseguras(ruta: str) -> None:
    assert ruta_insegura(ruta, 0o100644)


@pytest.mark.parametrize("ruta", ["SINT.pdf", "a/b/SINT.pdf", "a..b/SINT..pdf", "./a//SINT.pdf", "a\\SINT.pdf"])
def test_rutas_admitidas(ruta: str) -> None:
    assert not ruta_insegura(ruta, 0o100644)


def test_un_enlace_simbolico_es_inseguro_aunque_su_nombre_sea_normal() -> None:
    assert ruta_insegura("SINT.pdf", ENLACE)


def test_el_nombre_de_entrada_quita_segmentos_vacios_y_puntos() -> None:
    assert nombre_de_entrada("./a//b\\SINT.pdf") == "a/b/SINT.pdf"


@pytest.mark.parametrize(
    ("ruta", "esperado"),
    [
        ("desktop.ini", True),
        ("a/Thumbs.db", True),
        ("a/.DS_Store", True),
        ("__MACOSX/a/._x.pdf", True),
        ("a\\__MACOSX\\x.pdf", True),
        ("__MACOSX", False),
        ("desktop.ini.pdf", False),
        ("a/SINT.pdf", False),
    ],
)
def test_archivos_del_sistema(ruta: str, esperado: bool) -> None:
    assert es_ignorada(ruta) is esperado


def test_la_razon_de_compresion_admite_el_limite_justo() -> None:
    assert not razon_excedida(1000, 10, 100)
    assert razon_excedida(1001, 10, 100)
    assert razon_excedida(101, 0, 100), "sin tamaño comprimido cuenta como un byte"


def test_los_limites_pasan_los_gigas_a_bytes() -> None:
    limites = limites_zip(entradas_max=1, anidamiento_max=2, descomprimido_max_gb=2, razon_max=3)

    assert limites.descomprimido_max_bytes == 2 * 1024**3


def test_un_zip_vacio_o_con_entradas_tiene_firma_desde_el_byte_cero() -> None:
    assert firma_de_zip(b"PK\x03\x04resto")
    assert firma_de_zip(b"PK\x05\x06resto")
    assert not firma_de_zip(b"SINTPK\x03\x04")


@pytest.mark.parametrize(
    ("nombre", "inicio", "tamano", "causa"),
    [
        ("a.zip", b"PK\x03\x04", 10, None),
        ("a.ZIP", b"PK\x05\x06", 10, None),
        ("a.zip", b"PK\x03\x04", 11, Causa.tamano_excedido),
        ("a.zip", b"xPK\x03\x04", 10, Causa.firma_no_coincide),
        ("a.docx", b"PK\x03\x04", 10, Causa.formato_no_admitido),
    ],
)
def test_el_zip_se_admite_como_contenedor(nombre: str, inicio: bytes, tamano: int, causa: Causa | None) -> None:
    assert causa_de_rechazo(nombre, ["pdf"], inicio, tamano, 10, admite_zip=True) is causa


def test_sin_admitir_zip_es_un_formato_no_admitido() -> None:
    assert causa_de_rechazo("a.zip", ["pdf"], b"PK\x03\x04", 1, 10) is Causa.formato_no_admitido


def test_el_nombre_con_ruta_se_recorta_por_la_izquierda_a_1000() -> None:
    largo = "a" * 1200 + ".pdf"

    assert nombre_con_ruta(largo) == largo[-1000:]
    assert nombre_con_ruta("a/b.pdf") == "a/b.pdf"


@given(st.text(alphabet=st.sampled_from(["a", ".", "/", "\\", ":", "C"]), max_size=30))
def test_una_ruta_admitida_nunca_sale_de_su_carpeta(ruta: str) -> None:
    if ruta_insegura(ruta, 0):
        return
    partes = nombre_de_entrada(ruta).split("/")

    assert partes
    assert ".." not in partes
    assert "" not in partes
