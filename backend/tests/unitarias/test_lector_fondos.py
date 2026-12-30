"""`leer_pdf` con fondos, recuadros y texto superpuesto (change `fondos-y-texto-superpuesto`, FR-05 y FR-07)."""

from collections.abc import Callable
from io import BytesIO

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores.comun import BloqueLeido
from secopilot.lectores.pdf import leer_pdf, paginas_con_tabla_girada

Dibujo = Callable[[Canvas], None]


def _paginas(*dibujos: Dibujo) -> list[list[BloqueLeido]]:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    for dibujar in dibujos:
        lienzo.setFont("Helvetica", 10)
        dibujar(lienzo)
        lienzo.showPage()
    lienzo.save()
    return [unidad.bloques for unidad in leer_pdf(salida.getvalue()).unidades]


def _bloques(dibujar: Dibujo) -> list[tuple[str, str]]:
    (bloques,) = _paginas(dibujar)
    return [(b.tipo, b.texto) for b in bloques]


def _rect(lienzo: Canvas, x: float, y: float, ancho: float, alto: float, gris: float, trazo: int = 0) -> None:
    lienzo.saveState()
    lienzo.setFillGray(gris)
    lienzo.rect(x, y, ancho, alto, stroke=trazo, fill=1)
    lienzo.restoreState()


def _rejilla(lienzo: Canvas, arriba: float, filas: list[list[str]], ancho: float = 150) -> None:
    columnas = len(filas[0])
    for i in range(len(filas) + 1):
        lienzo.line(72, arriba - 24 * i, 72 + ancho * columnas, arriba - 24 * i)
    for j in range(columnas + 1):
        lienzo.line(72 + ancho * j, arriba, 72 + ancho * j, arriba - 24 * len(filas))
    for i, fila in enumerate(filas):
        for j, texto in enumerate(fila):
            lienzo.drawString(78 + ancho * j, arriba - 24 * i - 16, texto)


PARRAFO = ["SINT primer renglon", "SINT segundo renglon", "SINT tercer renglon"]


def _parrafo(lienzo: Canvas, fondo: Callable[[Canvas], None], ancho: float = 468, trazo: int = 0) -> None:
    for i, linea in enumerate(PARRAFO):
        base = 700 - 14 * i
        fondo(lienzo)
        lienzo.rect(72, base - 4, ancho / 2, 14, stroke=trazo, fill=1)
        lienzo.rect(72 + ancho / 2, base - 4, ancho / 2, 14, stroke=trazo, fill=1)
        lienzo.setFillGray(0)
        lienzo.drawString(74, base, linea)


@pytest.mark.parametrize(
    "fondo",
    [
        lambda lienzo: lienzo.setFillGray(1),
        lambda lienzo: lienzo.setFillColorRGB(1, 1, 1),
        lambda lienzo: lienzo.setFillColorCMYK(0, 0, 0, 0),
    ],
    ids=["gris", "rgb", "cmyk"],
)
def test_un_relleno_blanco_no_es_un_borde(fondo: Dibujo) -> None:
    assert _bloques(lambda lienzo: _parrafo(lienzo, fondo)) == [("texto", linea) for linea in PARRAFO]


def test_un_rectangulo_blanco_con_trazo_si_es_un_borde() -> None:
    def dibujar(lienzo: Canvas) -> None:
        for y, fila in ((676, ("SINT uno", "SINT dos")), (652, ("SINT tres", "SINT cuatro"))):
            for x, texto in zip((72, 222), fila, strict=True):
                _rect(lienzo, x, y, 150, 24, 1, trazo=1)
                lienzo.drawString(x + 6, y + 8, texto)

    assert [texto for _, texto in _bloques(dibujar)] == ["SINT uno | SINT dos", "SINT tres | SINT cuatro"]


def test_un_subrayado_suelto_entre_parrafos_no_hace_una_tabla() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _parrafo(lienzo, lambda c: c.setFillGray(1))
        lienzo.setFillColorRGB(0, 0, 1)
        lienzo.rect(72, 670, 90, 0.6, stroke=0, fill=1)

    assert _bloques(dibujar) == [("texto", linea) for linea in PARRAFO]


def test_unas_lineas_blancas_sobre_el_papel_no_forman_una_tabla() -> None:
    def dibujar(lienzo: Canvas) -> None:
        for y in (700, 676, 652):
            _rect(lienzo, 72, y, 300, 0.5, 1)
        for x in (72, 222, 372):
            _rect(lienzo, x, 652, 0.5, 48, 1)
        for y, fila in ((684, ("SINT uno", "SINT dos")), (660, ("SINT tres", "SINT cuatro"))):
            for x, texto in zip((78, 228), fila, strict=True):
                lienzo.drawString(x, y, texto)

    assert _bloques(dibujar) == [("texto", "SINT uno SINT dos"), ("texto", "SINT tres SINT cuatro")]


