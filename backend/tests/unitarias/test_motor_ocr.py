"""Motores de OCR y render de páginas (EBI-48): conversión de cajas, topes y fallos, sin red."""

from collections.abc import Callable
from io import BytesIO
from typing import Any

import httpx
import pypdfium2  # type: ignore[import-untyped]  # no publica tipos
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores import ocr
from secopilot.lectores.comun import Caja, LecturaFallida
from secopilot.lectores.pdf import leer_pdf
from secopilot.lectores.tablas import Celda, tabla_desde_html
from tests.fabricas.ocr import ocr_respuesta_sint
from tests.fabricas.pdf import pliego_sint

ENTRADA = ocr.EntradaOcr(b"\x89PNG-SINT", 1, b"%PDF-SINT")


def _servidor(monkeypatch: pytest.MonkeyPatch, responder: Callable[[httpx.Request], httpx.Response]) -> list[str]:
    peticiones: list[str] = []
    transporte = httpx.MockTransport(responder)

    def manejar(_: httpx.HTTPTransport, peticion: httpx.Request) -> httpx.Response:
        peticiones.append(f"{peticion.method} {peticion.url}")
        return transporte.handle_request(peticion)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", manejar)
    return peticiones


def _motor(**opciones: Any) -> ocr.MotorOcrHttp:
    return ocr.MotorOcrHttp("http://sint-ocr.invalid:8765/", espera_s=0, **opciones)


def test_las_cajas_en_pixeles_pasan_a_puntos(monkeypatch: pytest.MonkeyPatch) -> None:
    peticiones = _servidor(monkeypatch, lambda _: httpx.Response(200, json=ocr_respuesta_sint()))

    pagina = _motor().reconocer(ENTRADA)

    assert peticiones == ["POST http://sint-ocr.invalid:8765/ocr"]
    assert pagina.bloques == [ocr.BloqueOcr("SINT texto reconocido por el servidor", Caja(72, 72, 540, 96))]
    assert pagina.tablas[0].caja == Caja(72, 144, 540, 216)


