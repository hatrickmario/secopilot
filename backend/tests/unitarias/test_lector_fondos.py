"""`leer_pdf` con fondos, recuadros y texto superpuesto (change `fondos-y-texto-superpuesto`, FR-05 y FR-07)."""

from collections.abc import Callable
from io import BytesIO

import pytest
from pdfminer.pdftypes import PDFStream
from pdfminer.psparser import LIT
from reportlab.lib.colors import CMYKColorSep
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores.bordes import declara_tinta_unica
from secopilot.lectores.comun import BloqueLeido
from secopilot.lectores.pdf import leer_pdf, paginas_con_tabla_girada
from secopilot.lectores.trazos import separar_trazos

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


PARRAFO = [  # cruzan x = 306, donde se juntan los dos rellenos de cada renglon
    "SINT primer renglon del parrafo que ocupa todo el ancho de la pagina y sigue hasta el final",
    "SINT segundo renglon del parrafo que ocupa todo el ancho de la pagina y sigue hasta el fin",
    "SINT tercer renglon del parrafo que ocupa todo el ancho de la pagina y sigue hasta el fin",
]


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


def _partida_por(alto: float, gris: float) -> list[str]:
    """Las filas de una tabla dibujada con un relleno de ese alto entre los dos renglones de una celda."""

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
        _rect(lienzo, 72, 650, 300, alto, gris)

    return [texto for tipo, texto in _bloques(dibujar) if tipo == "fila_tabla"]


@pytest.mark.parametrize(("alto", "partida"), [(2.25, True), (4.9, True), (5.1, False)])
def test_un_relleno_de_color_es_un_borde_por_debajo_de_5_puntos(alto: float, partida: bool) -> None:
    """Los bordes de 2,25 pt de Word son rellenos."""
    assert (" | SINT segundo" in _partida_por(alto, 0)) is partida


@pytest.mark.parametrize("alto", [1.9, 2.1])
def test_un_relleno_blanco_dentro_de_una_tabla_dibujada_no_la_parte(alto: float) -> None:
    assert _partida_por(alto, 1) == ["SINT Item | SINT Detalle", "SINT uno | SINT primero SINT segundo"]


def test_un_color_claro_sigue_siendo_un_borde() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFillColorRGB(1, 1, 0.6)
        for y in (676, 652):
            for x in (72, 222):
                lienzo.rect(x, y, 150, 24, stroke=0, fill=1)
        lienzo.setFillGray(0)
        for y, fila in ((684, ("SINT uno", "SINT dos")), (660, ("SINT tres", "SINT cuatro"))):
            for x, texto in zip((78, 228), fila, strict=True):
                lienzo.drawString(x, y, texto)

    assert [texto for _, texto in _bloques(dibujar)] == ["SINT uno | SINT dos", "SINT tres | SINT cuatro"]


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


FILAS = [("SINT Cargo", "SINT Cantidad"), ("SINT director", "1"), ("SINT analista", "2"), ("SINT auxiliar", "3")]
FILAS_LEIDAS = [f"{a} | {b}" for a, b in FILAS]


def _textos_en_filas(lienzo: Canvas, filas: list[tuple[str, str]], x: float = 72) -> None:
    lienzo.setFillGray(0)
    for i, fila in enumerate(filas):
        for j, texto in enumerate(fila):
            lienzo.drawString(x + 6 + 150 * j, 700 - 24 * i - 16, texto)


def _filas(dibujar: Dibujo) -> list[str]:
    return [texto for tipo, texto in _bloques(dibujar) if tipo in ("encabezado", "fila_tabla")]


def _lineas_blancas(lienzo: Canvas, x: float) -> None:
    for i in range(5):
        _rect(lienzo, x, 700 - 24 * i - 0.25, 300, 0.5, 1)
    for j in range(3):
        _rect(lienzo, x + 150 * j - 0.25, 604, 0.5, 96, 1)


def test_una_tabla_de_fondo_solido_con_lineas_blancas_es_tabla() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 604, 300, 96, 0.8)
        _lineas_blancas(lienzo, 72)
        _textos_en_filas(lienzo, FILAS)

    assert _filas(dibujar) == FILAS_LEIDAS


