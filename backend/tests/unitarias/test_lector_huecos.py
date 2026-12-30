"""Ningún texto de la página se pierde al leer sus tablas (FR-05; evaluación local de EBI-159).

Una fila que viene de la página anterior puede tener línea superior en una sola columna: la celda de esa columna sube el
`bbox` de la tabla y el texto de las demás quedaba dentro de él, pero en ninguna celda.
"""

from collections import Counter
from collections.abc import Callable
from io import BytesIO
from itertools import pairwise
from random import Random
from typing import NamedTuple

import pdfplumber
import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores.comun import BloqueLeido, Caja
from secopilot.lectores.pdf import leer_pdf
from tests.fabricas.pdf import (
    VarianteEntrePaginas,
    VarianteFondo,
    VarianteTabla,
    pliego_sint,
    tabla_entre_paginas_sint,
    tabla_sint,
    texto_con_fondo_sint,
)

Dibujo = Callable[[Canvas], None]
ANCHO = LETTER[0]
EQUIS = (72, 172, 272, 372)


def _pdf(dibujar: Dibujo) -> bytes:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setFont("Helvetica", 10)
    dibujar(lienzo)
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _leer(dibujar: Dibujo) -> list[BloqueLeido]:
    return leer_pdf(_pdf(dibujar)).unidades[0].bloques


def _rejilla(lienzo: Canvas, yes: tuple[float, ...]) -> None:
    for y in yes:
        lienzo.line(EQUIS[0], y, EQUIS[-1], y)
    for x in EQUIS:
        lienzo.line(x, yes[0], x, yes[-1])


def _fila(lienzo: Canvas, y: float, textos: tuple[str, ...]) -> None:
    for x, texto in zip(EQUIS, textos, strict=False):
        lienzo.drawString(x + 6, y, texto)


def _franja_arriba(columna: int, con_texto: bool) -> Dibujo:
    """Solo `columna` tiene línea superior (y = 720); las demás vienen de la página anterior."""

    def dibujar(lienzo: Canvas) -> None:
        _rejilla(lienzo, (676, 652, 628))
        for x in EQUIS:
            lienzo.line(x, 676, x, 720)
        lienzo.line(EQUIS[columna], 720, EQUIS[columna + 1], 720)
        for n, y in enumerate((700, 686)):
            for j, x in enumerate(EQUIS[:-1]):
                if j != columna or con_texto:
                    lienzo.drawString(x + 6, y, f"SINT c{j} r{n}")
        _fila(lienzo, 660, ("SINT a", "SINT b", "SINT c"))
        _fila(lienzo, 636, ("SINT d", "SINT e", "SINT f"))

    return dibujar


def _franja_abajo(columna: int, con_texto: bool) -> Dibujo:
    """Solo `columna` tiene línea inferior (y = 600); las demás siguen en la página siguiente."""

    def dibujar(lienzo: Canvas) -> None:
        _rejilla(lienzo, (700, 676, 652))
        for x in EQUIS:
            lienzo.line(x, 652, x, 600)
        lienzo.line(EQUIS[columna], 600, EQUIS[columna + 1], 600)
        _fila(lienzo, 684, ("SINT a", "SINT b", "SINT c"))
        _fila(lienzo, 660, ("SINT d", "SINT e", "SINT f"))
        for n, y in enumerate((636, 622)):
            for j, x in enumerate(EQUIS[:-1]):
                if j != columna or con_texto:
                    lienzo.drawString(x + 6, y, f"SINT c{j} r{n}")

    return dibujar


def _esperada(columna: int, con_texto: bool) -> str:
    return " | ".join("" if j == columna and not con_texto else f"SINT c{j} r0 SINT c{j} r1" for j in range(3))


def _forma_de_l(lienzo: Canvas) -> None:
    """Dos filas de tres columnas y, debajo, solo la primera columna sigue; a su lado, un párrafo."""
    _rejilla(lienzo, (700, 676, 652))
    lienzo.line(72, 652, 72, 604)
    lienzo.line(172, 652, 172, 604)
    for y in (628, 604):
        lienzo.line(72, y, 172, y)
    _fila(lienzo, 684, ("SINT a", "SINT b", "SINT c"))
    _fila(lienzo, 660, ("SINT d", "SINT e", "SINT f"))
    _fila(lienzo, 636, ("SINT g",))
    _fila(lienzo, 612, ("SINT h",))
    lienzo.drawString(178, 636, "SINT nota que cruza dos columnas")
    lienzo.drawString(178, 612, "SINT otra nota")


def _girada(dibujar: Dibujo) -> Dibujo:
    def girar(lienzo: Canvas) -> None:
        lienzo.translate(ANCHO, 0)
        lienzo.rotate(90)
        lienzo.setFont("Helvetica", 10)
        lienzo.drawString(72, 560, "SINT anexo girado")  # sin texto fuera de las tablas no hay giro
        dibujar(lienzo)

    return girar