@pytest.mark.parametrize(("alto", "partida"), [(1.9, True), (2.1, False)])
def test_un_relleno_es_ancho_desde_2_puntos(alto: float, partida: bool) -> None:
    """Dentro de una tabla dibujada, un relleno de color fino es un borde y parte la fila; uno ancho, no."""

    def dibujar(lienzo: Canvas) -> None:
        for y in (700, 676, 632):
            lienzo.line(72, y, 372, y)
        for x in (72, 222, 372):
            lienzo.line(x, 700, x, 632)
        lienzo.drawString(78, 684, "SINT Item")
        lienzo.drawString(228, 684, "SINT Detalle")
        lienzo.drawString(78, 660, "SINT uno")
        lienzo.drawString(228, 660, "SINT primero")
        lienzo.drawString(228, 638, "SINT segundo")
        _rect(lienzo, 72, 652, 300, alto, 0.4)

    filas = [texto for tipo, texto in _bloques(dibujar) if tipo == "fila_tabla"]

    enteras = ["SINT uno | SINT primero SINT segundo"]
    assert filas == [
        "SINT Item | SINT Detalle",
        *(["SINT uno | SINT primero", " | SINT segundo"] if partida else enteras),
    ]


@pytest.mark.parametrize(("desfase", "tablas"), [(0.0, 1), (3.0, 0)])
def test_un_blanco_solo_cuenta_si_sus_lados_coinciden_con_los_de_un_color(desfase: float, tablas: int) -> None:
    """Tabla cebreada: las filas blancas siguen siendo tabla; un fondo blanco de otro ancho, no."""

    def dibujar(lienzo: Canvas) -> None:
        for j, x in enumerate((72, 272)):
            _rect(lienzo, x, 676, 200, 24, 0.75)
            _rect(lienzo, x + desfase, 652, 200, 24, 1)
            lienzo.drawString(x + 6, 684, ("SINT Indicador", "SINT Minimo")[j])
            lienzo.drawString(x + 6, 660, ("SINT liquidez", "1,50")[j])

    filas = [texto for tipo, texto in _bloques(dibujar) if tipo == "fila_tabla"]

    assert filas.count("SINT liquidez | 1,50") == tablas


# --- Recuadros y herencia ------------------------------------------------------------------------------------------

PRIMERA = [["SINT Indicador", "SINT Minimo"], ["SINT liquidez", "1,50"]]


AVISO = [["SINT aviso en un recuadro"], ["SINT de dos renglones"]]


def _pares(bloques: list[BloqueLeido]) -> list[str | None]:
    return [b.texto_extraccion for b in bloques if b.tipo == "fila_tabla"]


def test_una_continuacion_con_una_sola_celda_con_texto_hereda_y_sigue_siendo_tabla() -> None:
    _, segunda = _paginas(
        lambda lienzo: _rejilla(lienzo, 700, PRIMERA),
        lambda lienzo: _rejilla(lienzo, 700, [["SINT nota final", ""], ["SINT otra nota", ""]]),
    )

    assert _pares(segunda) == ["SINT Indicador: SINT nota final", "SINT Indicador: SINT otra nota"]


def test_un_recuadro_corta_la_continuacion_entre_las_tablas_que_separa() -> None:
    def segunda_pagina(lienzo: Canvas) -> None:
        _rejilla(lienzo, 700, AVISO, ancho=400)
        _rejilla(lienzo, 600, [["SINT capital", "3,00"]])

    _, segunda = _paginas(lambda lienzo: _rejilla(lienzo, 700, PRIMERA), segunda_pagina)

    assert [(b.tipo, b.localizador) for b in segunda] == [
        ("texto", "p. 2"),
        ("texto", "p. 2"),
        ("fila_tabla", "p. 2, tabla 1, fila 1"),
    ]
    assert _pares(segunda) == [None]


def test_un_recuadro_al_final_de_la_pagina_no_deja_encabezado() -> None:
    def primera_pagina(lienzo: Canvas) -> None:
        _rejilla(lienzo, 700, PRIMERA)
        _rejilla(lienzo, 500, AVISO, ancho=400)

    _, segunda = _paginas(primera_pagina, lambda lienzo: _rejilla(lienzo, 700, [["SINT capital", "3,00"]]))

    assert _pares(segunda) == [None]


# --- Tabla girada con fondos ---------------------------------------------------------------------------------------


def _girada_con_fondos(lienzo: Canvas, recuadro: bool = False) -> None:
    """Toda la hoja girada sin `/Rotate`, con un fondo blanco detrás de cada celda."""
    ancho = LETTER[0]
    lienzo.translate(ancho, 0)
    lienzo.rotate(90)
    lienzo.setFont("Helvetica", 10)
    lienzo.drawString(72, 500, "SINT anexo de prueba")
    for i in range(2):
        for j in range(2):
            _rect(lienzo, 73 + 150 * j, 453 - 24 * i, 148, 14, 1)
    _rejilla(lienzo, 472, PRIMERA)
    if recuadro:  # su texto va derecho en la página, en otra dirección que el resto
        lienzo.line(500, 472, 700, 472)
        lienzo.line(500, 422, 700, 422)  # dos celdas y texto en una: es un recuadro, no una tabla
        lienzo.line(500, 372, 700, 372)
        lienzo.line(500, 472, 500, 372)
        lienzo.line(700, 472, 700, 372)
        lienzo.saveState()
        lienzo.translate(600, 400)
        lienzo.rotate(-90)
        lienzo.drawString(-20, 0, "SINT sello")
        lienzo.restoreState()


