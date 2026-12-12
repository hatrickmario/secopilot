"""La fábrica del RUP sintético deja un PDF con texto y uno escaneado sin texto, ambos `SINT-` (S0-11)."""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from tests.fabricas.rup import DatosRup, crear_rup, crear_rup_escaneado


def _paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


def test_el_rup_con_texto_trae_las_secciones_y_los_datos(tmp_path: Path) -> None:
    pdf = crear_rup(tmp_path).read_bytes()

    for texto in [
        b"REGISTRO \\332NICO DE PROPONENTES",
        b"INFORMACI\\323N FINANCIERA",
        b"SEGM | FAMI | CLAS | PROD | DESCRIPCION",
        b"Valor del contrato en SMMLV: 1.250,00",
        b"NIT: 000.000.002-0",
        b"en firme desde 2026/04/17",
    ]:
        assert texto in pdf, texto


def test_el_rup_es_reproducible(tmp_path: Path) -> None:
    assert crear_rup(tmp_path / "a").read_bytes() == crear_rup(tmp_path / "b").read_bytes()


def test_la_variante_sin_firmeza_lo_dice(tmp_path: Path) -> None:
    pdf = crear_rup(tmp_path, replace(DatosRup(), en_firme=False)).read_bytes()

    assert b"NO se encuentra en firme" in pdf


def test_el_escaneado_no_tiene_capa_de_texto_y_tiene_las_mismas_paginas(tmp_path: Path) -> None:
    texto = crear_rup(tmp_path).read_bytes()
    imagen = crear_rup_escaneado(tmp_path).read_bytes()

    assert b"/Font" not in imagen
    assert b"NIT" not in imagen
    assert _paginas(imagen) == _paginas(texto) >= 2


def test_solo_acepta_nombres_sint(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="SINT-"):
        crear_rup(tmp_path, nombre="rup.pdf")
