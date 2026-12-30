"""`secopilot.lectores.pdf.leer_pdf`: bloques por línea y por fila de tabla, con página, caja y orden (FR-05)."""

import hashlib
from collections.abc import Callable
from io import BytesIO
from textwrap import wrap

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from secopilot.ia.extraccion import peticion_de_pagina
from secopilot.lectores import tablas
from secopilot.lectores.comun import BloqueLeido, Caja, LecturaFallida
from secopilot.lectores.pdf import leer_pdf, paginas_con_tabla_girada
from tests.fabricas.pdf import VarianteTabla, pdf_ilegible, pliego_sint, pliego_sint_s1, tabla_sint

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


def _caja(bloque: BloqueLeido) -> Caja:
    assert bloque.caja is not None, "todo bloque de un PDF lleva caja"
    return bloque.caja


def test_cada_pagina_tiene_su_numero_y_sus_bloques() -> None:
    lectura = leer_pdf(pliego_sint(3))
    assert [p.numero for p in lectura.unidades] == [1, 2, 3]
    for pagina in lectura.unidades:
        assert not pagina.requiere_ocr
        textos = [b.texto for b in pagina.bloques]
        assert f"Pagina {pagina.numero} de 3" in textos
        assert {b.localizador for b in pagina.bloques} == {f"p. {pagina.numero}"}


def test_una_linea_es_un_bloque_con_su_caja_y_orden_de_arriba_abajo() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, "SINT uno dos tres")).unidades
    assert [b.texto for b in pagina.bloques] == ["SINT uno dos tres", "Pagina 1 de 1"]
    assert [b.orden for b in pagina.bloques] == [0, 1]
    primero, segundo = pagina.bloques
    assert _caja(primero).y0 < _caja(primero).y1 <= _caja(segundo).y0 < _caja(segundo).y1
    assert 0 <= _caja(primero).x0 < _caja(primero).x1
    assert {b.tipo for b in pagina.bloques} == {"texto"}


def test_palabras_con_top_dentro_de_la_tolerancia_forman_una_linea() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(72, 700, "SINT izquierda")
        lienzo.drawString(200, 698, "derecha")  # 2 pt más abajo: misma línea
        lienzo.drawString(72, 680, "SINT otra linea")  # 20 pt más abajo: otra

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades
    assert [b.texto for b in pagina.bloques] == ["SINT izquierda derecha", "SINT otra linea"]


def test_cada_fila_de_tabla_es_un_bloque_unido_con_barra() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, tabla=TABLA)).unidades
    filas = [b for b in pagina.bloques if b.tipo == "fila_tabla"]
    assert [f.texto for f in filas] == [
        "SINT-celda-a1 | SINT-celda-b1 | SINT-celda-c1",
        "SINT-celda-a2 |  | SINT-celda-c2",  # la celda vacía queda entre barras
        "SINT-celda-a3 | SINT-celda-b3 | SINT-celda-c3",
    ]
    assert all(_caja(f).x0 < _caja(f).x1 and _caja(f).y0 < _caja(f).y1 for f in filas)
    # el texto de las celdas no se repite como línea suelta
    assert not [b for b in pagina.bloques if b.tipo == "texto" and "SINT-celda" in b.texto]


def test_el_orden_mezcla_texto_y_filas_por_top_y_x0() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, tabla=TABLA)).unidades
    assert [b.orden for b in pagina.bloques] == list(range(len(pagina.bloques)))
    tops = [_caja(b).y0 for b in pagina.bloques]
    assert tops == sorted(tops)
    assert [b.tipo for b in pagina.bloques] == ["texto", "texto", "fila_tabla", "fila_tabla", "fila_tabla"]


def test_pagina_sin_caracteres_imprimibles_requiere_ocr_y_no_tiene_bloques() -> None:
    lectura = leer_pdf(pliego_sint(3, paginas_sin_texto=[2]))
    assert [p.requiere_ocr for p in lectura.unidades] == [False, True, False]
    assert lectura.unidades[1].bloques == []
    assert lectura.unidades[0].bloques
    assert lectura.unidades[2].bloques