@pytest.mark.parametrize("fallo", ["503", "tiempo", "conexion"])
def test_reintenta_y_termina_en_ocr_no_disponible(fallo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(peticion: httpx.Request) -> httpx.Response:
        if fallo == "tiempo":
            raise httpx.ReadTimeout("SINT", request=peticion)
        if fallo == "conexion":
            raise httpx.ConnectError("SINT", request=peticion)
        return httpx.Response(503)

    peticiones = _servidor(monkeypatch, responder)

    with pytest.raises(ocr.OcrNoDisponible):
        _motor().reconocer(ENTRADA)
    assert len(peticiones) == 2


def test_un_fallo_pasajero_se_recupera(monkeypatch: pytest.MonkeyPatch) -> None:
    respuestas = [httpx.Response(500), httpx.Response(200, json=ocr_respuesta_sint())]
    _servidor(monkeypatch, lambda _: respuestas.pop(0))

    assert _motor().reconocer(ENTRADA).bloques


def _con(**cambios: Any) -> dict[str, Any]:
    return {**ocr_respuesta_sint(), **cambios}


@pytest.mark.parametrize(
    "respuesta",
    [
        httpx.Response(400),
        httpx.Response(302, headers={"Location": "http://sint-otro.invalid"}),
        httpx.Response(200, content=b"no es json"),
        httpx.Response(200, content=b"[" * 100_000),
        httpx.Response(200, json=[]),
        httpx.Response(200, json=_con(dpi=0)),
        httpx.Response(200, json=_con(dpi="300")),
        httpx.Response(200, content=b'{"bloques": [], "tablas": [], "dpi": NaN}'),
        httpx.Response(200, json=_con(bloques=None)),
        httpx.Response(200, json=_con(bloques=["x"])),
        httpx.Response(200, json=_con(bloques=[{"texto": 3, "caja": [0, 0, 1, 1]}])),
        httpx.Response(200, content=b'{"bloques":[{"texto":"\\ud800","caja":[0,0,1,1]}],"tablas":[],"dpi":300}'),
        httpx.Response(200, json=_con(bloques=[{"texto": "a", "caja": [0, 0, 1]}])),
        httpx.Response(200, json=_con(bloques=[{"texto": "a", "caja": [2, 0, 1, 1]}])),
        httpx.Response(200, json=_con(bloques=[{"texto": "a", "caja": [0, 0, True, 1]}])),
        httpx.Response(200, content=b'{"bloques":[{"texto":"a","caja":[0,0,1e999,1]}],"tablas":[],"dpi":300}'),
        httpx.Response(200, json=_con(tablas=[{"html": None, "caja": [0, 0, 1, 1]}])),
    ],
)
def test_una_respuesta_invalida_es_ocr_no_disponible_sin_reintentar(
    respuesta: httpx.Response, monkeypatch: pytest.MonkeyPatch
) -> None:
    peticiones = _servidor(monkeypatch, lambda _: respuesta)

    with pytest.raises(ocr.OcrNoDisponible):
        _motor().reconocer(ENTRADA)
    assert len(peticiones) == 1


def test_una_url_mal_escrita_es_ocr_no_disponible() -> None:
    with pytest.raises(ocr.OcrNoDisponible):
        ocr.MotorOcrHttp("http://sint:puerto", espera_s=0).reconocer(ENTRADA)


def _bloques(cuantos: int) -> dict[str, Any]:
    return _con(bloques=[{"texto": "a", "caja": [0, 0, 1, 1]}] * cuantos, tablas=[])


def _tablas(cuantas: int, largo: int = 10) -> dict[str, Any]:
    return _con(bloques=[], tablas=[{"html": "a" * largo, "caja": [0, 0, 1, 1]}] * cuantas)


@pytest.mark.parametrize(
    ("en_el_limite", "pasado"),
    [
        (_bloques(ocr.BLOQUES_MAX_PAGINA), _bloques(ocr.BLOQUES_MAX_PAGINA + 1)),
        (_tablas(ocr.TABLAS_MAX_PAGINA), _tablas(ocr.TABLAS_MAX_PAGINA + 1)),
        (_tablas(1, ocr.TABLA_HTML_MAX), _tablas(1, ocr.TABLA_HTML_MAX + 1)),
    ],
)
def test_los_topes_de_la_respuesta(
    en_el_limite: dict[str, Any], pasado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    respuestas = [en_el_limite, pasado]
    _servidor(monkeypatch, lambda _: httpx.Response(200, json=respuestas.pop(0)))

    _motor().reconocer(ENTRADA)
    with pytest.raises(ocr.OcrNoDisponible):
        _motor().reconocer(ENTRADA)


def test_el_tope_del_cuerpo_de_la_respuesta(monkeypatch: pytest.MonkeyPatch) -> None:
    base = b'{"bloques":[],"tablas":[],"dpi":300}'
    cuerpos = [base.ljust(ocr.RESPUESTA_MAX), base.ljust(ocr.RESPUESTA_MAX + 1)]
    _servidor(monkeypatch, lambda _: httpx.Response(200, content=cuerpos.pop(0)))

    assert _motor().reconocer(ENTRADA) == ocr.PaginaOcr([], [])
    with pytest.raises(ocr.OcrNoDisponible):
        _motor().reconocer(ENTRADA)


def test_la_pagina_se_guarda_y_se_recupera_como_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _servidor(monkeypatch, lambda _: httpx.Response(200, json=ocr_respuesta_sint()))
    pagina = _motor().reconocer(ENTRADA)

    assert ocr.pagina_desde_json(ocr.pagina_a_json(pagina)) == pagina


def test_celdas_de_una_tabla_en_html_y_con_otra_dentro_ninguna() -> None:
    html = (
        "<table><tr><th>SINT a</th><th> SINT\n b </th></tr><tr><td></td><td></td></tr>"
        "<tr><td>SINT c<br>d</td><td>{}</td></tr></table>"
    )

    celdas = tabla_desde_html(html.format(""))

    assert celdas is not None
    assert [[c.texto for c in fila] for fila in celdas] == [["SINT a", "SINT b"], ["", ""], ["SINT c d", ""]]
    # Con otra tabla dentro, sus filas se mezclarían con las de fuera: queda sin estructura.
    anidada = html.format("<table><tr><td>SINT dentro</td></tr></table>")
    assert tabla_desde_html(anidada) is None
    assert ocr.texto_de_tabla(anidada) == "SINT a SINT b SINT c d SINT dentro"


def test_una_tabla_demasiado_anidada_es_ocr_no_disponible() -> None:
    assert tabla_desde_html("<div>" * 400 + "<table><tr><td>SINT</td></tr></table>") == [[Celda("SINT")]]
    assert tabla_desde_html("<div>" * 600) is None
    with pytest.raises(ocr.OcrNoDisponible):
        ocr.texto_de_tabla("<div>" * 600)


def _pdf(ancho: float, alto: float) -> bytes:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=(ancho, alto), invariant=1)
    lienzo.drawString(10, 10, "SINT")
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def test_la_pagina_se_renderiza_a_300_dpi() -> None:
    png = ocr.renderizar(pliego_sint(2), 2)

    assert png is not None
    ancho, alto = Image.open(BytesIO(png)).size
    assert ancho in (2550, 2551)
    assert alto in (3300, 3301)


def test_una_pagina_con_demasiados_pixeles_no_se_renderiza() -> None:
    assert ocr.PIXELES_MAX == 5000 * 8000
    assert ocr.renderizar(_pdf(1199.9, 1919.9), 1) is not None  # 5000 x 8000 píxeles
    assert ocr.renderizar(_pdf(1199.9, 1920.1), 1) is None  # una fila de píxeles más
    assert ocr.renderizar(_pdf(14400, 14400), 1) is None


def test_un_pdf_que_pdfium_no_abre_es_ilegible() -> None:
    with pytest.raises(LecturaFallida, match="lectura:pdf_ilegible"):
        ocr.renderizar(b"%PDF-1.7 SINT", 1)


def test_el_determinista_devuelve_vacia_una_pagina_sin_metadatos() -> None:
    motor = ocr.MotorOcrDeterminista()

    assert motor.version == "determinista-1"
    assert motor.reconocer(ocr.EntradaOcr(b"", 1, pliego_sint(1))) == ocr.PaginaOcr([], [])


@pytest.mark.parametrize("claves", ["SINT-OCR:%%%", "SINT-OCR:W10=", "SINT-OCR:eyIxIjogM30="])
def test_el_determinista_ignora_metadatos_mal_formados(claves: str) -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, invariant=1)
    lienzo.setKeywords(claves)
    lienzo.showPage()
    lienzo.save()

    assert ocr.MotorOcrDeterminista().reconocer(ocr.EntradaOcr(b"", 1, salida.getvalue())) == ocr.PaginaOcr([], [])


