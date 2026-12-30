"""Encabezados de tabla entre páginas (FR-05, change `encabezados-entre-paginas`)."""

from collections.abc import Callable, Sequence
from io import BytesIO
from uuid import uuid4

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import trocear
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.lectores import tablas
from secopilot.lectores.comun import BloqueLeido, Caja, Geometria, Linea, Rotulo, TablaDePagina
from secopilot.lectores.continuacion import anterior_que_sigue, rotulo_de, rotulo_sobre
from secopilot.lectores.pdf import leer_pdf

Dibujo = Callable[[Canvas], None]
X3 = (72, 222, 372, 522)
ROTULOS = ["SINT Indicador", "SINT Formula", "SINT Minimo"]
DATOS = ["SINT liquidez", "SINT activo", "1,50"]
OTROS = ["SINT deuda", "SINT pasivo", "0,70"]
TEXTOS = ["SINT acta", "SINT gerente", "SINT original"]
TITULO = "SINT Capacidad financiera"


def _pdf(*paginas: Dibujo) -> bytes:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    for dibujar in paginas:
        dibujar(lienzo)
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _texto(lienzo: Canvas, x: float, y: float, texto: str, negrita: bool = False) -> None:
    lienzo.setFont("Helvetica-Bold" if negrita else "Helvetica", 10)
    lienzo.drawString(x, y, texto)


Fila = tuple[Sequence[str], Sequence[float], bool]


def _fila(*celdas: str, xs: Sequence[float] = X3, negrita: bool = False) -> Fila:
    return celdas, xs, negrita


def _tabla(lienzo: Canvas, arriba: float, *filas: Fila) -> None:
    y = arriba
    for celdas, xs, negrita in filas:
        lienzo.line(xs[0], y, xs[-1], y)
        for x in xs:
            lienzo.line(x, y, x, y - 24)
        for x, celda in zip(xs, celdas, strict=False):
            _texto(lienzo, x + 6, y - 16, celda, negrita)
        y -= 24
        lienzo.line(xs[0], y, xs[-1], y)


def _pagina(*filas: Fila, arriba: float = 700, textos: Sequence[tuple[float, str]] = ()) -> Dibujo:
    def dibujar(lienzo: Canvas) -> None:
        for y, texto in textos:
            _texto(lienzo, 72, y, texto)
        _tabla(lienzo, arriba, *filas)

    return dibujar


CABEZA = _fila(*ROTULOS, negrita=True)
PRIMERA = _pagina(CABEZA, _fila(*DATOS))
SIGUE = _pagina(_fila(*OTROS))


def _sigue(n: int) -> Dibujo:
    """Una continuación con textos propios: dos tablas iguales en la misma posición son una cabecera."""
    return _pagina(_fila(f"SINT indice {chr(97 + n)}", "SINT pasivo", "0,70"))


def _pares_de(n: int) -> list[str]:
    return [_con(ROTULOS, [f"SINT indice {chr(97 + n)}", "SINT pasivo", "0,70"])]


def _leer(*paginas: Dibujo) -> list[list[BloqueLeido]]:
    return [u.bloques for u in leer_pdf(_pdf(*paginas)).unidades]


def _pares(bloques: list[BloqueLeido]) -> list[str | None]:
    return [b.texto_extraccion for b in bloques if b.tipo is TipoBloque.fila_tabla]


def _con(rotulos: Sequence[str], fila: Sequence[str]) -> str:
    return " | ".join(f"{r}: {v}" for r, v in zip(rotulos, fila, strict=True) if v)


HEREDA = [_con(ROTULOS, OTROS)]


def _tipos(bloques: list[BloqueLeido]) -> list[tuple[str, str]]:
    return [(b.localizador.split(", ", 1)[-1], b.texto) for b in bloques if b.tipo is not TipoBloque.texto]


# --- Cuándo continúa ----------------------------------------------------------------------------------------------


def test_el_encabezado_sigue_tres_paginas_o_mas() -> None:
    paginas = _leer(PRIMERA, _sigue(0), _sigue(1), _sigue(2))

    assert [_pares(p) for p in paginas[1:]] == [_pares_de(0), _pares_de(1), _pares_de(2)]


def test_una_pagina_intermedia_sin_tabla_corta_la_continuacion() -> None:
    def sin_tabla(lienzo: Canvas) -> None:
        _texto(lienzo, 72, 400, "SINT pagina de texto")

    assert _pares(_leer(PRIMERA, sin_tabla, SIGUE)[2]) == [None]


def test_una_pagina_en_blanco_corta_la_continuacion() -> None:
    assert _pares(_leer(PRIMERA, lambda _: None, SIGUE)[2]) == [None]


@pytest.mark.parametrize(
    ("antes", "despues"), [([(400, "SINT nota")], []), ([], [(680, "SINT nota")])], ids=["debajo", "encima"]
)
def test_un_texto_en_medio_impide_heredar(antes: list[tuple[float, str]], despues: list[tuple[float, str]]) -> None:
    paginas = _leer(_pagina(CABEZA, _fila(*DATOS), textos=antes), _pagina(_fila(*OTROS), arriba=650, textos=despues))

    assert _pares(paginas[1]) == [None]


@pytest.mark.parametrize("y", [40, 760], ids=["abajo", "arriba"])
def test_un_texto_en_el_margen_no_cuenta_si_coinciden_todas_las_verticales(y: float) -> None:
    antes, despues = ([(y, "SINT nota al pie")], []) if y < 400 else ([], [(y, "SINT cabecera alterna")])

    paginas = _leer(_pagina(CABEZA, _fila(*DATOS), textos=antes), _pagina(_fila(*OTROS), textos=despues))

    assert _pares(paginas[1]) == HEREDA