def test_unas_lineas_blancas_lejos_del_color_no_son_bordes() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 300, 300, 96, 0.8)
        _lineas_blancas(lienzo, 72)
        _textos_en_filas(lienzo, FILAS)

    assert _filas(dibujar) == []


@pytest.mark.parametrize(("desfase", "cuenta"), [(0.8, True), (2.0, False)])
def test_la_holgura_entre_los_lados_de_un_blanco_y_un_color_es_de_1_punto(desfase: float, cuenta: bool) -> None:
    def dibujar(lienzo: Canvas) -> None:
        for i in range(4):
            for j in range(2):
                corrido = desfase if i % 2 else 0
                _rect(lienzo, 72 + 150 * j + corrido, 700 - 24 * (i + 1), 150, 24, 1 if i % 2 else 0.8)
        _textos_en_filas(lienzo, FILAS)

    assert (_filas(dibujar) == FILAS_LEIDAS) is cuenta


def test_un_blanco_que_comparte_un_solo_lado_con_un_color_no_es_un_borde() -> None:
    def dibujar(lienzo: Canvas) -> None:
        for x in (72, 222):
            _rect(lienzo, x, 676, 150, 24, 0.8)
        _rect(lienzo, 72, 628, 260, 24, 1)
        lienzo.setFillGray(0)
        lienzo.drawString(78, 636, "SINT nota que no es de la tabla de arriba y sigue")
        _textos_en_filas(lienzo, FILAS[:1])

    assert ("texto", "SINT nota que no es de la tabla de arriba y sigue") in _bloques(dibujar)


def test_unas_celdas_blancas_sobre_un_fondo_de_color_se_ven_y_forman_tabla() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 70, 602, 304, 100, 0)
        for i in range(4):
            for j in range(2):
                _rect(lienzo, 72 + 150 * j, 700 - 24 * (i + 1) + 0.5, 149, 23, 1)
        _textos_en_filas(lienzo, FILAS)

    assert _filas(dibujar) == FILAS_LEIDAS


@pytest.mark.parametrize(
    ("x", "arriba"), [(300, 600), (300, 760), (60, 700), (60, 600)], ids=["debajo", "encima", "izquierda", "diagonal"]
)
def test_una_tabla_de_lineas_y_otra_de_celdas_de_color(x: float, arriba: float) -> None:
    def color(lienzo: Canvas, x: float, arriba: float) -> None:
        for i in range(2):
            for j in range(2):
                _rect(lienzo, x + 100 * j, arriba - 24 * (i + 1), 100, 24, 0.8)
        lienzo.setFillGray(0)
        for i in range(2):
            for j in range(2):
                lienzo.drawString(x + 6 + 100 * j, arriba - 24 * i - 16, f"SINT c{i}{j}")

    def dibujar(lienzo: Canvas) -> None:
        color(lienzo, x, arriba)
        lienzo.translate(228, 0)  # la de líneas, de x = 300 a 500
        _rejilla(lienzo, 700, [["SINT a", "SINT b"], ["SINT d", "SINT e"]], ancho=100)

    assert sorted(_filas(dibujar)) == sorted(
        ["SINT a | SINT b", "SINT d | SINT e", "SINT c00 | SINT c01", "SINT c10 | SINT c11"]
    )


def _marco_con_verticales(lienzo: Canvas, fondo: Callable[[int], None]) -> None:
    """Marco y vertical central, sin horizontales entre filas."""
    for i in (1, 3):
        fondo(700 - 24 * (i + 1))
    lienzo.setFillGray(0)
    lienzo.rect(72, 604, 300, 96)
    lienzo.line(222, 604, 222, 700)
    lienzo.line(72, 676, 372, 676)
    _textos_en_filas(lienzo, FILAS)


def test_una_tabla_cebreada_con_marco_y_sin_horizontales_conserva_sus_filas() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _marco_con_verticales(lienzo, lambda y: _rect(lienzo, 72, y, 300, 24, 0.85))

    assert _filas(dibujar) == FILAS_LEIDAS


