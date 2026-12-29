"""`tabla_sint` (EBI-135): una rejilla con bordes por variante, determinista."""

from io import BytesIO

import pdfplumber
import pytest

from tests.fabricas.pdf import VarianteTabla, tabla_sint


@pytest.mark.parametrize("variante", list(VarianteTabla))
def test_cada_variante_es_un_pdf_determinista_con_una_tabla_por_pagina(variante: VarianteTabla) -> None:
    contenido = tabla_sint(variante)

    assert contenido == tabla_sint(variante)
    assert b"/Rotate 90" not in contenido
    with pdfplumber.open(BytesIO(contenido)) as pdf:
        assert len(pdf.pages) == (2 if variante is VarianteTabla.continuacion else 1)
        assert all(len(p.find_tables()) == 1 for p in pdf.pages)