@pytest.mark.parametrize(("nota", "pares"), [(None, "SINT A: SINT c | SINT B: SINT d"), (40, None)])
def test_un_texto_en_el_margen_cuenta_si_falta_alguna_vertical(nota: float | None, pares: str | None) -> None:
    """La primera tabla parte una columna vacía: las de las columnas con texto coinciden, pero no todas."""
    xs = (72, 222, 372, 450, 522)
    primera = _pagina(
        _fila("SINT A", "SINT B", "", "", xs=xs, negrita=True),
        _fila("SINT a", "SINT b", "", "", xs=xs),
        textos=[] if nota is None else [(nota, "SINT nota al pie")],
    )

    assert _pares(_leer(primera, _pagina(_fila("SINT c", "SINT d", "")))[1]) == [pares]


def _con_pie(pie: str, y: float = 300) -> list[tuple[float, str]]:
    return [(y, pie)]


def test_una_linea_repetida_no_cuenta_aunque_cambien_sus_cifras() -> None:
    paginas = _leer(
        _pagina(CABEZA, _fila(*DATOS), textos=_con_pie("SINT hoja 1 de 9")),
        _pagina(_fila(*OTROS), arriba=250, textos=_con_pie("SINT hoja 2 de 9")),
    )

    assert _pares(paginas[1]) == HEREDA


def test_la_misma_linea_en_otra_posicion_cuenta() -> None:
    paginas = _leer(
        _pagina(CABEZA, _fila(*DATOS), textos=_con_pie("SINT hoja", 300)),
        _pagina(_fila(*OTROS), arriba=250, textos=_con_pie("SINT hoja", 320)),
    )

    assert _pares(paginas[1]) == [None]


@pytest.mark.parametrize("xs", [(60, 222, 372, 522), (72, 222, 372, 540), (72, 230, 372, 522)])
def test_con_otros_bordes_o_columnas_no_continua(xs: tuple[float, ...]) -> None:
    assert _pares(_leer(PRIMERA, _pagina(_fila(*OTROS, xs=xs)))[1]) == [None]


@pytest.mark.parametrize("xs", [(74, 224, 374, 524), (70, 220, 370, 520)], ids=["a_la_derecha", "a_la_izquierda"])
def test_las_columnas_coinciden_a_3_puntos(xs: tuple[float, ...]) -> None:
    assert _pares(_leer(PRIMERA, _pagina(_fila(*OTROS, xs=xs)))[1]) == HEREDA


def test_una_cabecera_dibujada_como_tabla_no_cuenta_en_ninguna_pagina() -> None:
    def con_marco(filas: Sequence[Fila], numero: int) -> Dibujo:
        def dibujar(lienzo: Canvas) -> None:
            _tabla(lienzo, 760, _fila("SINT entidad", f"SINT hoja {numero}", xs=(100, 300, 500)))
            _tabla(lienzo, 700, *filas)
            _tabla(lienzo, 60, _fila("SINT version", "SINT codigo", xs=(100, 300, 500)))

        return dibujar

    paginas = _leer(con_marco([CABEZA, _fila(*DATOS)], 1), con_marco([_fila(*OTROS)], 2))

    assert _pares(paginas[1])[1] == HEREDA[0]


def test_una_marca_de_agua_no_cuenta() -> None:
    def con_marca(lienzo: Canvas) -> None:
        lienzo.saveState()
        lienzo.translate(200, 250)
        lienzo.rotate(45)
        _texto(lienzo, 0, 0, "SINT borrador")
        lienzo.restoreState()
        _tabla(lienzo, 700, _fila(*OTROS))

    assert _pares(_leer(PRIMERA, con_marca)[1]) == HEREDA


def test_una_pagina_girada_en_medio_corta_la_continuacion() -> None:
    def girada(lienzo: Canvas) -> None:
        lienzo.translate(LETTER[0], 0)
        lienzo.rotate(90)
        _texto(lienzo, 72, 560, "SINT anexo")
        _tabla(lienzo, 500, _fila(*TEXTOS))

    paginas = _leer(PRIMERA, girada, SIGUE)

    assert [_pares(p) for p in paginas[1:]] == [[None], [None]]


def test_una_franja_con_linea_superior_en_una_columna_hereda() -> None:
    """La fila que viene de la página anterior solo tiene línea superior en la primera columna."""

    def franja(lienzo: Canvas) -> None:
        for x in X3:
            lienzo.line(x, 676, x, 720)
        lienzo.line(72, 720, 222, 720)
        _texto(lienzo, 228, 700, "SINT resto")
        _tabla(lienzo, 676, _fila(*OTROS))

    bloques = _leer(PRIMERA, franja)[1]

    assert _pares(bloques) == ["SINT Formula: SINT resto", *HEREDA]


def test_una_fila_cortada_con_texto_en_una_sola_columna_hereda_y_la_siguiente_tambien() -> None:
    paginas = _leer(PRIMERA, _pagina(_fila("", "SINT resto", "")), SIGUE)

    assert _pares(paginas[1]) == ["SINT Formula: SINT resto"]
    assert _pares(paginas[2]) == HEREDA


def test_la_primera_fila_de_una_continuacion_no_es_encabezado_sin_marca() -> None:
    """La primera tabla no tiene encabezado; la primera fila de la segunda parecería serlo por los números."""
    primera = _pagina(_fila(*TEXTOS), _fila(*TEXTOS))

    paginas = _leer(primera, _pagina(_fila(*TEXTOS), _fila(*DATOS)))

    assert _pares(paginas[1]) == [None, None]


def test_una_continuacion_con_su_propio_encabezado_marcado_lo_usa() -> None:
    otros = ["SINT Uno", "SINT Dos", "SINT Tres"]

    paginas = _leer(PRIMERA, _pagina(_fila(*otros, negrita=True), _fila(*OTROS)))

    assert _pares(paginas[1]) == [_con(otros, OTROS)]


# --- Encabezado al final ------------------------------------------------------------------------------------------


def _al_final(*filas: Fila) -> Dibujo:
    return _pagina(*filas, arriba=130, textos=[(720, "SINT introduccion")])