def test_un_fondo_a_todo_el_ancho_con_texto_en_una_sola_columna_no_parte_la_fila() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 648, 300, 14, 0.85)
        lienzo.setFillGray(0)
        lienzo.rect(72, 620, 300, 80)
        lienzo.line(222, 620, 222, 700)
        lienzo.line(72, 676, 372, 676)
        _textos_en_filas(lienzo, FILAS[:1])
        for y, texto in ((664, "SINT uno"), (650, "SINT dos"), (636, "SINT tres")):
            lienzo.drawString(228, y, texto)

    assert _filas(dibujar) == ["SINT Cargo | SINT Cantidad", " | SINT uno SINT dos SINT tres"]


def test_un_marco_de_pagina_no_anula_los_fondos_de_color_de_dentro() -> None:
    def marco(lienzo: Canvas) -> None:
        lienzo.rect(40, 40, 520, 740)
        lienzo.line(40, 740, 560, 740)
        lienzo.drawString(60, 755, "SINT entidad")

    def celdas(lienzo: Canvas, filas: list[tuple[str, str]]) -> None:
        for i in range(len(filas)):
            for j in range(2):
                _rect(lienzo, 72 + 150 * j, 700 - 24 * (i + 1), 150, 24, 0.75 if i == 0 else 0.85)
        _textos_en_filas(lienzo, filas)

    def primera(lienzo: Canvas) -> None:
        marco(lienzo)
        celdas(lienzo, FILAS[:2])

    assert _bloques(primera)[0] == ("texto", "SINT entidad")
    assert _filas(primera) == FILAS_LEIDAS[:2]
    # Un marco que encierra la tabla no la separa de la de la página anterior.

    def segunda_pagina(lienzo: Canvas) -> None:
        marco(lienzo)
        _rejilla(lienzo, 700, [["SINT capital", "3,00"]])

    _, segunda = _paginas(lambda lienzo: _rejilla(lienzo, 700, PRIMERA), segunda_pagina)
    assert _pares(segunda) == ["SINT Indicador: SINT capital | SINT Minimo: 3,00"]


def test_un_recuadro_con_una_celda_combinada_es_texto() -> None:
    def dibujar(lienzo: Canvas) -> None:
        for y in (700, 676, 652):
            lienzo.line(72, y, 472, y)
        for x in (72, 472):
            lienzo.line(x, 652, x, 700)
        lienzo.line(272, 652, 272, 676)  # solo la segunda fila tiene dos celdas
        lienzo.drawString(78, 684, "SINT titulo combinado que ocupa las dos columnas del recuadro")
        lienzo.drawString(78, 660, "SINT unico dato")

    assert [tipo for tipo, _ in _bloques(dibujar)] == ["texto", "texto"]


def test_una_pagina_de_texto_girado_con_fondos_no_tiene_tabla_girada() -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.translate(LETTER[0], 0)
    lienzo.rotate(90)
    _parrafo(lienzo, lambda c: c.setFillGray(1))
    lienzo.showPage()
    lienzo.save()

    assert paginas_con_tabla_girada(salida.getvalue()) == []


def _grises_por_renglon(lienzo: Canvas, columnas: tuple[int, ...]) -> None:
    """Tres columnas de 100; la fila de datos tiene dos renglones en las dos primeras y fondos en cada renglon."""
    for y in (662, 648):
        _rect(lienzo, 72, y, 300, 14, 1)
        for j in columnas:
            _rect(lienzo, 72.5 + 100 * j, y, 99, 14, 0.85)
    lienzo.setFillGray(0)
    for y in (700, 676, 640):
        lienzo.line(72, y, 372, y)
    for x in (72, 172, 272, 372):
        lienzo.line(x, 640, x, 700)
    for j, texto in enumerate(("SINT a", "SINT b", "SINT c")):
        lienzo.drawString(78 + 100 * j, 684, texto)
    for y, n in ((666, 1), (652, 2)):
        for j, texto in enumerate(("SINT izq", "SINT med", "SINT der")):
            if j < 2 or n == 1:
                lienzo.drawString(78 + 100 * j, y, f"{texto} {n}")