def test_el_determinista_pide_continuar_para_pausar() -> None:
    with pytest.raises(ValueError, match="continuar"):
        ocr.MotorOcrDeterminista(pausa_tras=1)


def test_cada_numero_renderiza_su_pagina() -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, invariant=1)
    for medidas in [(144, 288), (288, 72)]:
        lienzo.setPageSize(medidas)
        lienzo.drawString(10, 10, "SINT")
        lienzo.showPage()
    lienzo.save()

    tamanos = [Image.open(BytesIO(ocr.renderizar(salida.getvalue(), n) or b"")).size for n in (1, 2)]

    assert tamanos == [(600, 1200), (1200, 300)]


@pytest.mark.parametrize(
    ("opciones", "lectura_s", "conexion_s"), [({}, 120, 5), ({"timeout_s": 7.0}, 7, 5), ({"timeout_s": 2.0}, 2, 2)]
)
def test_el_tiempo_limite_llega_a_la_peticion(
    opciones: dict[str, float], lectura_s: float, conexion_s: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    tiempos: list[dict[str, float]] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        tiempos.append(peticion.extensions["timeout"])
        return httpx.Response(200, json=ocr_respuesta_sint())

    _servidor(monkeypatch, responder)

    _motor(**opciones).reconocer(ENTRADA)

    assert tiempos == [{"connect": conexion_s, "read": lectura_s, "write": lectura_s, "pool": lectura_s}]


@pytest.mark.parametrize("giro", [0, 90])
def test_con_cropbox_la_palabra_da_la_misma_caja_que_el_lector_nativo(giro: int) -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=(600, 800), invariant=1, cropBox=(100, 200, 500, 700))
    lienzo.setPageRotation(giro)
    lienzo.setFont("Helvetica", 48)
    lienzo.drawString(200, 500, "SINT")
    lienzo.showPage()
    lienzo.save()
    pdf = salida.getvalue()
    assert b"/CropBox" in pdf
    (bloque,) = leer_pdf(pdf).unidades[0].bloques
    nativa = bloque.caja
    assert nativa is not None

    png = ocr.renderizar(pdf, 1)

    assert png is not None
    tinta = Image.open(BytesIO(png)).convert("L").point(lambda v: 255 if v < 128 else 0).getbbox()
    assert tinta is not None
    x0, y0, x1, y1 = (v * 72 / ocr.DPI for v in tinta)
    # La tinta va dentro de la caja de la fuente, que sobra por arriba y por abajo (ascendente y descendente).
    assert nativa.x0 - 2 <= x0 <= x1 <= nativa.x1 + 2
    assert nativa.y0 - 2 <= y0 <= y1 <= nativa.y1 + 2
    assert max(x1 - x0, y1 - y0) >= 0.9 * max(nativa.x1 - nativa.x0, nativa.y1 - nativa.y0)