@pytest.mark.parametrize("negrita", [False, True])
def test_una_fila_sola_al_final_pasa_a_la_tabla_que_sigue(negrita: bool) -> None:
    paginas = _leer(_al_final(_fila(*ROTULOS, negrita=negrita)), _sigue(0), _sigue(1))

    assert _tipos(paginas[0]) == [("tabla 1, encabezado", " | ".join(ROTULOS))]
    assert [b.orden for b in paginas[0]] == [0, 1]
    assert [_pares(p) for p in paginas[1:]] == [_pares_de(0), _pares_de(1)]


def test_la_tabla_que_sigue_puede_repetir_el_encabezado() -> None:
    paginas = _leer(_al_final(_fila(*ROTULOS)), _pagina(_fila(*ROTULOS), _fila(*OTROS)))

    assert _tipos(paginas[0]) == [("tabla 1, encabezado", " | ".join(ROTULOS))]
    assert _pares(paginas[1]) == HEREDA


@pytest.mark.parametrize(
    "fila",
    [
        _fila("SINT a", "SINT b", "3"),
        _fila("SINT a", "", "SINT c"),
        _fila("SINT a solo", xs=(72, 522)),
    ],
    ids=["numero", "celda_vacia", "una_celda"],
)
def test_una_fila_que_no_son_rotulos_no_pasa_como_encabezado(fila: Fila) -> None:
    paginas = _leer(_al_final(fila), SIGUE)

    assert [sitio for sitio, _ in _tipos(paginas[0])] in (["tabla 1, fila 1"], [])
    assert _pares(paginas[1]) == [None]


def test_una_fila_con_solo_parte_en_negrita_no_pasa_como_encabezado() -> None:
    def etiqueta_y_valor(lienzo: Canvas) -> None:
        _tabla(lienzo, 130, _fila("", "SINT servicio", "SINT plazo"))
        _texto(lienzo, 78, 114, "SINT objeto", True)

    assert _pares(_leer(etiqueta_y_valor, SIGUE)[1]) == [None]


def test_una_tabla_de_dos_filas_al_final_no_pasa_su_ultima_fila() -> None:
    paginas = _leer(_al_final(_fila(*TEXTOS), _fila(*TEXTOS)), SIGUE)

    assert _pares(paginas[1]) == [None]


def test_una_fila_sola_que_continua_a_otra_tabla_no_pasa_como_encabezado() -> None:
    sola = ["SINT anexo", "SINT carta", "SINT copia"]

    paginas = _leer(_pagina(_fila(*TEXTOS), _fila(*TEXTOS)), _pagina(_fila(*sola)), SIGUE)

    assert [_pares(p) for p in paginas[1:]] == [[None], [None]]
    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1"]


def test_una_fila_sola_no_es_encabezado_de_una_tabla_que_no_la_continua() -> None:
    paginas = _leer(_al_final(_fila(*ROTULOS)), _pagina(_fila(*OTROS), arriba=650, textos=[(680, "SINT aparte")]))

    assert [sitio for sitio, _ in _tipos(paginas[0])] == ["tabla 1, fila 1"]
    assert _pares(paginas[1]) == [None]


def test_una_fila_sola_no_es_encabezado_de_una_tabla_que_trae_el_suyo() -> None:
    otros = ["SINT Uno", "SINT Dos", "SINT Tres"]

    paginas = _leer(_al_final(_fila(*TEXTOS)), _pagina(_fila(*otros, negrita=True), _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[0])] == ["tabla 1, fila 1"]
    assert _pares(paginas[1]) == [_con(otros, OTROS)]


# --- Título -------------------------------------------------------------------------------------------------------


def _titulo(texto: str = TITULO) -> Fila:
    return _fila(texto, xs=(72, 522), negrita=True)


def test_el_titulo_y_los_rotulos_al_pie_de_la_pagina_pasan_a_la_siguiente() -> None:
    paginas = _leer(_al_final(_titulo(), _fila(*ROTULOS)), SIGUE)

    assert _tipos(paginas[0]) == [("tabla 1, título", TITULO), ("tabla 1, encabezado", " | ".join(ROTULOS))]
    assert _pares(paginas[1]) == HEREDA


def test_la_caja_del_titulo_es_su_fila() -> None:
    bloques = _leer(_pagina(_titulo(), CABEZA, _fila(*DATOS)))[0]

    assert bloques[0].caja is not None
    assert (bloques[0].caja.y0, bloques[0].caja.y1) == pytest.approx((92, 116))