@pytest.mark.parametrize("columnas", [(0, 2), (0, 1)], ids=["izquierda_y_derecha", "dos_seguidas"])
def test_un_fondo_de_renglon_que_no_va_de_lado_a_lado_no_parte_la_fila(columnas: tuple[int, ...]) -> None:
    filas = _filas(lambda lienzo: _grises_por_renglon(lienzo, columnas))

    assert filas == ["SINT a | SINT b | SINT c", "SINT izq 1 SINT izq 2 | SINT med 1 SINT med 2 | SINT der 1"]


@pytest.mark.parametrize("por_celda", [False, True], ids=["de_lado_a_lado", "celda_a_celda"])
def test_unos_fondos_de_renglon_apilados_no_parten_la_fila(por_celda: bool) -> None:
    def dibujar(lienzo: Canvas) -> None:
        for y in (662, 648, 634):
            for x, ancho in ((72, 150), (222, 150)) if por_celda else ((72, 300),):
                _rect(lienzo, x, y, ancho, 14, 0.85)
        lienzo.setFillGray(0)
        for y in (700, 676, 626):
            lienzo.line(72, y, 372, y)
        for x in (72, 222, 372):
            lienzo.line(x, 626, x, 700)
        _textos_en_filas(lienzo, FILAS[:1])
        for n, y in enumerate((666, 652, 638)):
            lienzo.drawString(78, y, f"SINT izq {n}")
            lienzo.drawString(228, y, f"SINT der {n}")

    assert _filas(dibujar) == [
        "SINT Cargo | SINT Cantidad",
        "SINT izq 0 SINT izq 1 SINT izq 2 | SINT der 0 SINT der 1 SINT der 2",
    ]


@pytest.mark.parametrize("separacion", [0.0, 1.0])
def test_una_cebra_pintada_celda_a_celda_con_marco_conserva_sus_filas(separacion: float) -> None:
    """Asi sombrea Word: un relleno por celda."""

    def dibujar(lienzo: Canvas) -> None:
        def fondo(y: float) -> None:
            _rect(lienzo, 72, y, 150 - separacion / 2, 24, 0.85)
            _rect(lienzo, 222 + separacion / 2, y, 150 - separacion / 2, 24, 0.85)

        _marco_con_verticales(lienzo, fondo)

    assert _filas(dibujar) == FILAS_LEIDAS


def test_una_cebra_de_dos_tonos_contiguos_conserva_sus_filas() -> None:
    """Filas vecinas de distinto color no son fondos de renglón apilados."""

    def dibujar(lienzo: Canvas) -> None:
        for i in range(4):
            _rect(lienzo, 72, 700 - 24 * (i + 1), 300, 24, 0.95 if i % 2 else 0.85)
        lienzo.setFillGray(0)
        lienzo.rect(72, 604, 300, 96)
        lienzo.line(222, 604, 222, 700)
        _textos_en_filas(lienzo, FILAS)

    assert _filas(dibujar) == FILAS_LEIDAS


@pytest.mark.parametrize("columnas", [(0, 1), (0, 2)], ids=["no_va_de_lado_a_lado", "no_son_contiguos"])
def test_un_renglon_gris_en_dos_de_tres_columnas_no_parte_la_fila(columnas: tuple[int, int]) -> None:
    def dibujar(lienzo: Canvas) -> None:
        for j in columnas:
            _rect(lienzo, 72 + 100 * j, 658, 100, 14, 0.85)
        lienzo.setFillGray(0)
        for y in (700, 676, 640):
            lienzo.line(72, y, 372, y)
        for x in (72, 172, 272, 372):
            lienzo.line(x, 640, x, 700)
        for j, letra in enumerate("abc"):
            lienzo.drawString(78 + 100 * j, 684, f"SINT {letra}")
        for j, letra in enumerate("def"):
            lienzo.drawString(78 + 100 * j, 662, f"SINT {letra}1")
            lienzo.drawString(78 + 100 * j, 646, f"SINT {letra}2")

    assert _filas(dibujar) == ["SINT a | SINT b | SINT c", "SINT d1 SINT d2 | SINT e1 SINT e2 | SINT f1 SINT f2"]


