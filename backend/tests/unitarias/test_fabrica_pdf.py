"""La fábrica de PDF sintético es determinista, empieza como PDF y tiene el número de páginas pedido."""

import hashlib
import re
from io import BytesIO

import pdfplumber
import pytest

from secopilot.dominio.calidad import calidad_unidad
from tests.fabricas.pdf import LINEA_DEGRADADA, TEXTO_CALIDAD_MEDIA, pliego_sint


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


def _texto_de(pdf: bytes, pagina: int) -> str:
    import io

    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as documento:
        return documento.pages[pagina - 1].extract_text() or ""


def test_varias_lineas_de_texto_se_dibujan_una_bajo_otra() -> None:
    texto = _texto_de(pliego_sint(texto="SINT linea uno\nSINT linea dos"), 1)

    assert "SINT linea uno" in texto
    assert "SINT linea dos" in texto
    assert "Pagina 1 de 1" in texto


def test_certificado_de_existencia_sint_a_tiene_una_pagina_y_el_objeto_social() -> None:
    from tests.fabricas.pdf import OBJETO_SOCIAL_SINT_A, certificado_existencia_sint_a

    pdf = certificado_existencia_sint_a()

    assert OBJETO_SOCIAL_SINT_A == (
        "Desarrollo, mantenimiento y soporte de software y consultoría en tecnologías de la información"
    )
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 1
    assert OBJETO_SOCIAL_SINT_A in _texto_de(pdf, 1).replace("\n", " ")
    assert pdf == certificado_existencia_sint_a()


def test_certificado_de_experiencia_sint_a_tiene_tres_paginas_y_la_segunda_sin_texto() -> None:
    import io

    import pdfplumber

    from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a

    pdf = certificado_experiencia_sint_a()

    with pdfplumber.open(io.BytesIO(pdf)) as documento:
        assert [bool(p.chars) for p in documento.pages] == [True, False, True]
    primera = _texto_de(pdf, 1).replace("\n", " ")
    assert "SINT-C-001" in primera
    assert "Desarrollo y mantenimiento de un sistema de información para la gestión documental" in primera
    assert pdf != certificado_existencia_sint_a()


def test_el_pliego_de_s1_lleva_cada_texto_en_su_pagina() -> None:
    from secopilot.dominio.requisitos import normalizar
    from tests.fabricas import pdf as fabrica

    pdf = fabrica.pliego_sint_s1()
    paginas = [normalizar(_texto_de(pdf, n)) for n in (1, 2, 3)]

    assert pdf == fabrica.pliego_sint_s1()
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 3
    assert normalizar(fabrica.REQUISITO_EXISTENCIA_S1_11) in paginas[0]
    assert normalizar(fabrica.PARRAFO_SIN_OBLIGACIONES) in paginas[0]
    assert normalizar(fabrica.REQUISITO_EXPERIENCIA_S1_11) in paginas[1]
    assert normalizar(fabrica.MENCION_NO_EXIGIDA) in paginas[1]
    assert paginas[2] == normalizar(fabrica.REQUISITO_SEMBRADO_S1_07)


def test_una_pagina_degradada_lleva_glifos_sin_texto_en_la_mayoria_y_una_linea_legible() -> None:
    contenido = pliego_sint(2, "SINT texto propio", paginas_degradadas=[2])

    with pdfplumber.open(BytesIO(contenido)) as documento:
        limpia, degradada = [p.extract_text() for p in documento.pages]
    palabras = degradada.split()
    assert "(cid:" not in limpia
    assert sum(p.startswith("(cid:") for p in palabras) >= 0.6 * len(palabras)
    legibles = [x for x in degradada.splitlines() if "(cid:" not in x and not x.startswith("Pagina ")]
    assert legibles == [LINEA_DEGRADADA]
    assert "SINT texto propio" not in degradada


@pytest.mark.parametrize("degradadas", [[0], [3], [1]], ids=["cero", "fuera", "sin-texto"])
def test_una_pagina_degradada_tiene_que_ser_una_pagina_con_texto(degradadas: list[int]) -> None:
    with pytest.raises(ValueError, match="degradada"):
        pliego_sint(2, paginas_sin_texto=[1], paginas_degradadas=degradadas)


def test_la_tabla_no_va_en_una_pagina_degradada() -> None:
    contenido = pliego_sint(2, tabla=[["SINT a", "SINT b"]], paginas_degradadas=[1])

    with pdfplumber.open(BytesIO(contenido)) as documento:
        assert [len(p.extract_tables()) for p in documento.pages] == [0, 1]


def test_el_texto_de_calidad_media_queda_entre_los_dos_umbrales() -> None:
    with pdfplumber.open(BytesIO(pliego_sint(1, TEXTO_CALIDAD_MEDIA))) as documento:
        calidad = calidad_unidad(documento.pages[0].extract_text())

    assert calidad is not None
    assert 0.80 <= calidad < 0.90


def test_la_marca_de_agua_y_la_inclinacion_cambian_el_pdf_y_sin_ellas_no() -> None:
    base = pliego_sint(1, "SINT texto")
    assert pliego_sint(1, "SINT texto", marca_agua=None, inclinacion_texto=0.0) == base
    assert pliego_sint(1, "SINT texto", marca_agua="SINT-COPIA") != base
    assert pliego_sint(1, "SINT texto", inclinacion_texto=2.0) != base


def test_la_marca_de_agua_necesita_una_pagina_con_texto() -> None:
    with pytest.raises(ValueError, match="marca"):
        pliego_sint(1, paginas_sin_texto=[1], marca_agua="SINT-COPIA")
