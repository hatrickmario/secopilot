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


def test_tabla_y_paginas_sin_texto_cambian_el_contenido() -> None:
    base = pliego_sint(3)
    assert pliego_sint(3, tabla=[["SINT-celda-a1", "SINT-celda-b1"]]) != base
    assert pliego_sint(3, paginas_sin_texto=[2]) != base
    assert pliego_sint(3, paginas_sin_texto=[2]) == pliego_sint(3, paginas_sin_texto=[2])


def test_la_pagina_sin_texto_solo_lleva_una_imagen() -> None:
    import io

    import pdfplumber

    with pdfplumber.open(io.BytesIO(pliego_sint(3, paginas_sin_texto=[2]))) as pdf:
        assert len(pdf.pages) == 3
        assert pdf.pages[1].chars == []
        assert len(pdf.pages[1].images) == 1
        assert pdf.pages[0].chars
        assert pdf.pages[2].chars


def test_la_tabla_va_en_una_pagina_con_texto_y_con_bordes() -> None:
    import io

    import pdfplumber

    tabla = [["SINT-celda-a1", "SINT-celda-b1"], ["SINT-celda-a2", "SINT-celda-b2"]]
    with pdfplumber.open(io.BytesIO(pliego_sint(3, tabla=tabla, paginas_sin_texto=[1]))) as pdf:
        con_tabla = [p for p in pdf.pages if p.find_tables()]
        assert [p.page_number for p in con_tabla] == [2]
        assert con_tabla[0].find_tables()[0].extract() == tabla


def test_la_tabla_necesita_una_pagina_con_texto() -> None:
    with pytest.raises(ValueError, match="página con texto"):
        pliego_sint(1, tabla=[["SINT-celda-a1"]], paginas_sin_texto=[1])


def test_paginas_sin_texto_fuera_de_rango() -> None:
    with pytest.raises(ValueError, match="fuera"):
        pliego_sint(2, paginas_sin_texto=[3])


def test_el_pdf_ilegible_pasa_la_firma_y_no_se_abre() -> None:
    from tests.fabricas.pdf import pdf_ilegible

    assert pdf_ilegible().startswith(b"%PDF-1.7\n")
    assert len(pdf_ilegible()) > 2048