def test_un_fondo_en_una_celda_combinada_no_la_parte() -> None:
    """El texto largo cruza las dos columnas de la tabla, pero en su fila solo hay una celda."""

    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 650, 300, 14, 0.85)
        lienzo.setFillGray(0)
        for y in (700, 676, 624):
            lienzo.line(72, y, 372, y)
        for x in (72, 372):
            lienzo.line(x, 624, x, 700)
        lienzo.line(222, 676, 222, 700)
        _textos_en_filas(lienzo, FILAS[:1])
        for n, y in enumerate((666, 654, 640)):
            lienzo.drawString(78, y, f"SINT renglon {n} de una celda combinada muy larga")

    filas = _filas(dibujar)

    assert len(filas) == 2
    assert all(f"renglon {n}" in filas[1] for n in range(3))


@pytest.mark.parametrize(("sobra", "partida"), [(0.8, False), (2.0, True)])
def test_un_fondo_esta_dentro_de_la_tabla_hasta_1_punto(sobra: float, partida: bool) -> None:
    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 640 - sobra, 150, 20 + sobra, 0.85)
        lienzo.setFillGray(0)
        for y in (700, 676, 640):
            lienzo.line(72, y, 372, y)
        for x in (72, 222, 372):
            lienzo.line(x, 640, x, 700)
        _textos_en_filas(lienzo, FILAS[:1])
        lienzo.drawString(78, 664, "SINT uno")
        lienzo.drawString(78, 648, "SINT dos")
        lienzo.drawString(228, 664, "SINT tres")

    entera = ["SINT Cargo | SINT Cantidad", "SINT uno SINT dos | SINT tres"]

    assert (_filas(dibujar) != entera) is partida


@pytest.mark.parametrize(("grosor", "tabla"), [(1.9, True), (2.1, False)])
def test_un_blanco_es_fino_por_debajo_de_2_puntos(grosor: float, tabla: bool) -> None:
    """Un fino blanco cuenta si toca un color; uno ancho, solo si comparte sus lados o cae dentro."""

    def dibujar(lienzo: Canvas) -> None:
        _rect(lienzo, 72, 604, 300, 96, 0.8)
        for i in range(5):
            _rect(lienzo, 70, 700 - 24 * i - grosor / 2, 304, grosor, 1)
        for j in range(3):
            _rect(lienzo, 72 + 150 * j - grosor / 2, 602, grosor, 100, 1)
        _textos_en_filas(lienzo, FILAS)

    assert (_filas(dibujar) == FILAS_LEIDAS) is tabla


def test_unas_celdas_blancas_con_un_solo_lado_en_comun_con_las_de_color_no_son_de_la_tabla() -> None:
    def dibujar(lienzo: Canvas) -> None:
        for x in (72, 222):
            _rect(lienzo, x, 676, 150, 24, 0.8)
            for y in (652, 628):
                _rect(lienzo, x, y, 120, 24, 1)  # mismo lado izquierdo que su columna, otro derecho
        _textos_en_filas(lienzo, FILAS[:3])

    bloques = _bloques(dibujar)

    assert ("texto", "SINT director 1") in bloques
    assert ("texto", "SINT analista 2") in bloques


def test_un_marco_con_las_columnas_de_la_tabla_anterior_no_hereda() -> None:
    def segunda_pagina(lienzo: Canvas) -> None:
        for y in (780, 740, 500):
            lienzo.line(40, y, 440, y)
        for x in (40, 240, 440):
            lienzo.line(x, 740, x, 780)
        for x in (40, 440):
            lienzo.line(x, 500, x, 740)
        lienzo.drawString(50, 755, "SINT entidad")
        _rejilla(lienzo, 700, [["SINT capital", "3,00"]])

    _, segunda = _paginas(lambda lienzo: _rejilla(lienzo, 700, PRIMERA), segunda_pagina)

    assert segunda[0].tipo == "texto"
    assert segunda[0].texto == "SINT entidad"
    assert _pares(segunda) == ["SINT Indicador: SINT capital | SINT Minimo: 3,00"]