def test_una_continuacion_que_repite_solo_los_rotulos_no_tiene_titulo() -> None:
    paginas = _leer(_pagina(_titulo(), CABEZA, _fila(*DATOS)), _pagina(CABEZA, _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, encabezado", "tabla 1, fila 1"]


def test_una_fila_combinada_en_una_continuacion_no_es_un_titulo() -> None:
    paginas = _leer(PRIMERA, _pagina(_fila("SINT requisitos tecnicos", xs=(72, 522)), _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1", "tabla 1, fila 2"]


def test_sin_rotulos_reconocibles_no_se_aparta_el_titulo() -> None:
    bloques = _leer(_pagina(_fila(TITULO, xs=(72, 522)), _fila(*TEXTOS), _fila(*TEXTOS)))[0]

    assert [sitio for sitio, _ in _tipos(bloques)] == ["tabla 1, fila 1", "tabla 1, fila 2", "tabla 1, fila 3"]


def _combinada(texto: str, columnas: int) -> list[tablas.Celda]:
    return [tablas.Celda(texto, es_th=True, abarca=columnas)] * columnas


@pytest.mark.parametrize(
    "primera",
    [[tablas.Celda("SI", es_th=True), tablas.Celda("SI", es_th=True)], [*_combinada("SINT a", 2)]],
    ids=["dos_iguales", "combinada"],
)
def test_solo_una_celda_combinada_es_un_titulo(primera: list[tablas.Celda]) -> None:
    rotulos = [tablas.Celda("SINT x", es_th=True), tablas.Celda("SINT y", es_th=True)]

    normalizada = tablas.normalizar_tabla([primera, rotulos, [tablas.Celda("1"), tablas.Celda("2")]])

    assert normalizada is not None
    assert normalizada.titulo == ("SINT a" if primera[0] is primera[1] else "")


def test_una_celda_que_abarca_parte_de_las_columnas_sigue_siendo_un_encabezado_partido() -> None:
    celdas = tablas.tabla_desde_html(
        "<table><tr><th colspan='2'>Rango</th><th>Unidad</th></tr>"
        "<tr><th>Min</th><th>Max</th><th>U</th></tr><tr><td>1</td><td>2</td><td>veces</td></tr></table>"
    )
    assert celdas is not None

    normalizada = tablas.normalizar_tabla(celdas)

    assert normalizada is not None
    assert (normalizada.titulo, normalizada.encabezados) == ("", ["Rango Min", "Rango Max", "Unidad U"])


def test_un_titulo_con_colspan_en_el_ocr_queda_aparte() -> None:
    celdas = tablas.tabla_desde_html(
        "<table><tr><th colspan='2'>Titulo</th></tr><tr><th>Item</th><th>Valor</th></tr>"
        "<tr><td>a</td><td>1</td></tr></table>"
    )
    assert celdas is not None

    normalizada = tablas.normalizar_tabla(celdas)

    assert normalizada is not None
    bloques = tablas.bloques_de_tabla(normalizada, 1)
    assert [(b.sitio, b.texto) for b in bloques] == [
        ("tabla 1, título", "Titulo"),
        ("tabla 1, encabezado", "Item | Valor"),
        ("tabla 1, fila 1", "a | 1"),
    ]


def test_el_titulo_es_un_hijo_suelto_del_indice() -> None:
    documento = uuid4()
    titulo = Bloque(uuid4(), documento, 1, 0, TipoBloque.encabezado, "SINT titulo", None, "p. 1, tabla 1, título")
    linea = Bloque(uuid4(), documento, 1, 1, TipoBloque.texto, "SINT nota", None, "p. 1")

    hijos = trocear([titulo, linea], tipo_propietario=TipoPropietario.empresa, owner_id=OwnerId(uuid4()))

    assert [h.texto for h in hijos] == ["SINT titulo", "SINT nota"]


# --- Columnas -----------------------------------------------------------------------------------------------------


def _desplazada(xs: tuple[float, ...], datos: Sequence[str] = DATOS) -> list[BloqueLeido]:
    return _leer(_pagina(CABEZA, _fila(*datos, xs=xs), _fila(*OTROS, xs=xs)))[0]


@pytest.mark.parametrize("desfase", [-6, -4, 4, 6])
def test_un_desfase_de_6_puntos_o_menos_no_deja_celdas_vacias(desfase: float) -> None:
    bloques = _desplazada((72, 222 + desfase, 372 - desfase, 522))

    assert [b.texto for b in bloques[1:]] == [" | ".join(DATOS), " | ".join(OTROS)]
    assert _pares(bloques) == [_con(ROTULOS, DATOS), _con(ROTULOS, OTROS)]


@pytest.mark.parametrize("desfase", [-20, -7, 7, 20])
def test_con_mas_desfase_cada_valor_lleva_el_rotulo_que_tiene_encima(desfase: float) -> None:
    bloques = _desplazada((72, 222 + desfase, 372 + desfase, 522))

    assert _pares(bloques) == [_con(ROTULOS, DATOS), _con(ROTULOS, OTROS)]


def test_una_columna_estrecha_con_texto_no_se_une() -> None:
    xs = (72, 300, 306, 522)

    bloques = _leer(_pagina(_fila("SINT a", "", "SINT c", xs=xs, negrita=True), _fila("SINT d", "", "5", xs=xs)))[0]
    assert _pares(bloques) == ["SINT a: SINT d | SINT c: 5"]

    def con_texto(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila("SINT a", "", "SINT c", xs=xs, negrita=True), _fila("SINT d", "", "5", xs=xs))
        _texto(lienzo, 300.2, 660, "1")

    assert _leer(con_texto)[0][1].texto == "SINT d | 1 | 5"


def test_una_celda_combinada_desplazada_lleva_el_rotulo_de_su_primera_columna() -> None:
    bloques = _leer(_pagina(CABEZA, _fila(*DATOS), _fila("SINT total", "9", xs=(72, 360, 522))))[0]

    assert _pares(bloques)[1] == "SINT Indicador: SINT total | SINT Minimo: 9"


def test_una_continuacion_con_una_fila_de_total_lleva_los_rotulos() -> None:
    paginas = _leer(PRIMERA, _pagina(_fila(*OTROS), _fila("SINT total", "9", xs=(72, 372, 522))))

    assert _pares(paginas[1]) == [*HEREDA, "SINT Indicador: SINT total | SINT Minimo: 9"]


def test_una_tabla_solo_de_cifras_no_se_toma_por_una_cabecera_repetida() -> None:
    primera = _pagina(CABEZA, _fila("1", "2", "3"))

    paginas = _leer(primera, _pagina(_fila("4", "5", "6"), arriba=676))

    assert _pares(paginas[1]) == [_con(ROTULOS, ["4", "5", "6"])]


def _posicion(x0: float, x1: float, y0: float = 300.0) -> Linea:
    caja = Caja(x0, y0, x1, y0 + 10)
    return Linea("SINT pie", caja, caja)


@pytest.mark.parametrize(
    ("x0", "x1", "continua"),
    [(72, 120, True), (74, 150, True), (50, 122, True), (100, 148, False)],
    ids=["igual", "solo_izquierda", "solo_derecha", "ninguna"],
)
def test_una_linea_se_repite_si_empieza_o_acaba_en_el_mismo_sitio(x0: float, x1: float, continua: bool) -> None:
    previa = Geometria(0, 792, (_posicion(72, 120),), (_en_pagina(),))
    actual = Geometria(0, 792, (_posicion(x0, x1),))
    tabla = _en_pagina(caja=Caja(72, 400, 522, 450))

    assert (anterior_que_sigue(tabla, actual, previa) is not None) is continua


def _en_pagina(
    verticales: tuple[float, ...] = X3,
    con_texto: tuple[float, ...] = X3,
    giro: int = 0,
    caja: Caja | None = None,
) -> TablaDePagina:
    caja = caja or Caja(72, 92, 522, 140)
    return TablaDePagina(1, (Linea("SINT fila", caja, caja),), caja, giro, verticales, con_texto)


@pytest.mark.parametrize(
    "otra",
    [
        _en_pagina((60, 72, 222, 372, 522), (72, 222)),
        _en_pagina((72, 222, 372, 522, 540), (72, 222)),
        _en_pagina((72, 222, 522), (72, 222, 522)),
        _en_pagina((72, 222, 300, 372, 522), (72, 222, 300, 372, 522)),
        _en_pagina(giro=90),
    ],
    ids=["borde_izquierdo", "borde_derecho", "falta_una", "sobra_una", "girada"],
)
def test_no_continua_una_tabla_con_otros_bordes_columnas_o_giro(otra: TablaDePagina) -> None:
    previa = Geometria(0, 792, tablas=(_en_pagina(),))

    assert anterior_que_sigue(otra, Geometria(0, 792), previa) is None


def test_un_recuadro_en_el_margen_no_es_la_ultima_tabla() -> None:
    def con_recuadro(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, CABEZA, _fila(*DATOS))
        _tabla(lienzo, 60, _fila("SINT nota en un recuadro", xs=(72, 522)))
        _tabla(lienzo, 36, _fila("SINT otra nota", xs=(72, 522)))

    def primera_con_dos_columnas_iguales(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila(*OTROS))

    assert _pares(_leer(con_recuadro, primera_con_dos_columnas_iguales)[1]) == HEREDA


ENCIMA = [Rotulo(72, 222, "a"), Rotulo(222, 372, "b"), Rotulo(372, 522, "c")]


@pytest.mark.parametrize(
    ("x0", "x1", "esperado"),
    [
        (357, 522, "c"),
        (330, 440, "c"),
        (290, 522, "propio"),
        (357, 380, "propio"),
        (222, 522, "propio"),
        (370, 522, "propio"),
        (400, 522, "propio"),
        (600, 700, "propio"),
    ],
    ids=["desplazada", "poco_antes", "mitad", "apenas_pasa", "alineada", "a_3_puntos", "sin_siguiente", "fuera"],
)
def test_el_rotulo_de_una_celda_que_empieza_antes_que_su_columna(x0: float, x1: float, esperado: str) -> None:
    assert rotulo_de(Caja(x0, 0, x1, 1), ENCIMA, "propio") == esperado


def test_sin_un_rotulo_encima_la_celda_conserva_el_de_su_columna() -> None:
    assert rotulo_de(Caja(357, 0, 522, 1), ENCIMA[2:], "propio") == "propio"


def test_un_colspan_del_ocr_dice_las_columnas_que_abarca() -> None:
    celdas = tablas.tabla_desde_html("<table><tr><td colspan='3'>T</td></tr></table>")

    assert celdas is not None
    assert [c.abarca for c in celdas[0]] == [3, 3, 3]


def test_tres_filas_al_final_de_la_pagina_no_pasan_la_ultima() -> None:
    paginas = _leer(_al_final(_fila(*TEXTOS), _fila(*TEXTOS), _fila(*ROTULOS)), SIGUE)

    assert _pares(paginas[1]) == [None]


def test_con_7_puntos_de_desfase_las_columnas_no_se_unen() -> None:
    bloques = _desplazada((72, 229, 372, 522))

    assert bloques[1].texto == "SINT liquidez |  | SINT activo | 1,50"


def test_con_el_encabezado_abajo_cada_valor_lleva_el_rotulo_que_tiene_debajo() -> None:
    xs = (72, 202, 352, 522)

    bloques = _leer(_pagina(_fila(*DATOS, xs=xs), _fila(*OTROS, xs=xs), CABEZA))[0]

    assert _pares(bloques) == [_con(ROTULOS, DATOS), _con(ROTULOS, OTROS)]


@pytest.mark.parametrize(
    "html",
    [
        "<tr><th colspan='2'>T</th></tr><tr><th colspan='2'>Rango</th></tr><tr><td>1</td><td>2</td></tr>",
        "<tr><td colspan='2'>T</td></tr><tr><th>Objeto</th><td>obra</td></tr><tr><th>Plazo</th><td>un mes</td></tr>",
    ],
    ids=["un_solo_rotulo", "rotulos_a_la_izquierda"],
)
def test_sin_fila_de_rotulos_arriba_no_hay_titulo(html: str) -> None:
    celdas = tablas.tabla_desde_html(f"<table>{html}</table>")
    assert celdas is not None

    normalizada = tablas.normalizar_tabla(celdas)

    assert normalizada is not None
    assert normalizada.titulo == ""


# --- Una fila sola que puede venir de la página anterior ----------------------------------------------------------

PIE_DE_TABLA = ["SINT calidad", "SINT plan", "SINT anual"]


def test_la_unica_fila_de_la_pagina_central_no_pasa_a_encabezado_aunque_no_se_vea_que_continua() -> None:
    """La segunda página parte una celda en dos: no continúa a la primera, y no trae texto propio."""
    central = _pagina(_fila("SINT a", "SINT b", "SINT c", "SINT d", xs=(72, 150, 222, 372, 522)))

    paginas = _leer(
        PRIMERA, central, _pagina(_fila("SINT e", "SINT f", "SINT g", "SINT h", xs=(72, 150, 222, 372, 522)))
    )

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1"]
    assert _pares(paginas[2]) == [None]


def test_con_las_mismas_columnas_la_primera_fila_de_la_pagina_no_pasa_a_encabezado() -> None:
    central = _pagina(_fila(*PIE_DE_TABLA), textos=[(680, "SINT aparte")], arriba=650)

    paginas = _leer(PRIMERA, central, _sigue(0))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1"]


def test_el_texto_de_una_fila_abierta_no_es_texto_propio_de_la_pagina() -> None:
    xs = (72, 300, 522)

    def central(lienzo: Canvas) -> None:
        for x in xs:
            lienzo.line(x, 700, x, 724)
        _texto(lienzo, 78, 708, "SINT termina")
        _tabla(lienzo, 700, _fila("SINT cargo", "SINT perfil", xs=xs))

    paginas = _leer(PRIMERA, central, _pagina(_fila("SINT director", "SINT ingeniero", xs=xs)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1"]


def _solo_texto(lienzo: Canvas) -> None:
    _texto(lienzo, 72, 400, "SINT pagina de texto")


def test_sin_tablas_en_la_pagina_anterior_la_fila_sola_pasa() -> None:
    paginas = _leer(_solo_texto, _pagina(_fila(*ROTULOS)), SIGUE)

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, encabezado"]
    assert _pares(paginas[2]) == HEREDA


def test_una_fila_sola_que_no_es_la_primera_tabla_de_la_pagina_pasa() -> None:
    def central(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila(*TEXTOS), _fila(*TEXTOS))
        _tabla(lienzo, 130, _fila(*ROTULOS))

    paginas = _leer(PRIMERA, central, SIGUE)

    assert _pares(paginas[2]) == HEREDA


def test_con_texto_propio_encima_y_otras_columnas_la_fila_sola_si_pasa() -> None:
    xs = (72, 300, 522)
    central = _pagina(_fila("SINT cargo", "SINT perfil", xs=xs), textos=[(720, "SINT aparte")], arriba=650)

    paginas = _leer(PRIMERA, central, _pagina(_fila("SINT director", "SINT ingeniero", xs=xs)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, encabezado"]
    assert _pares(paginas[2]) == ["SINT cargo: SINT director | SINT perfil: SINT ingeniero"]


def test_un_recuadro_encima_cuenta_como_texto_propio() -> None:
    xs = (72, 300, 522)

    def central(lienzo: Canvas) -> None:
        aviso = _fila("SINT aviso de la entidad", xs=(72, 522))
        _tabla(lienzo, 760, aviso, _fila("SINT segundo renglon", xs=(72, 522)))
        _tabla(lienzo, 650, _fila("SINT cargo", "SINT perfil", xs=xs))

    paginas = _leer(PRIMERA, central, _pagina(_fila("SINT director", "SINT ingeniero", xs=xs)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, encabezado"]


# --- La fila cortada que queda abierta ----------------------------------------------------------------------------


def _abierta_abajo(lienzo: Canvas, hasta: float = 600, texto_x: float = 78) -> None:
    """Las verticales siguen bajo la última línea: la fila cortada no tiene línea inferior."""
    _tabla(lienzo, 700, CABEZA, _fila(*DATOS))
    for x in X3:
        lienzo.line(x, 652, x, hasta)
    _texto(lienzo, texto_x, 630, "SINT empieza")


def _abierta_arriba(lienzo: Canvas, desde: float = 724) -> None:
    for x in X3:
        lienzo.line(x, 700, x, desde)
    _texto(lienzo, 78, 708, "SINT termina")
    _tabla(lienzo, 700, _fila(*OTROS))


def test_el_texto_de_una_fila_abierta_no_impide_heredar() -> None:
    paginas = _leer(_abierta_abajo, _abierta_arriba)

    assert _pares(paginas[1]) == HEREDA
    assert [b.texto for b in paginas[0] if b.tipo is TipoBloque.texto] == ["SINT empieza"]
    assert [b.texto for b in paginas[1] if b.tipo is TipoBloque.texto] == ["SINT termina"]


def test_las_verticales_de_una_fila_abierta_pueden_ir_por_tramos() -> None:
    def por_tramos(lienzo: Canvas) -> None:
        _abierta_abajo(lienzo, hasta=640)
        for x in X3:
            lienzo.line(x, 640, x, 600)

    assert _pares(_leer(por_tramos, SIGUE)[1]) == HEREDA


@pytest.mark.parametrize(
    ("hasta", "texto_x"), [(652, 78), (640, 78), (600, 530)], ids=["sin_verticales", "cortas", "fuera_de_los_bordes"]
)
def test_un_texto_fuera_de_la_fila_abierta_impide_heredar(hasta: float, texto_x: float) -> None:
    paginas = _leer(lambda lienzo: _abierta_abajo(lienzo, hasta, texto_x), SIGUE)

    assert _pares(paginas[1]) == [None]


def test_un_texto_encima_de_las_verticales_abiertas_impide_heredar() -> None:
    assert _pares(_leer(PRIMERA, lambda lienzo: _abierta_arriba(lienzo, desde=704))[1]) == [None]


# --- Filas marcadas en una continuación ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "marcada",
    [_fila("", "SINT sigue", "", negrita=True), _fila("SINT capacidad juridica", xs=(72, 522), negrita=True)],
    ids=["celdas_vacias", "seccion"],
)
def test_una_fila_marcada_que_no_es_un_encabezado_no_sustituye_al_heredado(marcada: Fila) -> None:
    paginas = _leer(PRIMERA, _pagina(marcada, _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1", "tabla 1, fila 2"]
    assert _pares(paginas[1])[1] == HEREDA[0]


def test_en_el_ocr_una_fila_marcada_con_celdas_vacias_sigue_siendo_encabezado() -> None:
    celdas = tablas.tabla_desde_html("<table><tr><th></th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>")
    assert celdas is not None

    normalizada = tablas.normalizar_tabla(celdas, encabezado_previo=["x", "y"])

    assert normalizada is not None
    assert normalizada.encabezados == ["", "B"]


def test_un_titulo_en_negrita_en_el_margen_superior_impide_heredar() -> None:
    def con_titulo(lienzo: Canvas) -> None:
        _texto(lienzo, 72, 750, "SINT Experiencia", True)
        _tabla(lienzo, 700, _fila(*OTROS))

    assert _pares(_leer(PRIMERA, con_titulo)[1]) == [None]


def test_un_valor_sin_rotulo_toma_el_de_la_unica_celda_que_lo_cubre() -> None:
    """Las verticales de los datos distan más de 6 pt: entre la fila de rótulos y los datos hay una columna sin rótulo."""
    encabezado = _fila("SINT Item", "", "SINT Requisito", "SINT Valor", xs=(72, 200, 222, 372, 522), negrita=True)
    datos = _fila("SINT uno", "SINT dos", "SINT tres", xs=(72, 200, 372, 522))

    assert _pares(_leer(_pagina(encabezado, datos))[0]) == [
        "SINT Item: SINT uno | SINT Requisito: SINT dos | SINT Valor: SINT tres"
    ]


@pytest.mark.parametrize(
    ("caja", "vecinas", "esperado"),
    [
        (Caja(200, 0, 372, 1), [], "b"),
        (Caja(200, 0, 372, 1), [Caja(72, 0, 200, 1)], "b"),
        (Caja(200, 0, 372, 1), [Caja(300, 0, 372, 1)], ""),
        (Caja(147, 0, 297, 1), [], ""),
        (Caja(72, 0, 522, 1), [], ""),
    ],
    ids=["sola", "vecina_bajo_otra", "compartida", "a_medias", "combinada"],
)
def test_rotulo_de_un_valor_que_se_quedo_sin_el(caja: Caja, vecinas: list[Caja], esperado: str) -> None:
    rotulos = [Rotulo(72, 222, "a"), Rotulo(222, 372, "b"), Rotulo(372, 522, "c")]

    assert rotulo_sobre(caja, rotulos, vecinas) == esperado


# --- Casos que ya daban bien --------------------------------------------------------------------------------------


def test_un_parrafo_encima_de_la_tabla_anterior_no_impide_heredar() -> None:
    primera = _pagina(CABEZA, _fila(*DATOS), arriba=400, textos=[(500, "SINT parrafo")])

    assert _pares(_leer(primera, SIGUE)[1]) == HEREDA


def test_en_la_segunda_tabla_de_la_primera_pagina_la_fila_sola_pasa() -> None:
    def primera(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila(*TEXTOS), _fila(*TEXTOS))
        _tabla(lienzo, 130, _fila(*ROTULOS))

    paginas = _leer(primera, SIGUE)

    assert [(b.localizador, b.tipo.value, b.texto) for b in paginas[0]] == [
        ("p. 1, tabla 1, fila 1", "fila_tabla", " | ".join(TEXTOS)),
        ("p. 1, tabla 1, fila 2", "fila_tabla", " | ".join(TEXTOS)),
        ("p. 1, tabla 2, encabezado", "encabezado", " | ".join(ROTULOS)),
    ]
    assert _pares(paginas[1]) == HEREDA


@pytest.mark.parametrize(
    "penultima",
    [_fila("SINT resto", "", ""), _fila("SINT combinada", "SINT c", xs=(72, 372, 522))],
    ids=["con_vacias", "combinada"],
)
def test_dos_filas_al_final_no_son_un_titulo_y_sus_rotulos(penultima: Fila) -> None:
    paginas = _leer(_al_final(penultima, _fila(*ROTULOS)), SIGUE)

    assert [sitio for sitio, _ in _tipos(paginas[0])] == ["tabla 1, fila 1", "tabla 1, fila 2"]
    assert _pares(paginas[1]) == [None]


def test_un_encabezado_partido_se_hereda() -> None:
    def primera(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila("SINT Item", "SINT Rango", xs=(72, 222, 522), negrita=True))
        _tabla(lienzo, 676, _fila("SINT Item", "SINT Min", "SINT Max", negrita=True), _fila(*DATOS))

    paginas = _leer(primera, SIGUE)

    assert _pares(paginas[1]) == [_con(["SINT Item", "SINT Rango SINT Min", "SINT Rango SINT Max"], OTROS)]


def test_el_titulo_y_los_rotulos_repetidos_sin_negrita_no_quedan_como_datos() -> None:
    repetida = _pagina(_fila(TITULO, xs=(72, 522)), _fila(*ROTULOS), _fila(*OTROS))

    paginas = _leer(_pagina(_titulo(), CABEZA, _fila(*DATOS)), repetida)

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, título", "tabla 1, encabezado", "tabla 1, fila 1"]
    assert _pares(paginas[1]) == HEREDA


def test_una_columna_vacia_en_la_primera_pagina_no_descoloca_los_rotulos() -> None:
    primera = _pagina(_fila("SINT A", "", "SINT C", negrita=True), _fila("SINT a", "", "SINT c"))

    paginas = _leer(primera, _pagina(_fila("SINT d", "SINT e", "")))

    assert _pares(paginas[1]) == ["SINT A: SINT d | SINT e"]


# --- Mejoras ------------------------------------------------------------------------------------------------------


def test_con_una_vertical_de_mas_una_nota_al_pie_impide_heredar() -> None:
    primera = _pagina(CABEZA, _fila(*DATOS), textos=[(40, "SINT nota")])
    segunda = _pagina(_fila("SINT a", "SINT b", "SINT c", "SINT d", xs=(72, 222, 300, 372, 522)))

    assert _pares(_leer(primera, segunda)[1]) == [None]


def test_continua_entre_paginas_giradas_igual() -> None:
    def girada(*filas: Fila) -> Dibujo:
        def dibujar(lienzo: Canvas) -> None:
            lienzo.translate(LETTER[0], 0)
            lienzo.rotate(90)
            _texto(lienzo, 72, 560, "SINT anexo")
            _tabla(lienzo, 500, *filas)

        return dibujar

    assert _pares(_leer(girada(CABEZA, _fila(*DATOS)), girada(_fila(*OTROS)))[1]) == HEREDA


def test_las_columnas_a_4_puntos_no_coinciden() -> None:
    assert _pares(_leer(PRIMERA, _pagina(_fila(*OTROS, xs=(76, 226, 376, 526))))[1]) == [None]


def test_un_texto_al_12_por_ciento_de_la_pagina_cuenta() -> None:
    assert _pares(_leer(PRIMERA, _pagina(_fila(*OTROS), arriba=650, textos=[(697, "SINT nota")]))[1]) == [None]


def test_verticales_muy_juntas_en_cadena_no_unen_columnas_alejadas() -> None:
    xs = (72, 300, 305, 310, 522)

    def dibujar(lienzo: Canvas) -> None:
        _tabla(lienzo, 700, _fila("SINT a", "", "", "SINT b", xs=xs, negrita=True), _fila("SINT c", "", "", "5", xs=xs))

    assert _pares(_leer(dibujar)[0]) == ["SINT a: SINT c | SINT b: 5"]


def test_las_cajas_del_titulo_y_del_encabezado_pendientes_son_sus_filas() -> None:
    bloques = _leer(_al_final(_titulo(), _fila(*ROTULOS)), SIGUE)[0]

    cajas = [(b.caja.y0, b.caja.y1) for b in bloques if b.tipo is TipoBloque.encabezado and b.caja is not None]
    assert cajas == [pytest.approx((662, 686)), pytest.approx((686, 710))]


def test_una_fila_en_blanco_junto_a_los_rotulos_no_impide_que_pasen() -> None:
    paginas = _leer(_al_final(_fila(*ROTULOS), _fila("", "", "")), SIGUE)

    assert _pares(paginas[1]) == HEREDA


def test_antes_de_una_pagina_sin_texto_la_fila_sola_y_el_recuadro_quedan_como_estan() -> None:
    def primera(lienzo: Canvas) -> None:
        _tabla(lienzo, 200, _fila(*ROTULOS))
        _tabla(lienzo, 100, _fila("SINT recuadro", xs=(72, 522)))

    lectura = leer_pdf(_pdf(primera, lambda _: None))

    assert [(b.tipo.value, b.texto) for b in lectura.unidades[0].bloques] == [
        ("fila_tabla", " | ".join(ROTULOS)),
        ("texto", "SINT recuadro"),
    ]
    assert lectura.unidades[1].requiere_ocr


def test_un_encabezado_repetido_con_una_celda_vacia_sigue_siendolo() -> None:
    cabeza = _fila("SINT A", "", "SINT C", negrita=True)

    paginas = _leer(_pagina(cabeza, _fila(*DATOS)), _pagina(cabeza, _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, encabezado", "tabla 1, fila 1"]


def test_una_cabecera_repetida_no_es_texto_propio_de_la_pagina() -> None:
    cabecera = [(750.0, "SINT entidad")]
    xs = (72, 300, 522)
    primera = _pagina(CABEZA, _fila(*DATOS), textos=cabecera)
    central = _pagina(_fila("SINT cargo", "SINT perfil", xs=xs), textos=cabecera)

    paginas = _leer(primera, central, _pagina(_fila("SINT director", "SINT ingeniero", xs=xs)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1"]


# --- Encabezados nuevos con la esquina vacía y valores combinados -------------------------------------------------


@pytest.mark.parametrize("con_titulo", [False, True], ids=["sin_titulo", "con_titulo"])
def test_un_encabezado_nuevo_con_la_esquina_vacia_no_hereda_el_anterior(con_titulo: bool) -> None:
    titulo = [_titulo()] if con_titulo else []
    cabeza = _fila("", "SINT Cargo", "SINT Titulo", negrita=True)

    paginas = _leer(PRIMERA, _pagina(*titulo, cabeza, _fila("1", "SINT director", "SINT ingeniero")))

    assert [sitio for sitio, _ in _tipos(paginas[1])][-2:] == ["tabla 1, encabezado", "tabla 1, fila 1"]
    assert _pares(paginas[1]) == ["1 | SINT Cargo: SINT director | SINT Titulo: SINT ingeniero"]


@pytest.mark.parametrize(
    "marcada",
    [_fila("SINT SUBTOTAL", "300", xs=(72, 372, 522), negrita=True), _fila("SINT SUBTOTAL", "", "300", negrita=True)],
    ids=["combinada", "con_vacia"],
)
def test_un_subtotal_en_negrita_no_sustituye_al_heredado(marcada: Fila) -> None:
    paginas = _leer(PRIMERA, _pagina(marcada, _fila(*OTROS)))

    assert [sitio for sitio, _ in _tipos(paginas[1])] == ["tabla 1, fila 1", "tabla 1, fila 2"]
    assert _pares(paginas[1])[1] == HEREDA[0]


def test_un_valor_que_cubre_entera_una_columna_sin_rotulo_no_toma_el_de_la_vecina() -> None:
    xs = (72, 170, 310, 450)
    cabeza = _fila("", "SINT Cumple", "SINT Folio", xs=xs, negrita=True)
    fila = _fila("SINT uno", "SINT si", "3", xs=xs)
    combinada = _fila("SINT certificado de aseo", "4", xs=(72, 310, 450))

    assert _pares(_leer(_pagina(cabeza, fila, combinada))[0])[1] == "SINT certificado de aseo | SINT Folio: 4"


@pytest.mark.parametrize(
    ("rotulos", "esperado"),
    [
        ([Rotulo(72, 170, ""), Rotulo(170, 310, "b")], ""),
        ([Rotulo(72, 100, "a"), Rotulo(100, 310, "b")], ""),
        ([Rotulo(72, 94, ""), Rotulo(94, 310, "b")], "b"),
    ],
    ids=["columna_vacia", "columna_estrecha_rotulada", "franja_vacia"],
)
def test_un_valor_que_cubre_otra_columna_entera(rotulos: list[Rotulo], esperado: str) -> None:
    assert rotulo_sobre(Caja(72, 0, 310, 1), rotulos, []) == esperado