def _filas(bloques: list[BloqueLeido]) -> list[str]:
    return [b.texto for b in bloques if b.tipo in ("encabezado", "fila_tabla")]


NUEVAS = {
    **{f"arriba_{c}_{int(t)}": _franja_arriba(c, t) for c in range(3) for t in (False, True)},
    **{f"abajo_{c}_{int(t)}": _franja_abajo(c, t) for c in range(3) for t in (False, True)},
    "forma_de_l": _forma_de_l,
    "girada": _girada(_franja_arriba(1, False)),
}


def _fabricadas() -> dict[str, bytes]:
    return {
        **{v.value: tabla_sint(v) for v in VarianteTabla},
        **{v.value: tabla_entre_paginas_sint(v) for v in VarianteEntrePaginas},
        **{v.value: texto_con_fondo_sint(v) for v in VarianteFondo if v is not VarianteFondo.numero_encima},
        "pliego_con_tabla": pliego_sint(1, tabla=[["SINT uno", "", "SINT tres"], ["SINT a", "SINT b", "SINT c"]]),
        **{nombre: _pdf(dibujar) for nombre, dibujar in NUEVAS.items()},
    }


@pytest.mark.parametrize("nombre", list(_fabricadas()))
def test_toda_palabra_de_la_pagina_acaba_en_algun_bloque(nombre: str) -> None:
    contenido = _fabricadas()[nombre]
    with pdfplumber.open(BytesIO(contenido)) as pdf:
        palabras = [[w["text"] for w in p.extract_words()] for p in pdf.pages]
    if nombre in ("girada", VarianteTabla.girada_sin_rotate, VarianteTabla.celdas_verticales):
        # pdfplumber lee el texto girado letra a letra: se comparan los caracteres.
        with pdfplumber.open(BytesIO(contenido)) as pdf:
            palabras = [[c["text"] for c in p.chars if c["text"].strip()] for p in pdf.pages]

    for unidad, de_la_pagina in zip(leer_pdf(contenido).unidades, palabras, strict=True):
        leido = " ".join(b.texto for b in unidad.bloques)
        assert [p for p in de_la_pagina if p not in leido] == []


def _rejilla_a_medias(semilla: int) -> bytes:
    """Una rejilla a la que le faltan líneas al azar, con texto en cualquier sitio: pdfplumber da celdas irregulares."""
    azar = Random(semilla)  # noqa: S311  # geometría de prueba, no criptografía
    equis = (60, 150, 250, 330, 460)
    alturas = [760 - 24 * i for i in range(8)]

    def dibujar(lienzo: Canvas) -> None:
        for y in alturas:
            for izquierda, derecha in pairwise(equis):
                if azar.random() < 0.7:
                    lienzo.line(izquierda, y, derecha, y)
        for x in equis:
            for arriba, abajo in pairwise(alturas):
                if azar.random() < 0.75:
                    lienzo.line(x, arriba, x, abajo)
        for k in range(azar.randint(10, 50)):
            texto = "".join(azar.choice("abcdefgh ") for _ in range(azar.randint(2, 30)))
            lienzo.drawString(azar.randrange(50, 450, 13), azar.randrange(560, 780, 12) + 0.5 * (k % 2), texto)

    return _pdf(dibujar)


@pytest.mark.parametrize("semilla", [*range(40), 43, 192, 218, 248, 377, 378, 526, 553, 581, 726])
def test_en_una_rejilla_a_medias_no_se_pierde_ningun_caracter(semilla: int) -> None:
    contenido = _rejilla_a_medias(semilla)
    with pdfplumber.open(BytesIO(contenido)) as pdf:
        esperados = Counter(c["text"] for c in pdf.pages[0].chars if c["text"].strip())

    leidos = Counter("".join(b.texto for b in leer_pdf(contenido).unidades[0].bloques))

    assert not esperados - leidos


class _Tabla(NamedTuple):
    cells: list[tuple[float, float, float, float]]
    bbox: tuple[float, float, float, float]


def test_una_celda_que_empieza_donde_otra_se_extiende_no_pierde_su_texto(monkeypatch: pytest.MonkeyPatch) -> None:
    """La primera fila tiene una celda de dos columnas y, encima de la segunda de ellas, otra que empieza ahí."""
    celdas = [(72.0, 80.0, 172.0, 104.0), (172.0, 80.0, 372.0, 104.0), (272.0, 80.0, 372.0, 128.0)]
    celdas += [(72.0, 104.0, 172.0, 128.0), (172.0, 104.0, 272.0, 128.0)]
    monkeypatch.setattr("secopilot.lectores.pdf.buscar_tablas", lambda *_: [_Tabla(celdas, (72, 80, 372, 128))])

    def dibujar(lienzo: Canvas) -> None:
        # La segunda cruza x = 272: la celda de dos columnas no se puede partir ahí.
        for x, texto in ((78, "SINT primera"), (178, "SINT segunda de dos columnas seguidas")):
            lienzo.drawString(x, 696, texto)
        _fila(lienzo, 672, ("SINT a", "SINT b", "SINT cuarta"))

    leido = " ".join(b.texto for b in _leer(dibujar))

    for palabra in ("primera", "segunda", "seguidas", "cuarta"):
        assert palabra in leido