def test_una_tinta_plana_no_cambia_un_fondo_blanco_en_rgb() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFillColor(CMYKColorSep(0, 0.5, 0, 0, spotName="PANTONE"))
        lienzo.rect(72, 100, 100, 20, stroke=0, fill=1)
        _parrafo(lienzo, lambda c: c.setFillColorRGB(1, 1, 1))

    assert _bloques(dibujar) == [("texto", linea) for linea in PARRAFO]


@pytest.mark.parametrize(
    "recursos",
    [
        None,
        [],
        {"ColorSpace": LIT("DeviceRGB")},
        {"ColorSpace": [None]},
        {"ColorSpace": {"A": None}},
        {"ColorSpace": {"A": [None, None]}},
        {"ColorSpace": {"A": [LIT("DeviceN"), None]}},
        {"ColorSpace": {"A": [LIT("Separation")]}},
        {"XObject": LIT("Nada")},
        {"XObject": {"A": None}},
        {"XObject": {"A": PDFStream({"Resources": LIT("Nada")}, b"")}},
    ],
)
def test_unos_recursos_mal_formados_no_declaran_tintas(recursos: object) -> None:
    assert declara_tinta_unica(recursos) is False


# --- Tintas planas -------------------------------------------------------------------------------------------------


def _bordes_en_tinta_plana(lienzo: Canvas) -> None:
    lienzo.setFillColor(CMYKColorSep(0, 0, 0, 1, spotName="Black"))
    for y in (700, 676, 652):
        lienzo.rect(72, y - 0.25, 300, 0.5, stroke=0, fill=1)
    for x in (72, 222, 372):
        lienzo.rect(x - 0.25, 652, 0.5, 48, stroke=0, fill=1)
    _textos_en_filas(lienzo, FILAS[:2])


def test_una_tinta_plana_al_100_no_es_blanco() -> None:
    assert _filas(_bordes_en_tinta_plana) == FILAS_LEIDAS[:2]


def test_tambien_cuenta_la_tinta_plana_declarada_en_un_formulario() -> None:
    plana = [LIT("Separation"), LIT("Black"), LIT("DeviceCMYK"), None]
    formulario = PDFStream({"Subtype": LIT("Form"), "Resources": {"ColorSpace": {"CS0": plana}}}, b"")

    assert declara_tinta_unica({"XObject": {"Fm0": formulario}})


@pytest.mark.parametrize(
    ("espacio", "plana"),
    [
        ([LIT("Separation"), LIT("Black"), LIT("DeviceCMYK"), None], True),
        ([LIT("DeviceN"), [LIT("Black")], LIT("DeviceCMYK"), None], True),
        ([LIT("DeviceN"), [LIT("Cyan"), LIT("Black")], LIT("DeviceCMYK"), None], False),
        ([LIT("ICCBased"), None], False),
        (LIT("DeviceGray"), False),
    ],
)
def test_reconoce_los_espacios_de_una_sola_tinta(espacio: object, plana: bool) -> None:
    assert declara_tinta_unica({"ColorSpace": {"CS0": espacio}}) is plana
    assert declara_tinta_unica({"XObject": {}, "Font": {}}) is False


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


@pytest.mark.parametrize(("solape", "texto"), [(1.0, "SINT AV"), (5.0, "SINT AV")])
def test_el_final_de_un_trazo_y_el_principio_del_siguiente_no_se_separan(solape: float, texto: str) -> None:
    """Texto contiguo apretado (cursiva, `kerning`): aunque se rocen mucho, no está uno encima del otro."""

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT A")
        lienzo.setFont("Helvetica-Oblique", 10)
        lienzo.drawString(72 + stringWidth("SINT A", "Helvetica", 10) - solape, 700, "V")

    assert _bloques(dibujar) == [("texto", texto)]