def test_pagina_en_blanco_requiere_ocr() -> None:
    (pagina,) = leer_pdf(_pdf(lambda lienzo: lienzo.drawString(72, 700, "   "))).unidades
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
    def _rota(pagina: object, previo: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr("secopilot.lectores.pdf._leer_pagina", _rota)
    with pytest.raises(RuntimeError, match="bug"):
        leer_pdf(pliego_sint(paginas=1))


def test_un_error_de_parseo_de_pdfminer_al_leer_una_pagina_es_ilegible(monkeypatch: pytest.MonkeyPatch) -> None:
    from pdfminer.pdfparser import PDFSyntaxError

    def _rota(pagina: object, previo: object) -> None:
        raise PDFSyntaxError("roto")

    monkeypatch.setattr("secopilot.lectores.pdf._leer_pagina", _rota)
    with pytest.raises(LecturaFallida) as info:
        leer_pdf(pliego_sint(paginas=1))
    assert info.value.causa == "lectura:pdf_ilegible"


# Texto girado: en el pliego real, la matriz de riesgos tiene una fila por riesgo y el texto de las celdas va en vertical.
MATRIZ = [
    ["SINT numero", "SINT etapa", "SINT descripcion del riesgo"],
    ["SINT uno", "SINT ejecucion", "SINT demora en la entrega"],
    ["SINT dos", "", "SINT cambio de normas"],
]
FILAS_MATRIZ = [
    "SINT numero | SINT etapa | SINT descripcion del riesgo",
    "SINT uno | SINT ejecucion | SINT demora en la entrega",
    "SINT dos |  | SINT cambio de normas",
]
ANCHO, ALTO = LETTER


def _matriz(lienzo: Canvas, giro: int = 0, arriba: float = 560) -> None:
    """Un título y la matriz con bordes; el texto de cada celda, en dos líneas, se lee al girar la hoja `giro` grados."""
    lado = 80
    lienzo.setFont("Helvetica", 8)
    lienzo.drawString(72, arriba + 20, "SINT matriz de riesgos")
    for i in range(4):
        lienzo.line(72, arriba - lado * i, 72 + 3 * lado, arriba - lado * i)
        lienzo.line(72 + lado * i, arriba, 72 + lado * i, arriba - 3 * lado)
    for i, fila in enumerate(MATRIZ):
        for j, celda in enumerate(fila):
            lienzo.saveState()
            lienzo.translate(72 + lado * (j + 0.5), arriba - lado * (i + 0.5))
            lienzo.rotate(giro)
            for n, linea in enumerate(wrap(celda, 14)):
                lienzo.drawString(-36, 20 - 10 * n, linea)
            lienzo.restoreState()


def _girado(lienzo: Canvas, giro: int, x: float, y: float, lineas: list[str]) -> None:
    lienzo.saveState()
    lienzo.translate(x, y)
    lienzo.rotate(giro)
    for n, linea in enumerate(lineas):
        lienzo.drawString(0, -12 * n, linea)
    lienzo.restoreState()


@pytest.mark.parametrize("giro", [0, 90, 270])
def test_una_tabla_con_texto_vertical_conserva_sus_filas_y_el_orden_de_las_letras(giro: int) -> None:
    (pagina,) = leer_pdf(_pdf(lambda lienzo: _matriz(lienzo, giro))).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]
    assert [b.tipo for b in pagina.bloques] == ["texto", "fila_tabla", "fila_tabla", "fila_tabla"]
    assert [b.orden for b in pagina.bloques] == [0, 1, 2, 3]
    fila = _caja(pagina.bloques[1])
    assert (fila.x0, fila.y0, fila.x1, fila.y1) == pytest.approx((72, ALTO - 560, 312, ALTO - 480), abs=1)


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_un_texto_girado_sin_tabla_se_lee_en_su_orden(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(*{90: (ANCHO, 0), 180: (ANCHO, ALTO), 270: (0, ALTO)}[giro])
        lienzo.rotate(giro)
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(100, 500, "SINT primera linea")  # cada línea empieza en otro punto
        lienzo.drawString(72, 480, "SINT segunda linea")
        lienzo.drawString(130, 460, "SINT tercera linea")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT primera linea", "SINT segunda linea", "SINT tercera linea"]


LARGO = stringWidth("SINT vertical", "Helvetica", 12)


@pytest.mark.parametrize(
    ("giro", "esperada"),  # la línea empieza en (300, ALTO - 200) y avanza hacia arriba, la izquierda o abajo
    [
        (90, (290, ALTO - 200 - LARGO, 302, ALTO - 200)),
        (180, (300 - LARGO, ALTO - 202, 300, ALTO - 190)),
        (270, (298, ALTO - 200, 310, ALTO - 200 + LARGO)),
    ],
)
def test_la_caja_de_una_linea_girada_esta_en_la_pagina_sin_girar(giro: int, esperada: tuple[float, ...]) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(300, 200)
        lienzo.rotate(giro)
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(0, 0, "SINT vertical")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    caja = _caja(pagina.bloques[0])
    assert (caja.x0, caja.y0, caja.x1, caja.y1) == pytest.approx(esperada, abs=1)


def test_una_pagina_con_rotate_que_ya_se_ve_derecha_no_se_vuelve_a_girar() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setPageRotation(90)
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        _matriz(lienzo, arriba=450)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]
    assert _caja(pagina.bloques[1]).x1 - _caja(pagina.bloques[1]).x0 == pytest.approx(240, abs=1)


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

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT tipo de riesgo | SINT descripcion del riesgo"]


def _desplazar_hoja(contenido: bytes, x: int, y: int) -> bytes:
    """El mismo PDF con el origen de la hoja en (`x`, `y`): lo que se ve no cambia de sitio respecto al papel."""
    ancho, alto = (int(v) for v in LETTER)
    antes = f"/MediaBox [ 0 0 {ancho} {alto} ]".encode()
    assert antes in contenido
    return contenido.replace(antes, f"/MediaBox [ {x} {y} {x + ancho} {y + alto} ]".encode())


@pytest.mark.parametrize("origen", [(50, 0), (0, 100), (-40, -60)])
@pytest.mark.parametrize("giro", [0, 90, 180, 270])
def test_el_origen_de_la_hoja_no_cambia_las_celdas_del_texto_girado(giro: int, origen: tuple[int, int]) -> None:
    (pagina,) = leer_pdf(_desplazar_hoja(_pdf(lambda lienzo: _matriz(lienzo, giro)), *origen)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]