@pytest.mark.parametrize("con_texto", [False, True], ids=["celda_vacia", "celda_con_texto"])
@pytest.mark.parametrize("columna", [0, 1, 2])
def test_la_franja_superior_sale_como_una_fila_con_sus_columnas(columna: int, con_texto: bool) -> None:
    bloques = _leer(_franja_arriba(columna, con_texto))

    assert _filas(bloques) == [_esperada(columna, con_texto), "SINT a | SINT b | SINT c", "SINT d | SINT e | SINT f"]
    assert bloques[0].localizador == "p. 1, tabla 1, fila 1"
    caja = bloques[0].caja
    assert caja is not None
    assert (caja.x0, caja.y0, caja.x1, caja.y1) == pytest.approx((72, 72, 372, 116))


@pytest.mark.parametrize("con_texto", [False, True], ids=["celda_vacia", "celda_con_texto"])
@pytest.mark.parametrize("columna", [0, 1, 2])
def test_la_franja_inferior_sale_como_una_fila_con_sus_columnas(columna: int, con_texto: bool) -> None:
    bloques = _leer(_franja_abajo(columna, con_texto))

    assert _filas(bloques) == ["SINT a | SINT b | SINT c", "SINT d | SINT e | SINT f", _esperada(columna, con_texto)]
    assert bloques[-1].localizador == "p. 1, tabla 1, fila 3"
    caja = bloques[-1].caja
    assert caja is not None
    assert (caja.x0, caja.y0, caja.x1, caja.y1) == pytest.approx((72, 140, 372, 192))


def test_en_una_tabla_en_l_el_texto_de_al_lado_no_se_parte_entre_columnas() -> None:
    filas = _filas(_leer(_forma_de_l))

    assert filas == [
        "SINT a | SINT b | SINT c",
        "SINT d | SINT e | SINT f",
        "SINT g | SINT nota que cruza dos columnas | ",
        "SINT h | SINT otra nota | ",
    ]


def test_una_tabla_girada_tambien_completa_sus_huecos() -> None:
    bloques = _leer(_girada(_franja_arriba(1, False)))

    assert bloques[-1].texto == "SINT anexo girado"

    assert _filas(bloques) == [_esperada(1, False), "SINT a | SINT b | SINT c", "SINT d | SINT e | SINT f"]


def _franja_con_una_columna(lienzo: Canvas) -> None:
    """La única fila con texto en dos columnas es la franja superior; la de abajo solo lo tiene en la primera."""
    _rejilla(lienzo, (676, 628))
    for x in EQUIS:
        lienzo.line(x, 676, x, 720)
    lienzo.line(72, 720, 172, 720)
    _fila(lienzo, 700, ("SINT uno", "SINT dos"))
    _fila(lienzo, 660, ("SINT tres",))
    _fila(lienzo, 640, ("SINT cuatro",))


def test_los_huecos_con_texto_cuentan_para_que_no_sea_un_recuadro() -> None:
    assert _filas(_leer(_franja_con_una_columna)) == ["SINT uno | SINT dos", "SINT tres SINT cuatro | "]


def test_los_huecos_con_texto_cuentan_para_que_sus_fondos_no_partan_filas() -> None:
    def dibujar(lienzo: Canvas) -> None:
        lienzo.setFillGray(0.85)
        for y in (656, 636):
            lienzo.rect(72, y, 100, 14, stroke=0, fill=1)
        lienzo.setFillGray(0)
        _franja_con_una_columna(lienzo)

    assert _filas(_leer(dibujar)) == ["SINT uno | SINT dos", "SINT tres SINT cuatro | "]


def test_un_caracter_que_no_cabe_en_ninguna_celda_sale_como_texto() -> None:
    """Una palabra con el centro dentro de la tabla y el final fuera de su borde derecho."""

    def dibujar(lienzo: Canvas) -> None:
        _rejilla(lienzo, (700, 676, 652))
        _fila(lienzo, 684, ("SINT a", "SINT b", "SINT c"))
        _fila(lienzo, 660, ("SINT d", "SINT e"))
        lienzo.drawString(340, 660, "SINTdesbordado")

    bloques = _leer(dibujar)
    leido = "".join(b.texto for b in bloques).replace(" ", "").replace("|", "")

    assert "desbor" in leido
    assert "dado" in leido


def test_la_caja_de_la_fila_completada_no_cambia_las_demas() -> None:
    bloques = _leer(_franja_arriba(0, True))

    assert [b.caja for b in bloques[1:]] == [Caja(72, 116, 372, 140), Caja(72, 140, 372, 164)]