@pytest.mark.parametrize(("fraccion", "separado"), [(0.25, False), (0.4, True)])
def test_un_caracter_encima_de_otro_cuenta_desde_un_tercio(fraccion: float, separado: bool) -> None:
    ancho = stringWidth("1", "Helvetica", 10)

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT a    fin")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + stringWidth("SINT a", "Helvetica", 10) - fraccion * ancho, 700, "1")

    ((_, texto),) = _bloques(dibujar)

    assert texto.endswith("fin 1") is separado


@pytest.mark.parametrize("espaciado", [-0.5, -0.8, -1.0])
def test_un_texto_condensado_con_cambios_de_fuente_se_lee_en_orden(espaciado: float) -> None:
    trozos = [("SINT la ", ""), ("Ley 80", "-Bold"), (", el ", ""), ("articulo 5", "-Bold"), (", la ", "")]
    trozos += [("oferta", "-Bold"), (".", "")]

    def dibujar(lienzo: Canvas) -> None:
        x = 72.0
        for trozo, estilo in trozos:
            lienzo.setFont(f"Helvetica{estilo}", 10)
            lienzo.drawString(x, 700, trozo, charSpace=espaciado)
            x += stringWidth(trozo, f"Helvetica{estilo}", 10) + espaciado * len(trozo)

    assert _bloques(dibujar) == [("texto", "SINT la Ley 80, el articulo 5, la oferta.")]


TILDE = "\u00b4"


def test_una_tilde_dibujada_aparte_no_cuenta_como_texto_pisado() -> None:
    """Como en LaTeX con fuentes OT1: la tilde primero y la letra debajo, retrocediendo."""

    def ancho(texto: str) -> float:
        return float(stringWidth(texto, "Helvetica", 10))

    def dibujar(lienzo: Canvas) -> None:
        x = 72.0
        for letra in "SINT el diseno segun":
            if letra in "nu" and x > 100:
                lienzo.drawString(x + (ancho(letra) - ancho(TILDE)) / 2, 700, TILDE)
            lienzo.drawString(x, 700, letra)
            x += ancho(letra)

    ((_, texto),) = _bloques(dibujar)

    assert texto.replace(TILDE, "") == "SINT el diseno segun"


def test_tres_trazos_en_cadena_se_leen_por_su_posicion() -> None:
    """El segundo pisa al primero y el tercero solo al segundo: el orden es el de su `x0`."""

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT uno dos")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(110, 700, "AAAAAAAA")
        lienzo.setFont("Helvetica-Oblique", 10)
        lienzo.drawString(150, 700, "BBBB")

    assert _bloques(dibujar) == [("texto", "SINT uno dos AAAAAAAA BBBB")]


def test_un_numero_dibujado_antes_que_el_texto_va_detras() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700, "14")
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72, 700, "SINT debe firmar")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14")]


@pytest.mark.parametrize(
    ("cuerpo", "subida", "esperado"),
    [(7.5, 0.0, ["SINT debe firmar 14"]), (10.0, 4.0, ["14", "SINT debe firmar"])],
)
def test_solo_se_separan_los_textos_de_una_misma_linea(cuerpo: float, subida: float, esperado: list[str]) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT debe firmar")
        lienzo.setFont("Helvetica-Bold", cuerpo)
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700 + subida, "14")

    assert [texto for _, texto in _bloques(dibujar)] == esperado


def test_un_numero_sobre_un_hueco_de_espacios_no_pisa_nada() -> None:
    """Los espacios no cuentan como pisados (respuesta 2): no se mueve nada."""

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT a          b")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + stringWidth("SINT a   ", "Helvetica", 10), 700, "7")

    assert _bloques(dibujar) == [("texto", "SINT a 7 b")]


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


def test_un_numero_encima_del_final_de_un_texto_que_cubre_el_ultimo_caracter_se_separa() -> None:
    x = 72 + stringWidth("SINT debe firma", "Helvetica", 10) - 1  # 1 pt antes de la «r» final

    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT debe firmar")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(x, 700, "14")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14")]