@pytest.mark.parametrize("matriz", [(-1, 0, 0, -1), (0, -1, 1, 0)])  # los dos signos se anulan: derecho y a 90 grados
def test_un_cuerpo_de_letra_negativo_no_invierte_el_texto(matriz: tuple[int, int, int, int]) -> None:
    def dibujar(lienzo: Canvas) -> None:
        texto = lienzo.beginText()
        texto.setFont("Helvetica", -12)
        texto.setTextTransform(*matriz, 72, 500)
        texto.textOut("SINT texto legible")
        lienzo.drawText(texto)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT texto legible"]


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_un_parrafo_girado_junto_a_una_tabla_conserva_el_orden_de_sus_lineas(giro: int) -> None:
    parrafo = ["SINT primera linea del parrafo", "SINT segunda", "SINT tercera linea", "SINT cuarta"]

    def dibujar(lienzo: Canvas) -> None:
        _matriz(lienzo, giro)
        lienzo.translate(450, 400)
        lienzo.rotate(giro)
        for n, linea in enumerate(parrafo):
            lienzo.drawString(7 * (n % 2), -12 * n, linea)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    desde = textos.index(parrafo[0])
    assert textos[desde : desde + 4] == parrafo
    assert [t for t in textos if t not in parrafo] == ["SINT matriz de riesgos", *FILAS_MATRIZ]


def test_un_sello_vertical_de_varias_lineas_no_parte_sus_lineas_entre_el_texto() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 10)
        for n in range(12):
            lienzo.drawString(120, 700 - 20 * n, f"SINT cuerpo {n}")
        lienzo.translate(40, 500)
        lienzo.rotate(90)
        for n, linea in enumerate(["SINT sello corto", "SINT sello bastante mas largo", "SINT fin"]):
            lienzo.drawString(0, -12 * n, linea)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    cuerpo = [f"SINT cuerpo {n}" for n in range(12)]  # el sello empieza a la altura del cuarto
    assert textos == [*cuerpo[:4], "SINT sello corto", "SINT sello bastante mas largo", "SINT fin", *cuerpo[4:]]


@pytest.mark.parametrize("giro", [90, 270])
def test_una_pagina_con_rotate_lee_tambien_el_texto_vertical_respecto_a_lo_que_se_ve(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setPageRotation(90)
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        _matriz(lienzo, giro, arriba=450)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ]


def test_el_texto_debajo_de_una_tabla_va_despues_de_sus_filas() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        lienzo.drawString(72, 200, "SINT pie de la tabla")
        _matriz(lienzo)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT matriz de riesgos", *FILAS_MATRIZ, "SINT pie de la tabla"]