def test_una_tabla_girada_con_fondos_se_lee_en_la_orientacion_del_texto() -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    _girada_con_fondos(lienzo)
    lienzo.showPage()
    lienzo.save()

    assert paginas_con_tabla_girada(salida.getvalue()) == [1]
    assert _bloques(_girada_con_fondos) == [
        ("texto", "SINT anexo de prueba"),
        ("encabezado", "SINT Indicador | SINT Minimo"),
        ("fila_tabla", "SINT liquidez | 1,50"),
    ]


def test_en_una_hoja_girada_no_se_pierde_el_texto_de_un_recuadro_en_otra_direccion() -> None:
    bloques = _bloques(lambda lienzo: _girada_con_fondos(lienzo, recuadro=True))

    assert ("texto", "SINT sello") in bloques
    assert ("fila_tabla", "SINT liquidez | 1,50") in bloques


# --- Texto superpuesto ---------------------------------------------------------------------------------------------


def _encima(lienzo: Canvas, debajo: str, antes: str, numero: str, x: float = 72, y: float = 700) -> None:
    """`numero` en negrita sobre `debajo`, dibujado después y donde acaba `antes`."""
    lienzo.setFont("Helvetica", 10)
    lienzo.drawString(x, y, debajo)
    lienzo.setFont("Helvetica-Bold", 10)
    lienzo.drawString(x + stringWidth(antes, "Helvetica", 10), y, numero)


@pytest.mark.parametrize("palabra", ["SINT carro", "SINT 1.000", "SINT LLAVE 00,00"])
def test_un_caracter_repetido_no_se_pierde(palabra: str) -> None:
    assert _bloques(lambda lienzo: lienzo.drawString(72, 700, palabra)) == [("texto", palabra)]


@pytest.mark.parametrize(("solape", "texto"), [(1.0, "SINT AV"), (5.0, "SINT A V")])
def test_dos_trazos_que_se_rozan_no_se_separan(solape: float, texto: str) -> None:
    """Una cursiva o un `kerning` solapa poco: menos de un tercio del carácter más estrecho (6,67 pt)."""

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT A")
        lienzo.setFont("Helvetica-Oblique", 10)
        lienzo.drawString(72 + stringWidth("SINT A", "Helvetica", 10) - solape, 700, "V")

    assert _bloques(dibujar) == [("texto", texto)]


def test_un_numero_dibujado_despues_con_la_misma_fuente_tambien_sale_entero() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT debe firmar la carta")
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700, "14")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar la carta 14")]


def test_un_espacio_suelto_no_parte_el_numero_que_se_aparta() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _encima(lienzo, "SINT debe firmar", "SINT debe f", "14")
        fin = 72 + stringWidth("SINT debe firmar", "Helvetica", 10)
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(fin + 9, 700, " ")  # donde queda la mitad del número al apartarlo

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14")]


def test_lo_que_sigue_en_la_linea_queda_detras_y_con_su_caja() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _encima(lienzo, "SINT debe firmar la carta", "SINT debe f", "14")
        _encima(lienzo, "SINT otra columna", "SINT o", "15", x=300)

    (bloques,) = _paginas(dibujar)

    assert [b.texto for b in bloques] == ["SINT debe firmar la carta 14 SINT otra columna 15"]
    caja = bloques[0].caja
    fin = 300 + stringWidth("SINT otra columna", "Helvetica", 10)
    assert caja is not None
    assert (caja.x0, caja.x1) == pytest.approx((72, fin))


def test_un_numero_sobre_un_texto_partido_en_trazos_no_corta_las_palabras() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT debe fir")
        lienzo.setFont("Helvetica-Oblique", 10)
        lienzo.drawString(72 + stringWidth("SINT debe fir", "Helvetica", 10), 700, "mar la carta")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700, "14")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar la carta 14")]


def test_tres_textos_encima_salen_cada_uno_entero() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _encima(lienzo, "SINT debe firmar", "SINT debe f", "14")
        lienzo.setFont("Helvetica-Oblique", 10)
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700, "99")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14 99")]


@pytest.mark.parametrize("giro", [90, 270])
def test_en_texto_girado_los_trazos_pisados_tambien_salen_enteros(giro: int) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.translate(300, 400)
        lienzo.rotate(giro)
        _encima(lienzo, "SINT debe firmar", "SINT debe f", "14", x=0, y=0)

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14")]


def test_la_caja_de_un_texto_pisado_es_la_de_la_pagina() -> None:
    (bloques,) = _paginas(lambda lienzo: _encima(lienzo, "SINT debe firmar", "SINT debe f", "14"))

    (bloque,) = bloques
    assert bloque.caja is not None
    fin = 72 + stringWidth("SINT debe firmar", "Helvetica", 10)
    assert (bloque.caja.x0, bloque.caja.x1) == pytest.approx((72, fin))