@pytest.mark.parametrize("espaciado", [0.0, -0.3, -0.5, -1.0])
def test_un_texto_dibujado_agrupado_por_fuente_se_lee_en_orden(espaciado: float) -> None:
    """Primero todo lo normal, con huecos, y luego todo lo que va en negrita."""
    trozos = [("SINT la ", ""), ("Ley 80", "-Bold"), (", el ", ""), ("articulo 5", "-Bold"), (", la ", "")]
    trozos += [("oferta", "-Bold"), (". Fin", "")]

    def dibujar(lienzo: Canvas) -> None:
        x = 72.0
        puestos = []
        for trozo, estilo in trozos:
            puestos.append((estilo, x, trozo))
            x += stringWidth(trozo, f"Helvetica{estilo}", 10) + espaciado * len(trozo)
        for estilo, x, trozo in sorted(puestos, key=lambda p: p[0]):
            lienzo.setFont(f"Helvetica{estilo}", 10)
            lienzo.drawString(x, 700, trozo, charSpace=espaciado)

    assert _bloques(dibujar) == [("texto", "SINT la Ley 80, el articulo 5, la oferta. Fin")]


def test_lo_que_sigue_a_10_puntos_va_detras_del_numero() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT debe firmar")
        lienzo.drawString(82 + stringWidth("SINT debe firmar", "Helvetica", 10), 700, "hoy")
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 700, "14")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14 hoy")]


@pytest.mark.parametrize("sitio", [16.1, 18.4, 20.7])  # sobre el hueco entre «SINT» y «garantia»
def test_un_numero_sobre_el_hueco_de_un_texto_justificado_sale_entero(sitio: float) -> None:
    """Con 3,5 pt añadidos a cada espacio, el renglón sigue siendo un solo trazo."""
    renglones = ["SINT garantia de seriedad de la oferta por el diez", "SINT por ciento del presupuesto oficial"]

    def dibujar(lienzo: Canvas) -> None:
        for n, renglon in enumerate(renglones):
            lienzo.drawString(72, 700 - 14 * n, renglon, wordSpace=3.5)
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.drawString(72 + sitio, 700, "14")

    assert [texto for _, texto in _bloques(dibujar)] == [f"{renglones[0]} 14", renglones[1]]


def test_un_numero_subido_2_puntos_y_medio_es_de_la_misma_linea() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _encima(lienzo, "SINT debe firmar", "", "")
        lienzo.drawString(72 + stringWidth("SINT debe f", "Helvetica", 10), 702.5, "14")

    assert _bloques(dibujar) == [("texto", "SINT debe firmar 14")]


@pytest.mark.parametrize("tilde", ["\u02dc", "\u00a8", "\u0060"], ids=["virgulilla", "dieresis", "grave"])
def test_ninguna_tilde_suelta_cuenta_como_pisada(tilde: str) -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.drawString(72, 700, "SINT senal")
        lienzo.drawString(72 + stringWidth("SINT se", "Helvetica", 10) + 1, 700, tilde)

    ((_, texto),) = _bloques(dibujar)

    assert texto.replace(tilde, "") == "SINT senal"


def test_un_signo_combinante_no_cuenta_como_pisado() -> None:
    def caracter(texto: str, x0: float) -> dict[str, object]:
        return {"text": texto, "x0": x0, "x1": x0 + 5, "top": 0, "bottom": 10, "doctop": 0, "fontname": "F", "size": 10}

    caracteres = [caracter("a", 0), caracter("b", 5), caracter("\u0301", 0)]

    assert separar_trazos(caracteres) is caracteres


def test_una_tilde_en_una_linea_con_un_numero_encima_se_queda_en_su_letra() -> None:
    def dibujar(lienzo: Canvas) -> None:
        _encima(lienzo, "SINT debe firmar la carta", "SINT debe f", "14")
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72 + stringWidth("SINT de", "Helvetica", 10) + 1, 700, TILDE)

    ((_, texto),) = _bloques(dibujar)

    assert texto.replace(TILDE, "") == "SINT debe firmar la carta 14"
