"""La fábrica de PDF sintético es determinista, empieza como PDF y tiene el número de páginas pedido."""

import hashlib
import re

import pytest

from tests.fabricas.pdf import pliego_sint


def test_empieza_como_un_pdf() -> None:
    assert pliego_sint().startswith(b"%PDF-")


def test_es_determinista_y_el_texto_cambia_la_huella() -> None:
    assert pliego_sint(texto="SINT uno") == pliego_sint(texto="SINT uno")
    assert (
        hashlib.sha256(pliego_sint(texto="SINT uno")).digest() != hashlib.sha256(pliego_sint(texto="SINT dos")).digest()
    )


@pytest.mark.parametrize("paginas", [1, 3])
def test_tiene_las_paginas_pedidas(paginas: int) -> None:
    assert len(re.findall(rb"/Type /Page\b", pliego_sint(paginas))) == paginas


def test_sin_paginas_no_hay_pdf() -> None:
    with pytest.raises(ValueError, match="al menos una"):
        pliego_sint(0)
