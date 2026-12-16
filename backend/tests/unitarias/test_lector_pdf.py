"""`secopilot.lectores.pdf.leer_pdf`: bloques por línea y por fila de tabla, con página, caja y orden (FR-05)."""

from collections.abc import Callable
from io import BytesIO

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores.pdf import LecturaFallida, leer_pdf
from tests.fabricas.pdf import pdf_ilegible, pliego_sint

TABLA = [
    ["SINT-celda-a1", "SINT-celda-b1", "SINT-celda-c1"],
    ["SINT-celda-a2", "", "SINT-celda-c2"],
    ["SINT-celda-a3", "SINT-celda-b3", "SINT-celda-c3"],
]


def _pdf(dibujar: Callable[[Canvas], None], cifrado: bool = False) -> bytes:
    salida = BytesIO()
    cifra = StandardEncryption("clave-usuario", ownerPassword="clave-dueno") if cifrado else None
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0, encrypt=cifra)
    dibujar(lienzo)
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def test_cada_pagina_tiene_su_numero_y_sus_bloques() -> None:
    lectura = leer_pdf(pliego_sint(3))
    assert [p.numero for p in lectura.paginas] == [1, 2, 3]
    for pagina in lectura.paginas:
        assert not pagina.requiere_ocr
        textos = [b.texto for b in pagina.bloques]
        assert f"Pagina {pagina.numero} de 3" in textos
        assert {b.pagina for b in pagina.bloques} == {pagina.numero}


def test_una_linea_es_un_bloque_con_su_caja_y_orden_de_arriba_abajo() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, "SINT uno dos tres")).paginas
    assert [b.texto for b in pagina.bloques] == ["SINT uno dos tres", "Pagina 1 de 1"]
    assert [b.orden for b in pagina.bloques] == [0, 1]
    primero, segundo = pagina.bloques
    assert primero.caja.y0 < primero.caja.y1 <= segundo.caja.y0 < segundo.caja.y1
    assert 0 <= primero.caja.x0 < primero.caja.x1
    assert {b.tipo for b in pagina.bloques} == {"texto"}


def test_palabras_con_top_dentro_de_la_tolerancia_forman_una_linea() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(72, 700, "SINT izquierda")
        lienzo.drawString(200, 698, "derecha")  # 2 pt más abajo: misma línea
        lienzo.drawString(72, 680, "SINT otra linea")  # 20 pt más abajo: otra

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas
    assert [b.texto for b in pagina.bloques] == ["SINT izquierda derecha", "SINT otra linea"]


def test_cada_fila_de_tabla_es_un_bloque_unido_con_barra() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, tabla=TABLA)).paginas
    filas = [b for b in pagina.bloques if b.tipo == "fila_tabla"]
    assert [f.texto for f in filas] == [
        "SINT-celda-a1 | SINT-celda-b1 | SINT-celda-c1",
        "SINT-celda-a2 |  | SINT-celda-c2",  # la celda vacía queda entre barras
        "SINT-celda-a3 | SINT-celda-b3 | SINT-celda-c3",
    ]
    assert all(f.caja.x0 < f.caja.x1 and f.caja.y0 < f.caja.y1 for f in filas)
    # el texto de las celdas no se repite como línea suelta
    assert not [b for b in pagina.bloques if b.tipo == "texto" and "SINT-celda" in b.texto]


def test_el_orden_mezcla_texto_y_filas_por_top_y_x0() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, tabla=TABLA)).paginas
    assert [b.orden for b in pagina.bloques] == list(range(len(pagina.bloques)))
    tops = [b.caja.y0 for b in pagina.bloques]
    assert tops == sorted(tops)
    assert [b.tipo for b in pagina.bloques] == ["texto", "texto", "fila_tabla", "fila_tabla", "fila_tabla"]


def test_pagina_sin_caracteres_imprimibles_requiere_ocr_y_no_tiene_bloques() -> None:
    lectura = leer_pdf(pliego_sint(3, paginas_sin_texto=[2]))
    assert [p.requiere_ocr for p in lectura.paginas] == [False, True, False]
    assert lectura.paginas[1].bloques == []
    assert lectura.paginas[0].bloques
    assert lectura.paginas[2].bloques


def test_pagina_en_blanco_requiere_ocr() -> None:
    (pagina,) = leer_pdf(_pdf(lambda lienzo: lienzo.drawString(72, 700, "   "))).paginas
    assert pagina.requiere_ocr
    assert pagina.bloques == []


def test_pdf_ilegible() -> None:
    with pytest.raises(LecturaFallida) as info:
        leer_pdf(pdf_ilegible())
    assert info.value.causa == "lectura:pdf_ilegible"


def test_bytes_vacios_son_ilegibles() -> None:
    with pytest.raises(LecturaFallida) as info:
        leer_pdf(b"")
    assert info.value.causa == "lectura:pdf_ilegible"


def test_pdf_cifrado() -> None:
    contenido = _pdf(lambda lienzo: lienzo.drawString(72, 700, "SINT secreto"), cifrado=True)
    with pytest.raises(LecturaFallida) as info:
        leer_pdf(contenido)
    assert info.value.causa == "lectura:pdf_cifrado"
    assert str(info.value) == "lectura:pdf_cifrado"


def test_un_error_inesperado_al_leer_una_pagina_no_es_lectura_fallida(monkeypatch: pytest.MonkeyPatch) -> None:
    def _rota(pagina: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr("secopilot.lectores.pdf._leer_pagina", _rota)
    with pytest.raises(RuntimeError, match="bug"):
        leer_pdf(pliego_sint(paginas=1))


def test_un_error_de_parseo_de_pdfminer_al_leer_una_pagina_es_ilegible(monkeypatch: pytest.MonkeyPatch) -> None:
    from pdfminer.pdfparser import PDFSyntaxError

    def _rota(pagina: object) -> None:
        raise PDFSyntaxError("roto")

    monkeypatch.setattr("secopilot.lectores.pdf._leer_pagina", _rota)
    with pytest.raises(LecturaFallida) as info:
        leer_pdf(pliego_sint(paginas=1))
    assert info.value.causa == "lectura:pdf_ilegible"
