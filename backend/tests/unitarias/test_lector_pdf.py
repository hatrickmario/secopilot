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


# Páginas giradas: en el pliego real, las matrices de riesgos van apaisadas y el texto se lee girando la hoja.
MATRIZ = [
    ["SINT numero", "SINT riesgo uno", "SINT riesgo dos"],
    ["SINT etapa", "SINT ejecucion", ""],
    ["SINT impacto", "SINT mayor", "SINT menor"],
]
FILAS_MATRIZ = [
    "SINT numero | SINT riesgo uno | SINT riesgo dos",
    "SINT etapa | SINT ejecucion | ",
    "SINT impacto | SINT mayor | SINT menor",
]
ANCHO, ALTO = LETTER


def _matriz(lienzo: Canvas, arriba: float = 450) -> None:
    """Un título y la matriz con bordes, en una hoja apaisada (ALTO de ancho por ANCHO de alto)."""
    lienzo.setFont("Helvetica", 10)
    lienzo.drawString(72, arriba + 40, "SINT matriz de riesgos")
    for i in range(4):
        lienzo.line(72, arriba - 24 * i, 72 + 390, arriba - 24 * i)
        lienzo.line(72 + 130 * i, arriba, 72 + 130 * i, arriba - 72)
    for i, fila in enumerate(MATRIZ):
        for j, celda in enumerate(fila):
            lienzo.drawString(78 + 130 * j, arriba - 24 * i - 16, celda)


def _girar(lienzo: Canvas, giro: int) -> None:
    """Lo que se dibuje después se lee al girar la hoja `giro` grados a la derecha."""
    if giro == 90:
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
    elif giro == 270:
        lienzo.translate(0, ALTO)
        lienzo.rotate(270)
    elif giro == 180:
        lienzo.translate(ANCHO, ALTO)
        lienzo.rotate(180)


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_una_tabla_girada_se_lee_por_filas_y_con_las_letras_en_orden(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        _girar(lienzo, giro)
        _matriz(lienzo)

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]
    assert [b.tipo for b in pagina.bloques] == ["texto", "fila_tabla", "fila_tabla", "fila_tabla"]
    assert [b.orden for b in pagina.bloques] == [0, 1, 2, 3]


def test_la_caja_de_un_bloque_girado_esta_en_la_pagina_sin_girar() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _girar(lienzo, 90)
        _matriz(lienzo)

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas

    primera = pagina.bloques[1].caja  # la fila de arriba de la matriz es una columna de la página
    esperada = (ANCHO - 450, ALTO - 72 - 390, ANCHO - 450 + 24, ALTO - 72)
    assert (primera.x0, primera.y0, primera.x1, primera.y1) == pytest.approx(esperada, abs=1)


def test_una_pagina_con_rotate_que_ya_se_ve_derecha_no_se_vuelve_a_girar() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setPageRotation(90)
        _girar(lienzo, 90)
        _matriz(lienzo)

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]
    assert pagina.bloques[1].caja.x1 - pagina.bloques[1].caja.x0 == pytest.approx(390, abs=1)


def test_el_encabezado_derecho_de_una_pagina_girada_tambien_se_lee() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72, ALTO - 30, "SINT encabezado")
        _girar(lienzo, 90)
        _matriz(lienzo)

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas

    textos = [b.texto for b in pagina.bloques]
    assert sorted(textos) == sorted(["SINT encabezado", "SINT matriz de riesgos", *FILAS_MATRIZ])
    encabezado = next(b.caja for b in pagina.bloques if b.texto == "SINT encabezado")
    assert encabezado.x0 == pytest.approx(72, abs=1)
    assert encabezado.y0 < 40


def test_un_rotulo_vertical_dentro_de_una_tabla_derecha_se_lee_en_su_celda() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for x in (72, 102, 302):
            lienzo.line(x, 600, x, 500)
        for y in (600, 500):
            lienzo.line(72, y, 302, y)
        lienzo.drawString(110, 560, "SINT descripcion del riesgo")
        lienzo.saveState()
        lienzo.translate(85, 510)
        lienzo.rotate(90)
        lienzo.drawString(0, 0, "SINT tipo")
        lienzo.drawString(0, -10, "de riesgo")
        lienzo.restoreState()

    (pagina,) = leer_pdf(_pdf(dibujar)).paginas

    assert [b.texto for b in pagina.bloques] == ["SINT tipo de riesgo | SINT descripcion del riesgo"]