def test_una_pagina_girada_se_lee_en_su_orden_aunque_cambie_la_sangria() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(280, 60, "SINT nota derecha")  # al pie de la página sin girar
        for n, sangria in enumerate((300, 72, 200)):
            _girado(lienzo, 90, 100 + 150 * n, sangria, [f"SINT parrafo girado {n}", f"SINT continua {n}"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == [
        "SINT parrafo girado 0",
        "SINT continua 0",
        "SINT parrafo girado 1",
        "SINT continua 1",
        "SINT parrafo girado 2",
        "SINT continua 2",
        "SINT nota derecha",
    ]


def test_un_texto_ligeramente_inclinado_no_se_pierde() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        lienzo.translate(72, 700)
        lienzo.rotate(2)
        lienzo.drawString(0, 0, "SINT sello")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT sello"]


def test_dos_textos_verticales_separados_van_cada_uno_en_su_sitio() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _matriz(lienzo)
        for x, y, texto in ((40, 600, "SINT sello arriba"), (400, 150, "SINT nota debajo de la tabla")):
            lienzo.saveState()
            lienzo.translate(x, y)
            lienzo.rotate(90)
            lienzo.drawString(0, 0, texto)
            lienzo.restoreState()

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == [
        "SINT sello arriba",
        "SINT matriz de riesgos",
        *FILAS_MATRIZ,
        "SINT nota debajo de la tabla",
    ]


def test_el_pie_derecho_de_una_pagina_girada_no_se_mezcla_con_el_encabezado() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(60, 750, "SINT encabezado")
        lienzo.drawString(500, 30, "SINT pie")
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        for n in range(4):
            lienzo.drawString(72, 450 - 20 * n, f"SINT linea girada {n}")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == [
        "SINT encabezado",
        *(f"SINT linea girada {n}" for n in range(4)),
        "SINT pie",
    ]


def test_un_texto_reflejado_en_vertical_no_separa_sus_letras() -> None:
    def dibujar(lienzo: Canvas) -> None:
        texto = lienzo.beginText()
        texto.setFont("Helvetica", 12)
        texto.setTextTransform(1, 0, 0, -1, 72, 700)
        texto.textOut("SINT texto reflejado")
        lienzo.drawText(texto)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT texto reflejado"]


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_un_sello_girado_mas_largo_que_el_texto_no_desordena_los_parrafos(giro: int) -> None:
    parrafos = [f"SINT parrafo {n}" for n in range(4)]

    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n, parrafo in enumerate(parrafos):
            lienzo.drawString(72, 700 - 60 * n, parrafo)
        _girado(lienzo, giro, 400, 400, ["SINT firma electronica " + "0123456789" * 5])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques if "parrafo" in b.texto] == parrafos


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_una_tabla_pequena_no_desordena_una_pagina_girada(giro: int) -> None:
    parrafos = ["SINT primer parrafo", "SINT segundo parrafo bastante mas largo", "SINT tercero"]

    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for x in (500, 540, 580):
            lienzo.line(x, 60, x, 40)
        for y in (60, 40):
            lienzo.line(500, y, 580, y)
        lienzo.drawString(505, 48, "SINT a")
        lienzo.drawString(545, 48, "SINT b")
        lienzo.translate(300, 400)
        lienzo.rotate(giro)
        for n, parrafo in enumerate(parrafos):
            lienzo.drawString(0, -40 * n, parrafo)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    assert [t for t in textos if t in parrafos] == parrafos
    assert "SINT a | SINT b" in textos


def test_dos_sellos_en_el_mismo_margen_no_mezclan_sus_lineas() -> None:
    arriba = [f"SINT arriba {n}" for n in range(3)]
    abajo = [f"SINT abajo {n}" for n in range(3)]

    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(30):
            lienzo.drawString(120, 740 - 20 * n, f"SINT cuerpo {n}")
        _girado(lienzo, 90, 30, 600, arriba)
        _girado(lienzo, 90, 36, 200, abajo)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    for sello in (arriba, abajo):
        desde = textos.index(sello[0])
        assert textos[desde : desde + 3] == sello
    assert [t for t in textos if "cuerpo" in t] == [f"SINT cuerpo {n}" for n in range(30)]


def test_dos_rotulos_alineados_y_lejanos_en_un_margen_son_dos_bloques() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        lienzo.drawString(120, 400, "SINT cuerpo")
        _girado(lienzo, 90, 40, 600, ["SINT sello arriba"])
        _girado(lienzo, 90, 40, 150, ["SINT sello abajo"])
        _girado(lienzo, 90, 590, 300, ["SINT otro margen"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    cajas = {b.texto: _caja(b) for b in pagina.bloques}
    assert set(cajas) == {"SINT cuerpo", "SINT sello arriba", "SINT sello abajo", "SINT otro margen"}
    assert cajas["SINT sello arriba"].y1 < cajas["SINT cuerpo"].y0 < cajas["SINT sello abajo"].y0


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (90, 200),  # lejos de la línea del primero, aunque a la misma altura de la página
        (42, 100),  # en la línea siguiente, pero más abajo en la página
        (42, 500),  # en la línea siguiente, pero más arriba en la página
    ],
)
def test_dos_sellos_girados_independientes_no_forman_un_parrafo(x: float, y: float) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(35):
            lienzo.drawString(150, 750 - 20 * n, f"SINT cuerpo {n}")
        _girado(lienzo, 90, 30, 200, ["SINT primer sello bastante largo"])
        _girado(lienzo, 90, x, y, ["SINT otro"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    assert abs(textos.index("SINT otro") - textos.index("SINT primer sello bastante largo")) > 1


def test_una_fila_de_tabla_vacia_no_es_un_bloque() -> None:
    (pagina,) = leer_pdf(pliego_sint(1, tabla=[TABLA[0], ["", "", ""], TABLA[2]])).unidades

    assert len([b for b in pagina.bloques if b.tipo == "fila_tabla"]) == 2


def test_los_parrafos_girados_conservan_su_orden_entre_el_texto_derecho() -> None:
    parrafos = [f"SINT girado {n}" for n in range(3)]

    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(30):
            lienzo.drawString(72, 740 - 20 * n, f"SINT cuerpo {n}")
        for n, parrafo in enumerate(parrafos):  # de cabeza, el primero es el que está más abajo en la página
            _girado(lienzo, 180, 500, 300 + 100 * n, [parrafo])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    assert [t for t in textos if "girado" in t] == parrafos
    assert [t for t in textos if "cuerpo" in t] == [f"SINT cuerpo {n}" for n in range(30)]


@pytest.mark.parametrize(("x", "lineas_del_sello"), [(20, 1), (20, 5), (250, 5)])  # en el margen o entre las columnas
def test_un_sello_no_cambia_el_orden_de_un_texto_derecho_en_dos_columnas(x: float, lineas_del_sello: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 12)
        for columna, y, texto in ((72, 700, "SINT uno"), (400, 688, "SINT dos"), (72, 676, "SINT tres")):
            lienzo.drawString(columna, y, texto)
        _girado(lienzo, 90, x, 100, ["SINT firma electronica " + "0123456789" * 5] * lineas_del_sello)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques if "firma" not in b.texto] == ["SINT uno", "SINT dos", "SINT tres"]


@pytest.mark.parametrize("con_tabla", [False, True])
@pytest.mark.parametrize("giro", [90, 270])
def test_en_una_pagina_girada_cada_etiqueta_sigue_junto_a_su_valor(giro: int, con_tabla: bool) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        if con_tabla:
            for x in (500, 540, 580):
                lienzo.line(x, 60, x, 40)
            for y in (60, 40):
                lienzo.line(500, y, 580, y)
            lienzo.drawString(505, 48, "SINT a")
            lienzo.drawString(545, 48, "SINT b")  # con una sola celda con texto sería un recuadro (EBI-159)
        lienzo.translate(300, 400)
        lienzo.rotate(giro)
        for n in range(4):
            lienzo.setFont("Helvetica", 8)
            lienzo.drawString(-300, -20 * n, f"SINT concepto {n}")
            lienzo.setFont("Helvetica", 10)  # otro cuerpo de letra en la misma línea
            lienzo.drawString(50, -20 * n, f"valor {n}")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques if b.tipo == "texto"]
    assert textos == [f"SINT concepto {n} valor {n}" for n in range(4)]


def _cuadricula(lienzo: Canvas, filas: int) -> None:
    """Una tabla de dos columnas con su borde superior izquierdo en (400, 160)."""
    for x in (400, 460, 520):
        lienzo.line(x, 160, x, 160 - 20 * filas)
    for n in range(filas + 1):
        lienzo.line(400, 160 - 20 * n, 520, 160 - 20 * n)
    for n in range(filas):
        lienzo.drawString(405, 148 - 20 * n, f"SINT a{n}")
        lienzo.drawString(465, 148 - 20 * n, f"SINT b{n}")


def test_un_texto_al_lado_de_una_tabla_va_entre_sus_filas() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        _cuadricula(lienzo, 2)
        lienzo.drawString(72, 138, "SINT nota")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT a0 | SINT b0", "SINT nota", "SINT a1 | SINT b1"]


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_en_una_pagina_girada_las_filas_de_una_tabla_van_juntas_y_como_se_ven(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        _cuadricula(lienzo, 3)
        _girado(lienzo, giro, 250, 450, [f"SINT linea {n}" for n in range(6)])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques if b.tipo == "fila_tabla"] == [f"SINT a{n} | SINT b{n}" for n in range(3)]
    assert [b.texto for b in pagina.bloques if b.tipo == "texto"] == [f"SINT linea {n}" for n in range(6)]


def test_un_hueco_grande_no_parte_una_linea_derecha() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT valor")
        lienzo.drawString(450, 700, "SINT 100")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT valor SINT 100"]


@pytest.mark.parametrize(("hueco", "esperados"), [(20, ["SINT a SINT b"]), (80, ["SINT a", "SINT b"])])
def test_un_rotulo_girado_se_parte_solo_donde_hay_un_hueco_grande(hueco: float, esperados: list[str]) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(3):
            lienzo.drawString(150, 500 - 20 * n, "SINT cuerpo")
        _girado(lienzo, 90, 40, 300, ["SINT a"])
        _girado(lienzo, 90, 40, 300 + stringWidth("SINT a", "Helvetica", 8) + hueco, ["SINT b"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert sorted(b.texto for b in pagina.bloques if b.texto != "SINT cuerpo") == esperados


def test_dos_sellos_en_direcciones_opuestas_van_cada_uno_a_su_altura() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(30):
            lienzo.drawString(150, 740 - 20 * n, f"SINT cuerpo {n}")
        _girado(lienzo, 90, 30, 200, ["SINT sello de abajo"])
        _girado(lienzo, 270, 590, 725, ["SINT sello de arriba"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    assert textos.index("SINT sello de arriba") < textos.index("SINT cuerpo 3")
    assert textos.index("SINT sello de abajo") > textos.index("SINT cuerpo 20")


@pytest.mark.parametrize("giro", [55, 90, 180, 270])
def test_el_texto_girado_no_cambia_el_orden_del_texto_derecho_ni_de_las_tablas(giro: int) -> None:
    def derecho(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        lienzo.drawString(400, 700, "SINT tabla A")
        lienzo.saveState()
        lienzo.translate(0, 530)
        _cuadricula(lienzo, 2)
        lienzo.restoreState()
        lienzo.drawString(72, 400, "SINT izquierda")
        lienzo.drawString(300, 390, "SINT derecha")
        lienzo.drawString(72, 380, "SINT izquierda otra vez")
        lienzo.drawString(400, 170, "SINT tabla B")
        _cuadricula(lienzo, 2)

    def con_sello(lienzo: Canvas) -> None:
        derecho(lienzo)
        _girado(lienzo, giro, 250, 250, ["FIRMA ELECTRONICA"] * 12)

    esperado = [b.texto for b in leer_pdf(_pdf(derecho)).unidades[0].bloques]
    obtenido = [b.texto for b in leer_pdf(_pdf(con_sello)).unidades[0].bloques]

    assert len(esperado) == 9
    assert [t for t in obtenido if t in esperado] == esperado


def test_una_lista_girada_no_separa_las_etiquetas_de_sus_valores() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(8):
            lienzo.drawString(250, 740 - 20 * n, f"SINT cuerpo {n}")
        _girado(lienzo, 90, 100, 100, [f"SINT concepto {n}" for n in range(4)])
        _girado(lienzo, 90, 100, 300, [f"valor {n}" for n in range(4)])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    girados = [b.texto for b in pagina.bloques if "cuerpo" not in b.texto]
    assert girados == [f"SINT concepto {n} valor {n}" for n in range(4)]


def test_dos_sellos_en_direcciones_opuestas_debajo_del_texto_van_por_su_altura() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        lienzo.drawString(150, 740, "SINT cuerpo")
        _girado(lienzo, 90, 30, 60, ["SINT sello largo de abajo"])
        _girado(lienzo, 270, 590, 600, ["SINT arriba"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == ["SINT cuerpo", "SINT arriba", "SINT sello largo de abajo"]


@pytest.mark.parametrize(("x_abajo", "x_arriba"), [(200, 550), (550, 200)])
def test_un_texto_de_cabeza_no_espera_a_otro_que_esta_al_lado(x_abajo: float, x_arriba: float) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 8)
        for n in range(30):
            lienzo.drawString(250, 740 - 20 * n, f"SINT cuerpo {n}")
        _girado(lienzo, 180, x_abajo, 200, ["SINT abajo"])
        _girado(lienzo, 180, x_arriba, 700, ["SINT arriba"])

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    textos = [b.texto for b in pagina.bloques]
    assert textos.index("SINT arriba") < textos.index("SINT cuerpo 5")
    assert textos.index("SINT abajo") > textos.index("SINT cuerpo 20")


def _en_diagonal(lienzo: Canvas, texto: str, x: float, y: float, angulo: float = 45.0, cuerpo: float = 36.0) -> None:
    lienzo.saveState()
    lienzo.translate(x, y)
    lienzo.rotate(angulo)
    lienzo.setFont("Helvetica", cuerpo)
    lienzo.drawString(0, 0, texto)
    lienzo.restoreState()


def _marcas(pdf: bytes) -> list[str]:
    (pagina,) = leer_pdf(pdf).unidades
    return [b.texto for b in pagina.bloques if b.tipo == "marca_agua"]


@pytest.mark.parametrize(
    ("angulo", "es_marca"),
    [
        (14, False),
        (15, True),
        (45, True),
        (75, True),
        (76, False),
        (90, False),
        (135, True),
        (-45, True),
        (-2, False),
        (195, True),
        (255, True),
        (284, False),
    ],
)
def test_es_diagonal_el_texto_entre_15_y_75_grados_de_cualquier_cuadrante(angulo: float, es_marca: bool) -> None:
    pdf = _pdf(lambda lienzo: _en_diagonal(lienzo, "SINT marca", 300, 400, angulo))
    assert _marcas(pdf) == (["SINT marca"] if es_marca else [])


def test_una_marca_dibujada_letra_a_letra_es_un_solo_bloque_con_sus_espacios() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(150, 250)
        lienzo.rotate(45)
        lienzo.setFont("Helvetica", 36)
        for n, letra in reversed(list(enumerate("SINT  COPIA"))):  # el orden en el PDF no es el de escritura
            if letra != " ":
                lienzo.drawString(stringWidth("SINT  COPIA"[:n], "Helvetica", 36), 0, letra)

    assert _marcas(_pdf(dibujar)) == ["SINT COPIA"]


def test_una_marca_repetida_da_un_bloque_por_linea_de_base_de_arriba_abajo() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _en_diagonal(lienzo, "SINT abajo", 250, 100)
        _en_diagonal(lienzo, "SINT arriba", 100, 450)
        _en_diagonal(lienzo, "SINT otro angulo", 100, 450, -45)

    assert sorted(_marcas(_pdf(dibujar))) == ["SINT abajo", "SINT arriba", "SINT otro angulo"]
    (pagina,) = leer_pdf(_pdf(dibujar)).unidades
    assert [b.orden for b in pagina.bloques] == [0, 1, 2]
    assert [_caja(b).y0 for b in pagina.bloques] == sorted(_caja(b).y0 for b in pagina.bloques)


def test_la_caja_de_una_marca_envuelve_las_cuatro_esquinas_de_sus_letras() -> None:
    pdf = _pdf(lambda lienzo: _en_diagonal(lienzo, "M", 300, 400, 45, 100))
    (pagina,) = leer_pdf(pdf).unidades
    (marca,) = pagina.bloques
    # El cuadro de la letra (ancho 83,3 y alto 100) girado 45 grados mide (83,3 + 100) / raíz de 2 por cada lado.
    lado = (83.3 + 100) / 2**0.5
    assert _caja(marca).x1 - _caja(marca).x0 == pytest.approx(lado, abs=1)
    assert _caja(marca).y1 - _caja(marca).y0 == pytest.approx(lado, abs=1)


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_en_una_pagina_con_rotate_cuenta_el_angulo_con_que_se_ve(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setPageRotation(giro)
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(100, 100, "SINT linea")
        _en_diagonal(lienzo, "SINT marca", 300, 300)

    assert _marcas(_pdf(dibujar)) == ["SINT marca"]


def test_una_marca_reflejada_se_separa_en_el_orden_en_que_avanza() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(450, 250)
        lienzo.scale(-1, 1)
        _en_diagonal(lienzo, "SINT marca", 0, 0)

    assert _marcas(_pdf(dibujar)) == ["SINT marca"]


def test_un_cuerpo_negativo_no_invierte_la_marca() -> None:
    pdf = _pdf(lambda lienzo: _en_diagonal(lienzo, "SINT marca", 450, 550, 45, -36))
    assert _marcas(pdf) == ["SINT marca"]


def test_una_pagina_con_solo_marca_requiere_ocr_y_conserva_la_marca() -> None:
    (pagina,) = leer_pdf(_pdf(lambda lienzo: _en_diagonal(lienzo, "SINT marca", 150, 250))).unidades
    assert pagina.requiere_ocr
    assert [(b.tipo, b.texto, b.orden) for b in pagina.bloques] == [("marca_agua", "SINT marca", 0)]


def test_los_espacios_en_diagonal_no_dan_un_bloque_de_marca() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(100, 100, "SINT linea")
        _en_diagonal(lienzo, "   ", 300, 300)

    assert _marcas(_pdf(dibujar)) == []


def test_una_marca_no_cambia_el_orden_de_una_pagina_de_texto_girado_con_tabla() -> None:
    def con_marca(lienzo: Canvas) -> None:
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        _matriz(lienzo, arriba=450)
        _en_diagonal(lienzo, "SINT marca " * 3, 100, 100)

    def sin_marca(lienzo: Canvas) -> None:
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        _matriz(lienzo, arriba=450)

    (limpia,) = leer_pdf(_pdf(sin_marca)).unidades
    (marcada,) = leer_pdf(_pdf(con_marca)).unidades
    assert marcada.bloques[: len(limpia.bloques)] == limpia.bloques
    assert [b.tipo for b in marcada.bloques[len(limpia.bloques) :]] == ["marca_agua"]


def test_una_pagina_con_texto_y_marca_no_requiere_ocr() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT linea")
        _en_diagonal(lienzo, "SINT marca", 150, 250)

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades
    assert not pagina.requiere_ocr
    assert [b.tipo for b in pagina.bloques] == ["texto", "marca_agua"]


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_en_una_pagina_con_rotate_la_marca_no_cambia_los_demas_bloques_y_queda_dentro(giro: int) -> None:
    def sin_marca(lienzo: Canvas) -> None:
        lienzo.setPageRotation(giro)
        _matriz(lienzo, arriba=450)
        lienzo.drawString(72, 100, "SINT pie")

    def con_marca(lienzo: Canvas) -> None:
        sin_marca(lienzo)
        _en_diagonal(lienzo, "SINT marca", 200, 250)

    (limpia,) = leer_pdf(_pdf(sin_marca)).unidades
    (marcada,) = leer_pdf(_pdf(con_marca)).unidades

    assert limpia.bloques
    assert [b for b in marcada.bloques if b.tipo != "marca_agua"] == limpia.bloques
    (marca,) = [b for b in marcada.bloques if b.tipo == "marca_agua"]
    ancho, alto = LETTER  # reportlab ya compensa /Rotate en la MediaBox: la página vista es siempre carta vertical
    assert 0 <= _caja(marca).x0 < _caja(marca).x1 <= ancho
    assert 0 <= _caja(marca).y0 < _caja(marca).y1 <= alto


@pytest.mark.parametrize(("separacion", "esperadas"), [(2, ["SINT marca"]), (4, ["SINT", "marca"])])
def test_dos_lineas_de_base_paralelas_se_agrupan_solo_si_distan_hasta_3_pt(
    separacion: float, esperadas: list[str]
) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(150, 250)
        lienzo.rotate(45)
        lienzo.setFont("Helvetica", 36)
        lienzo.drawString(0, 0, "SINT")
        lienzo.drawString(stringWidth("SINT  ", "Helvetica", 36), separacion, "marca")

    assert sorted(_marcas(_pdf(dibujar))) == esperadas


@pytest.mark.parametrize(("hueco", "esperada"), [(0.45, "AB"), (0.55, "A B")])  # en anchuras de la letra anterior
def test_en_una_marca_hay_un_espacio_solo_si_el_hueco_supera_media_anchura(hueco: float, esperada: str) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(150, 250)
        lienzo.rotate(45)
        lienzo.setFont("Helvetica", 36)
        lienzo.drawString(0, 0, "A")
        lienzo.drawString(stringWidth("A", "Helvetica", 36) * (1 + hueco), 0, "B")

    assert _marcas(_pdf(dibujar)) == [esperada]


def _rejilla_sint(lienzo: Canvas, filas: list[list[str]], equis: list[float], arriba: float = 600) -> None:
    lienzo.setFont("Helvetica", 10)
    for i in range(len(filas) + 1):
        lienzo.line(equis[0], arriba - 24 * i, equis[-1], arriba - 24 * i)
    for x in equis:
        lienzo.line(x, arriba, x, arriba - 24 * len(filas))
    for i, fila in enumerate(filas):
        for j, texto in enumerate(fila):
            lienzo.drawString(equis[j] + 6, arriba - 24 * i - 16, texto)


def test_una_columna_de_numeracion_sin_borde_no_se_mezcla_con_la_celda_de_al_lado() -> None:
    (pagina,) = leer_pdf(tabla_sint(VarianteTabla.numero_de_fila)).unidades

    filas = [b.texto for b in pagina.bloques if b.tipo == "fila_tabla"]

    assert filas[0] == "1 | SINT garantia de seriedad | SINT poliza"


def test_un_encabezado_combinado_se_repite_solo_en_las_filas_de_encabezado() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 10)
        for y in (600, 576, 552, 528, 504):
            lienzo.line(72, y, 472, y)
        for x in (72, 472):
            lienzo.line(x, 600, x, 504)
        lienzo.line(172, 600, 172, 504)
        lienzo.line(322, 576, 322, 528)
        lienzo.drawString(78, 584, "SINT Nombre")
        lienzo.drawString(250, 584, "SINT Rango de valores permitidos")  # cruza el borde que falta
        for y, fila in ((560, ["", "SINT min", "SINT max"]), (536, ["SINT liquidez", "1", "2"])):
            for x, texto in zip((78, 178, 328), fila, strict=True):
                lienzo.drawString(x, y, texto)
        lienzo.drawString(178, 512, "SINT nota que ocupa las dos columnas de la derecha")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [(b.tipo, b.texto) for b in pagina.bloques] == [
        (
            "encabezado",
            "SINT Nombre | SINT Rango de valores permitidos SINT min | SINT Rango de valores permitidos SINT max",
        ),
        ("fila_tabla", "SINT liquidez | 1 | 2"),
        ("fila_tabla", " | SINT nota que ocupa las dos columnas de la derecha | "),
    ]


def test_la_continuacion_solo_es_la_primera_tabla_de_la_pagina_siguiente() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rejilla_sint(lienzo, [["SINT Item", "SINT Minimo"], ["1", "2"]], [72, 222, 372])
        lienzo.showPage()
        lienzo.drawString(72, 700, "SINT pagina sin tabla")
        lienzo.showPage()
        _rejilla_sint(lienzo, [["3", "4"]], [72, 222, 372])

    _, _, ultima = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto_extraccion for b in ultima.bloques if b.tipo == "fila_tabla"] == [None]


def test_la_pagina_con_la_senal_de_tabla_girada_se_cuenta() -> None:
    assert paginas_con_tabla_girada(tabla_sint(VarianteTabla.girada_sin_rotate)) == [1]
    for derecha in (VarianteTabla.celdas_verticales, VarianteTabla.encabezado_arriba):
        assert paginas_con_tabla_girada(tabla_sint(derecha)) == []


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_una_hoja_girada_entera_se_lee_en_la_orientacion_del_texto(giro: int) -> None:
    ancho, alto = LETTER

    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(*{90: (ancho, 0), 180: (ancho, alto), 270: (0, alto)}[giro])
        lienzo.rotate(giro)
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72, 500, "SINT antes")
        _rejilla_sint(lienzo, [["SINT Cargo", "SINT Cantidad"], ["SINT director", "2"]], [72, 222, 372], arriba=450)
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72, 300, "SINT despues")

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert [b.texto for b in pagina.bloques] == [
        "SINT antes",
        "SINT Cargo | SINT Cantidad",
        "SINT director | 2",
        "SINT despues",
    ]
    assert all(b.caja is not None and 0 <= b.caja.x0 < b.caja.x1 <= ancho for b in pagina.bloques)


def test_una_pagina_sin_tabla_pide_al_modelo_lo_mismo_que_antes_de_normalizar() -> None:
    # Las huellas del contenido que daba el lector anterior (`c4fccc1`): así las grabaciones siguen valiendo.
    huellas = [
        hashlib.sha256(
            peticion_de_pagina("S", u.numero, [b.texto_extraccion or b.texto for b in u.bloques])
            .mensajes[0]
            .contenido.encode()
        ).hexdigest()
        for u in leer_pdf(pliego_sint_s1()).unidades
    ]

    assert huellas == [
        "ff5e9bf2f526618fed25255071f02c7f7e9fa3c85cd513c545702345725c98b5",
        "0f0c67dea366af26192e47c7bf6722eee7258c4ad8b46eb1685f3740dc601fcf",
        "8e22362dbd8767488117f47623030b32af35807b5b8a245f7d409334cc5a9abc",
    ]


def _rejilla_suelta(lienzo: Canvas, arriba: float, filas: int, columnas: int = 2) -> None:
    for i in range(filas + 1):
        lienzo.line(72, arriba - 24 * i, 72 + 150 * columnas, arriba - 24 * i)
    for j in range(columnas + 1):
        lienzo.line(72 + 150 * j, arriba, 72 + 150 * j, arriba - 24 * filas)


def _escribir(lienzo: Canvas, arriba: float, filas: list[list[str]]) -> None:
    for i, fila in enumerate(filas):
        for j, texto in enumerate(fila):
            lienzo.drawString(78 + 150 * j, arriba - 24 * i - 16, texto)


def test_un_recuadro_vacio_no_consume_el_encabezado_que_se_hereda() -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setFont("Helvetica", 10)
    _rejilla_suelta(lienzo, 700, 2)
    _escribir(lienzo, 700, [["SINT Indicador", "SINT Minimo"], ["SINT liquidez", "1,50"]])
    lienzo.showPage()
    lienzo.setFont("Helvetica", 10)
    _rejilla_suelta(lienzo, 700, 1)  # recuadro con borde y sin texto
    _rejilla_suelta(lienzo, 600, 1)
    _escribir(lienzo, 600, [["SINT capital", "3,00"]])
    lienzo.showPage()
    lienzo.save()

    segunda = leer_pdf(salida.getvalue()).unidades[1]

    (fila,) = [b for b in segunda.bloques if b.tipo == "fila_tabla"]
    assert fila.texto_extraccion == "SINT Indicador: SINT capital | SINT Minimo: 3,00"
    assert fila.localizador == "p. 2, tabla 1, fila 1"


def test_un_espacio_entre_palabras_sobre_el_borde_de_columna_no_parte_la_celda() -> None:
    texto = "SINT garantia de"

    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica", 10)
        for y in (700, 676, 652):
            lienzo.line(72, y, 372, y)
        for x in (72, 372):
            lienzo.line(x, 700, x, 652)
        lienzo.line(222, 700, 222, 676)  # solo la primera fila tiene la columna
        _escribir(lienzo, 700, [["SINT Requisito", "SINT Soporte"]])
        antes = stringWidth("SINT garantia", "Helvetica", 10)
        lienzo.drawString(222 - antes - 1, 660, texto)  # el espacio cae sobre x = 222

    (pagina,) = leer_pdf(_pdf(dibujar)).unidades

    assert pagina.bloques[-1].texto.strip(" |") == texto


def test_la_caja_de_un_registro_transpuesto_es_la_de_su_columna() -> None:
    (pagina,) = leer_pdf(tabla_sint(VarianteTabla.encabezado_izquierda)).unidades

    primero, segundo = [b for b in pagina.bloques if b.tipo == "fila_tabla"]

    assert _caja(primero) == pytest.approx(Caja(232, 150, 392, 222))
    assert _caja(segundo) == pytest.approx(Caja(392, 150, 552, 222))


def test_una_tabla_de_texto_nativo_sin_estructura_marca_su_pagina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tablas, "PARES_MAX", 10)

    (pagina,) = leer_pdf(tabla_sint(VarianteTabla.encabezado_arriba)).unidades

    assert pagina.tabla_sin_estructura
    assert pagina.encabezado_final is None
    assert {b.tipo for b in pagina.bloques} == {"texto"}
    assert any(b.texto == "SINT liquidez | SINT activo sobre pasivo | 1,50" for b in pagina.bloques)
