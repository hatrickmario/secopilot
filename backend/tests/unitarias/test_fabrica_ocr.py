"""`pliego_sint(texto_ocr=…, tablas_ocr=…)` (EBI-48): lo que la fábrica guarda lo lee el motor determinista."""

import pytest

from secopilot.lectores import ocr
from tests.fabricas.pdf import pliego_sint

TABLA = "<table><tr><td>SINT celda</td></tr></table>"


def test_el_texto_y_la_tabla_de_cada_pagina_viajan_en_los_metadatos() -> None:
    pdf = pliego_sint(2, paginas_sin_texto=(1, 2), texto_ocr={1: "SINT uno\nSINT dos"}, tablas_ocr={2: TABLA})
    motor = ocr.MotorOcrDeterminista()

    primera = motor.reconocer(ocr.EntradaOcr(b"", 1, pdf))
    segunda = motor.reconocer(ocr.EntradaOcr(b"", 2, pdf))

    assert [b.texto for b in primera.bloques] == ["SINT uno", "SINT dos"]
    assert primera.tablas == []
    assert segunda.bloques == []
    assert [t.html for t in segunda.tablas] == [TABLA]


def test_sin_texto_de_ocr_los_bytes_no_cambian() -> None:
    assert pliego_sint(2, paginas_sin_texto=(2,)) == pliego_sint(2, paginas_sin_texto=(2,), texto_ocr={})


def test_una_pagina_fuera_del_documento_no_vale() -> None:
    with pytest.raises(ValueError, match="OCR"):
        pliego_sint(1, texto_ocr={2: "SINT"})