def test_los_campos_de_formulario_rellenados_se_dibujan() -> None:
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=(300, 200), invariant=1)
    lienzo.acroForm.textfield(name="sint", value="SINT RELLENADO", x=50, y=100, width=200, height=30, borderWidth=0)
    lienzo.showPage()
    lienzo.save()

    png = ocr.renderizar(salida.getvalue(), 1)

    assert png is not None
    imagen = Image.open(BytesIO(png)).convert("L")
    assert imagen.point(lambda v: 255 if v < 128 else 0).getbbox() is not None


def test_una_pagina_que_pdfium_no_abre_se_queda_sin_imagen(monkeypatch: pytest.MonkeyPatch) -> None:
    original = pypdfium2.PdfDocument.get_page

    def get_page(pdf: Any, indice: int) -> Any:
        if indice == 0:
            raise pypdfium2.PdfiumError("SINT")
        return original(pdf, indice)

    monkeypatch.setattr(pypdfium2.PdfDocument, "get_page", get_page)

    assert ocr.renderizar(pliego_sint(2), 1) is None
    assert ocr.renderizar(pliego_sint(2), 2) is not None


def test_el_orden_de_lectura_del_motor_se_valida_y_se_guarda(monkeypatch: pytest.MonkeyPatch) -> None:
    def con_orden(valor: Any) -> dict[str, Any]:
        return _con(bloques=[{"texto": "SINT", "caja": [0, 0, 1, 1], "orden": valor}], tablas=[])

    pagina = ocr.pagina_desde_json(con_orden(3))

    assert pagina.bloques[0].orden == 3
    assert ocr.pagina_desde_json(ocr.pagina_a_json(pagina)) == pagina
    for malo in (-1, 1.5, True, "3", 10**9):
        with pytest.raises(ocr.OcrNoDisponible):
            ocr.pagina_desde_json(con_orden(malo))
