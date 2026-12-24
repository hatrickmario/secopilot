"""Lectores de DOCX, XLSX y HTML (S2-03): unidades, localizadores y archivos hostiles."""

import zipfile
from datetime import datetime
from io import BytesIO
from typing import Any

import pytest
from docx import Document
from openpyxl import Workbook

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores import comun
from secopilot.lectores import docx as lector_docx
from secopilot.lectores import html as lector_html
from secopilot.lectores import xlsx as lector_xlsx
from secopilot.lectores.comun import BloqueLeido, Lectura, LecturaFallida, comprobar_ooxml, por_caracteres
from secopilot.lectores.docx import leer_docx
from secopilot.lectores.html import leer_html_proceso, numeral_de
from secopilot.lectores.xlsx import leer_xlsx, localizador_de_celda
from tests.fabricas.docx import docx_sint
from tests.fabricas.xlsx import xlsx_sint

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _bloque(largo: int) -> BloqueLeido:
    return BloqueLeido("a" * largo, TipoBloque.texto, "x")


def _guardar(documento: Any) -> bytes:
    salida = BytesIO()
    documento.save(salida)
    return salida.getvalue()


def _textos(lectura: Lectura) -> list[tuple[str, str]]:
    return [(b.localizador, b.texto) for u in lectura.unidades for b in u.bloques]


def _con_entrada(contenido: bytes, nombre: str, cambiar: Any) -> bytes:
    salida = BytesIO()
    with zipfile.ZipFile(BytesIO(contenido)) as origen, zipfile.ZipFile(salida, "w") as destino:
        for entrada in origen.namelist():
            datos = origen.read(entrada)
            destino.writestr(entrada, cambiar(datos) if entrada == nombre else datos)
    return salida.getvalue()


@pytest.mark.parametrize(
    ("largos", "esperado"),
    [
        ([1500, 1500, 1], [2, 1]),
        ([1500, 1501], [1, 1]),
        ([4000, 10], [1, 1]),
        ([10, 4000, 10], [1, 1, 1]),
        ([], []),
    ],
)
def test_las_unidades_se_cortan_entre_bloques_hacia_los_3000_caracteres(largos: list[int], esperado: list[int]) -> None:
    assert [len(t) for t in por_caracteres([_bloque(n) for n in largos])] == esperado


def test_docx_un_documento_sin_texto_es_una_unidad_vacia() -> None:
    (unidad,) = leer_docx(_guardar(Document())).unidades
    assert (unidad.numero, unidad.bloques, unidad.requiere_ocr) == (1, [], False)


def test_docx_lee_el_texto_vigente_y_los_controles_de_contenido() -> None:
    cuerpo = (
        f"<w:body {W}>"
        '<w:p><w:r><w:t xml:space="preserve">SINT uno </w:t></w:r><w:del w:id="1"><w:r><w:delText>borrado</w:delText>'
        '</w:r></w:del><w:ins w:id="2"><w:r><w:t>nuevo</w:t></w:r></w:ins><w:moveFrom w:id="3"><w:r><w:t>movido</w:t>'
        "</w:r></w:moveFrom><w:hyperlink><w:r><w:tab/><w:t>enlace</w:t><w:noBreakHyphen/><w:t>x</w:t></w:r>"
        "</w:hyperlink></w:p>"
        "<w:sdt><w:sdtContent><w:p><w:r><w:t>SINT en control</w:t></w:r></w:p>"
        "<w:tbl><w:sdt><w:sdtContent><w:tr><w:tc><w:p><w:r><w:t>a</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r>"
        "<w:t>anidada</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:tc><w:tc><w:p/></w:tc></w:tr></w:sdtContent></w:sdt>"
        "<w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl></w:sdtContent></w:sdt></w:body>"
    )
    contenido = _con_entrada(
        _guardar(Document()),
        "word/document.xml",
        lambda xml: xml[: xml.index(b"<w:body")] + cuerpo.encode() + b"</w:document>",
    )

    assert _textos(leer_docx(contenido)) == [
        ("párrafo 1", "SINT uno nuevo enlace-x"),
        ("párrafo 2", "SINT en control"),
        ("tabla 1, fila 1", "a anidada | "),
    ]


def test_docx_un_titulo_en_espanol_es_un_encabezado() -> None:
    documento: Any = Document()
    documento.add_heading("SINT titulo", level=2)
    contenido = _con_entrada(_guardar(documento), "word/document.xml", lambda x: x.replace(b'"Heading2"', b'"Ttulo2"'))
    assert leer_docx(contenido).unidades[0].bloques[0].tipo is TipoBloque.encabezado


@pytest.mark.parametrize(
    "contenido",
    [
        b"PK\x03\x04roto",
        _con_entrada(docx_sint(), "word/document.xml", lambda x: x[:200]),
        _con_entrada(
            docx_sint(),
            "word/document.xml",
            lambda x: x.replace(b"?>", b'?><!DOCTYPE w:document [<!ENTITY a "aaaa">]>', 1),
        ),
        _con_entrada(docx_sint(), "word/footnotes.xml", lambda x: b"<roto"),
    ],
    ids=["no-es-zip", "xml-roto", "dtd", "notas-rotas"],
)
def test_docx_hostil_o_roto_es_ilegible(contenido: bytes) -> None:
    with pytest.raises(LecturaFallida) as fallo:
        leer_docx(contenido)
    assert fallo.value.causa == "lectura:docx_ilegible"


def test_un_dtd_en_una_imagen_svg_no_hace_ilegible_el_documento() -> None:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        archivo.writestr("word/media/a.svg", "<!DOCTYPE svg><svg/>")
    comprobar_ooxml(salida.getvalue(), "lectura:docx_ilegible")


def test_un_dtd_en_utf16_tambien_se_rechaza() -> None:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        archivo.writestr("a.xml", "<!DOCTYPE a><a/>".encode("utf-16"))
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(salida.getvalue(), "lectura:docx_ilegible")


@pytest.mark.parametrize(("limite", "valor"), [("DESCOMPRIMIDO_MAX", 1000), ("ENTRADAS_MAX", 2)])
def test_una_bomba_de_descompresion_es_ilegible(monkeypatch: pytest.MonkeyPatch, limite: str, valor: int) -> None:
    monkeypatch.setattr(comun, limite, valor)
    with pytest.raises(LecturaFallida):
        leer_docx(docx_sint())


def test_una_entrada_con_otra_compresion_es_ilegible() -> None:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_BZIP2) as archivo:
        archivo.writestr("a.xml", "<a/>")
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(salida.getvalue(), "lectura:xlsx_ilegible")


@pytest.mark.parametrize(("limite", "valor"), [("BLOQUES_MAX", 2), ("TEXTO_BLOQUE_MAX", 10), ("TEXTO_TOTAL_MAX", 50)])
def test_los_topes_de_bloques_y_texto(monkeypatch: pytest.MonkeyPatch, limite: str, valor: int) -> None:
    monkeypatch.setattr(comun, limite, valor)
    for lector, contenido in ((leer_docx, docx_sint()), (leer_xlsx, xlsx_sint())):
        with pytest.raises(LecturaFallida):
            lector(contenido)
    with pytest.raises(LecturaFallida):
        leer_html_proceso(b"<html><body>" + b"<p>SINT parrafo de relleno</p>" * 5)


def _libro(llenar: Any) -> bytes:
    libro: Any = Workbook()
    llenar(libro)
    return _guardar(libro)


def test_xlsx_una_hoja_larga_se_parte_en_tramos_de_200_filas() -> None:
    def llenar(libro: Any) -> None:
        for n in range(450):
            libro.active.append([n, "SINT"])
        libro.create_sheet("vacia")
        oculta = libro.create_sheet("oculta")
        oculta.sheet_state = "hidden"
        oculta["A1"] = "SINT oculto"

    lectura = leer_xlsx(_libro(llenar))

    assert [len(u.bloques) for u in lectura.unidades] == [400, 400, 100, 1]
    assert [u.numero for u in lectura.unidades] == [1, 2, 3, 4]
    assert lectura.unidades[1].bloques[0].localizador == "Sheet!A201"
    assert lectura.unidades[3].bloques[0].localizador == "oculta!A1"


def test_xlsx_valores_sin_formato_regional() -> None:
    def llenar(libro: Any) -> None:
        hoja = libro.active
        for n, valor in enumerate(
            [True, datetime(2026, 1, 5), datetime(2026, 1, 5, 8, 30), 7.0, 0.1, "#REF!", "  "],  # noqa: DTZ001
            start=1,
        ):
            hoja.cell(n, 1, valor)
        hoja["B1"] = "=A4*2"

    textos = dict(_textos(leer_xlsx(_libro(llenar))))

    assert textos == {
        "Sheet!A1": "TRUE",
        "Sheet!B1": "=A4*2",
        "Sheet!A2": "2026-01-05",
        "Sheet!A3": "2026-01-05T08:30:00",
        "Sheet!A4": "7",
        "Sheet!A5": "0.1",
        "Sheet!A6": "#REF!",
    }


def test_xlsx_no_rellena_hasta_la_dimension_que_declara_el_archivo() -> None:
    contenido = _con_entrada(
        xlsx_sint(),
        "xl/worksheets/sheet2.xml",
        lambda x: x.replace(b'ref="A1:A2"', b'ref="A1:XFD1048576"').replace(
            b"</sheetData>", b'<row r="999999999"><c r="XFD999999999"><v>1</v></c></row></sheetData>'
        ),
    )
    textos = dict(_textos(leer_xlsx(contenido)))
    assert textos["Condiciones!XFD999999999"] == "1"


@pytest.mark.parametrize(
    "contenido",
    [b"PK\x03\x04roto", _con_entrada(xlsx_sint(), "xl/worksheets/sheet1.xml", lambda x: x[:300])],
    ids=["no-es-zip", "hoja-rota"],
)
def test_xlsx_roto_es_ilegible(contenido: bytes) -> None:
    with pytest.raises(LecturaFallida) as fallo:
        leer_xlsx(contenido)
    assert fallo.value.causa == "lectura:xlsx_ilegible"


def test_xlsx_demasiadas_celdas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_xlsx, "CELDAS_MAX", 2)
    with pytest.raises(LecturaFallida):
        leer_xlsx(xlsx_sint())


@pytest.mark.parametrize(
    ("hoja", "esperado"),
    [("Hoja1", "Hoja1!B3"), ("Hoja 1", "'Hoja 1'!B3"), ("L'eau", "'L''eau'!B3"), ("a-b", "'a-b'!B3")],
)
def test_localizador_de_celda(hoja: str, esperado: str) -> None:
    assert localizador_de_celda(hoja, "B3") == esperado


def test_localizador_de_celda_no_pasa_de_255() -> None:
    localizador = localizador_de_celda("h" * 400, "B3")
    assert len(localizador) == 255
    assert localizador.endswith("!B3")


@pytest.mark.parametrize(
    ("texto", "numeral"),
    [
        ("3.2 texto", "3.2"),
        ("3. texto", "3"),
        ("10.4.1) texto", "10.4.1"),
        ("3.2", None),
        ("3,2 texto", None),
        ("v3 texto", None),
        ("texto 3", None),
    ],
)
def test_numeral_de_una_pregunta(texto: str, numeral: str | None) -> None:
    assert numeral_de(texto) == numeral


def test_html_maquetacion_listas_anidadas_y_secciones() -> None:
    pagina = (
        b"<html><body><table><tr><td>"
        b"<h3>SINT <b>seccion</b></h3>"
        b"<ul><li>1. SINT madre<ul><li>1.1 SINT hija<ul><li>1.1.1 SINT nieta</li></ul></li></ul></li><li>SINT suelto</li></ul>"
        b"<table><tr><th>SINT a</th><th></th><th>SINT b</th></tr><tr><td></td></tr></table>"
        b"</td></tr></table><h2> </h2><h5>SINT menor</h5>SINT <span>en</span> linea<!-- c --></body></html>"
    )
    bloques = [b for u in leer_html_proceso(pagina).unidades for b in u.bloques]

    assert [(b.tipo.value, b.localizador, b.texto, b.seccion) for b in bloques] == [
        ("encabezado", "SINT seccion", "SINT seccion", None),
        ("pregunta", "pregunta 1", "1. SINT madre", "SINT seccion"),
        ("pregunta", "pregunta 1.1", "1.1 SINT hija", "SINT seccion"),
        ("pregunta", "pregunta 1.1.1", "1.1.1 SINT nieta", "SINT seccion"),
        ("texto", "SINT seccion", "SINT suelto", None),
        ("texto", "SINT seccion", "SINT a |  | SINT b", None),
        ("texto", "SINT seccion", "SINT menor", None),
        ("texto", "SINT seccion", "SINT en linea", None),
    ]


def test_html_una_seccion_larga_se_parte() -> None:
    pagina = b"<html><body><h1>SINT</h1>" + (b"<p>" + b"a" * 2000 + b"</p>") * 3
    assert len(leer_html_proceso(pagina).unidades) == 3


@pytest.mark.parametrize(
    "contenido",
    [
        "<html><body><p>SINT año</p>".encode(),
        "<html><body><p>SINT año</p>".encode("cp1252"),
        "<html><body><p>SINT año</p>".encode("utf-8-sig"),
        "<html><body><p>SINT año</p>".encode("utf-16"),
        "<html><head><meta charset='windows-1252'></head><body><p>SINT año</p>".encode("cp1252"),
    ],
    ids=["utf-8", "windows-1252", "bom", "utf-16", "meta"],
)
def test_html_codificaciones(contenido: bytes) -> None:
    assert _textos(leer_html_proceso(contenido)) == [("inicio", "SINT año")]


@pytest.mark.parametrize(
    "contenido",
    [b"<html><body>" + b"<div>" * 100_000, b"<html><body><table>" + b"<tr><td><table>" * 20_000],
    ids=["divs", "tablas"],
)
def test_html_demasiado_anidado_es_ilegible(contenido: bytes) -> None:
    with pytest.raises(LecturaFallida) as fallo:
        leer_html_proceso(contenido)
    assert fallo.value.causa == "lectura:html_ilegible"


def test_html_demasiado_grande_es_ilegible(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_html, "TAMANO_MAX", 10)
    with pytest.raises(LecturaFallida):
        leer_html_proceso(b"<html><body>SINT</body></html>")


def test_html_un_fallo_del_analizador_es_ilegible(monkeypatch: pytest.MonkeyPatch) -> None:
    def _rota(contenido: bytes) -> None:
        raise ValueError

    monkeypatch.setattr(lector_html, "_arbol", _rota)
    with pytest.raises(LecturaFallida):
        leer_html_proceso(b"<html>")


# --- Celda combinada en vertical y fórmula con valor vacío ----------------------------------------------------------


def _docx_con_cuerpo(cuerpo: str) -> bytes:
    xml = f"<w:body {W}>{cuerpo}</w:body>".encode()
    return _con_entrada(
        _guardar(Document()), "word/document.xml", lambda x: x[: x.index(b"<w:body")] + xml + b"</w:document>"
    )


def _celda(texto: str, propiedades: str = "") -> str:
    return f"<w:tc><w:tcPr>{propiedades}</w:tcPr><w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:tc>"


def test_docx_la_celda_combinada_en_vertical_sale_en_cada_fila() -> None:
    inicio, sigue = '<w:vMerge w:val="restart"/>', "<w:vMerge/>"
    cuerpo = (
        f"<w:tbl><w:tr>{_celda('a')}{_celda('SINT grupo', inicio)}</w:tr>"
        f'<w:tr><w:trPr><w:gridBefore w:val="1"/></w:trPr>{_celda("", sigue)}</w:tr>'
        f"<w:tr>{_celda('b')}{_celda('', sigue)}</w:tr><w:tr>{_celda('c')}{_celda('d')}</w:tr></w:tbl>"
    )

    assert _textos(leer_docx(_docx_con_cuerpo(cuerpo))) == [
        ("tabla 1, fila 1", "a | SINT grupo"),
        ("tabla 1, fila 2", "SINT grupo"),
        ("tabla 1, fila 3", "b | SINT grupo"),
        ("tabla 1, fila 4", "c | d"),
    ]


def test_docx_una_vertical_sin_inicio_toma_como_origen_su_primer_texto() -> None:
    sigue = "<w:vMerge/>"
    cuerpo = (
        f"<w:tbl><w:tr>{_celda('a')}{_celda('SINT grupo', sigue)}</w:tr>"
        f"<w:tr>{_celda('b')}{_celda('', sigue)}</w:tr></w:tbl>"
    )

    assert _textos(leer_docx(_docx_con_cuerpo(cuerpo))) == [
        ("tabla 1, fila 1", "a | SINT grupo"),
        ("tabla 1, fila 2", "b | SINT grupo"),
    ]


def test_xlsx_distingue_el_valor_vacio_del_ausente() -> None:
    celdas = (
        b'<row r="9"><c r="A9" t="str"><f>""</f><v></v></c><c r="B9" t="str"><f>""</f><v/></c>'
        b'<c r="C9" t="str"><f>""</f></c><c r="D9"><f>1+1</f><v></v></c></row></sheetData>'
    )
    contenido = _con_entrada(xlsx_sint(), "xl/worksheets/sheet1.xml", lambda x: x.replace(b"</sheetData>", celdas))

    textos = dict(_textos(leer_xlsx(contenido)))

    assert {c for c in textos if c.endswith("9") and c.startswith("Cotizaciones")} == {
        "Cotizaciones!C9",
        "Cotizaciones!D9",
    }


# --- DTD en cualquier parte -----------------------------------------------------------------------------------------


def _ooxml(nombre: str, datos: bytes) -> bytes:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        archivo.writestr(nombre, datos)
    return salida.getvalue()


_DTD = '<!DOCTYPE worksheet [<!ENTITY a "aaaa">]><worksheet>&a;</worksheet>'


@pytest.mark.parametrize(
    ("nombre", "datos"),
    [
        ("xl/worksheets/sheet1.dat", _DTD.encode()),
        ("xl/worksheets/sheet1.png", _DTD.encode()),
        ("xl/worksheets/sheet1", _DTD.encode("utf-16")),
        ("xl/worksheets/sheet1.bin", _DTD.encode("utf-16-be")),
        ("xl/worksheets/sheet1.svg", _DTD.encode()),
        ("a.svg", b'<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg>&a;</svg>'),
        ("a.svg", b"<!DOCTYPE svg><!DOCTYPE a><svg/>"),
        ("a.dat", b" " * 70_000 + b"<!DOCTYPE svg><svg/>"),
        ("a.xml", b'<?xml version="1.0" encoding="UTF-7"?>+ADw-!DOCTYPE a+AD4-<a/>'),
        ("a.xml", '<?xml version="1.0"?><!DOCTYPE a><a/>'.encode("cp037")),
        ("a.xml", b"<?xml " + b" " * 70_000 + b'encoding="UTF-7"?><a/>'),
    ],
    ids=[
        "dat",
        "extension-binaria",
        "utf16",
        "utf16-sin-bom",
        "svg-que-no-lo-es",
        "svg-con-entidades",
        "dos-dtd",
        "dtd-tras-el-primer-trozo",
        "utf7",
        "ebcdic",
        "declaracion-sin-fin",
    ],
)
def test_un_dtd_se_rechaza_sea_cual_sea_el_nombre_de_la_parte(nombre: str, datos: bytes) -> None:
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(_ooxml(nombre, datos), "lectura:xlsx_ilegible")


@pytest.mark.parametrize(
    "datos",
    [
        b"\x89PNG\r\n\x1a\n<!DOCTYPE html>",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1<!DOCTYPE html>",
        b'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "svg11.dtd"><svg/>',
    ],
    ids=["png", "ole", "svg"],
)
def test_una_parte_binaria_o_un_svg_sin_declaraciones_se_admiten(datos: bytes) -> None:
    comprobar_ooxml(_ooxml("word/media/a", datos), "lectura:docx_ilegible")


# --- Topes ----------------------------------------------------------------------------------------------------------


def test_los_valores_de_los_topes() -> None:
    assert (comun.UNIDAD_CARACTERES, comun.LONGITUD_LOCALIZADOR) == (3000, 255)
    assert (comun.BLOQUES_MAX, comun.TEXTO_BLOQUE_MAX, comun.TEXTO_TOTAL_MAX) == (100_000, 1_000_000, 20_000_000)
    assert (comun.DESCOMPRIMIDO_MAX, comun.ENTRADAS_MAX) == (209_715_200, 5000)
    assert (lector_xlsx.FILAS_POR_UNIDAD, lector_xlsx.CELDAS_MAX, lector_xlsx.HOJAS_MAX) == (200, 2_000_000, 200)
    assert (lector_html.TAMANO_MAX, lector_html.PROFUNDIDAD_MAX) == (20_971_520, 500)
    assert (lector_html.ELEMENTOS_MAX, lector_html.ATRIBUTOS_MAX) == (200_000, 1_000_000)
    assert lector_html.LONGITUD_SECCION == 200


def test_xlsx_los_tramos_cuentan_filas_con_contenido_y_no_numeros_de_fila() -> None:
    def llenar(libro: Any) -> None:
        for n in range(201):
            libro.active.cell(1 + 10 * n, 1, "SINT")

    lectura = leer_xlsx(_libro(llenar))

    assert [len(u.bloques) for u in lectura.unidades] == [200, 1]
    assert lectura.unidades[1].bloques[0].localizador == "Sheet!A2001"


def _dos_hojas(libro: Any) -> None:
    libro.active.append(["SINT", "SINT", "SINT"])
    libro.create_sheet("b").append(["SINT", "SINT", "SINT"])


@pytest.mark.parametrize(("limite", "admite"), [(6, True), (5, False)])
def test_xlsx_las_celdas_se_cuentan_por_libro(monkeypatch: pytest.MonkeyPatch, limite: int, admite: bool) -> None:
    monkeypatch.setattr(lector_xlsx, "CELDAS_MAX", limite)
    contenido = _libro(_dos_hojas)
    if admite:
        assert len(leer_xlsx(contenido).unidades) == 2
    else:
        with pytest.raises(LecturaFallida):
            leer_xlsx(contenido)


def test_xlsx_demasiadas_hojas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_xlsx, "HOJAS_MAX", 1)
    monkeypatch.setattr(lector_xlsx, "load_workbook", lambda *_, **__: pytest.fail("no debe abrir el libro"))
    with pytest.raises(LecturaFallida):
        leer_xlsx(_libro(_dos_hojas))


def test_xlsx_dos_hojas_sobre_la_misma_parte(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_xlsx, "load_workbook", lambda *_, **__: pytest.fail("no debe abrir el libro"))
    contenido = _con_entrada(
        _libro(_dos_hojas), "xl/_rels/workbook.xml.rels", lambda x: x.replace(b"sheet2.xml", b"sheet1.xml")
    )
    with pytest.raises(LecturaFallida):
        leer_xlsx(contenido)


@pytest.mark.parametrize(
    ("limite", "valor", "pagina"),
    [
        ("ELEMENTOS_MAX", 50, b"<p>" + b"<b>" * 10 + b"<p>x" * 10),
        ("ELEMENTOS_MAX", 50, b"<b><i><p></b></i>" * 40),
        ("ATRIBUTOS_MAX", 50, b"<p><b a b c d e f g h i j>" + b"<p>x" * 10),
    ],
    ids=["formato-recreado", "adopcion", "atributos-recreados"],
)
def test_html_demasiados_elementos(monkeypatch: pytest.MonkeyPatch, limite: str, valor: int, pagina: bytes) -> None:
    monkeypatch.setattr(lector_html, limite, valor)
    with pytest.raises(LecturaFallida) as fallo:
        leer_html_proceso(pagina)
    assert fallo.value.causa == "lectura:html_ilegible"


def test_html_las_etiquetas_sin_cerrar_no_agotan_la_memoria() -> None:
    pagina = b"<p>" + b"".join(b"<b a=%d>" % n for n in range(400)) + b"<p>x" * 2000
    with pytest.raises(LecturaFallida):
        leer_html_proceso(pagina)


def test_html_la_seccion_se_recorta_como_el_localizador() -> None:
    titulo = b"SINT " + b"a" * 300
    pagina = b"<h2>" + titulo + b"</h2><ul><li>1. SINT pregunta</li></ul>"

    encabezado, pregunta = leer_html_proceso(pagina).unidades[0].bloques

    assert encabezado.texto == titulo.decode()
    assert pregunta.seccion == encabezado.localizador == titulo.decode()[:200]


# --- Registros del ZIP antes de abrirlo -----------------------------------------------------------------------------


def test_ooxml_cuenta_las_entradas_antes_de_cargar_el_directorio(monkeypatch: pytest.MonkeyPatch) -> None:
    contenido = docx_sint()
    monkeypatch.setattr(comun, "ENTRADAS_MAX", 2)
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_, **__: pytest.fail("no debe abrir el ZIP"))
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(contenido, "lectura:docx_ilegible")


def test_ooxml_no_abre_mas_entradas_de_las_contadas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comun, "contar_registros", lambda *_: 1)
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(docx_sint(), "lectura:docx_ilegible")


# --- Preguntas en filas con estructura y encabezados ----------------------------------------------------------------


@pytest.mark.parametrize(
    "dentro",
    [
        "<ul><li>SINT opcion</li></ul>",
        "<table><tr><td>SINT opcion</td></tr></table>",
    ],
    ids=["lista", "tabla"],
)
def test_html_una_fila_con_estructura_sigue_siendo_pregunta(dentro: str) -> None:
    pagina = f"<h2>SINT s</h2><table><tr><td>3.1</td><td>SINT pregunta{dentro}</td></tr></table>".encode()

    bloques = [b for u in leer_html_proceso(pagina).unidades for b in u.bloques]

    assert [(b.tipo.value, b.localizador, b.texto, b.seccion) for b in bloques][:2] == [
        ("encabezado", "SINT s", "SINT s", None),
        ("pregunta", "pregunta 3.1", "3.1 | SINT pregunta", "SINT s"),
    ]
    assert [b.texto for b in bloques[2:]] == ["SINT opcion"]


def test_html_un_h4_abre_seccion_y_un_h5_no() -> None:
    lectura = leer_html_proceso(b"<p>SINT a</p><h4>SINT b</h4><p>SINT c</p><h5>SINT d</h5>")

    assert [[(b.tipo.value, b.localizador) for b in u.bloques] for u in lectura.unidades] == [
        [("texto", "inicio")],
        [("encabezado", "SINT b"), ("texto", "SINT b"), ("texto", "SINT b")],
    ]


def test_docx_una_referencia_sin_parte_de_notas_no_impide_leerlo() -> None:
    cuerpo = '<w:p><w:r><w:t>SINT uno</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r></w:p>'
    assert _textos(leer_docx(_docx_con_cuerpo(cuerpo))) == [("párrafo 1", "SINT uno")]


# --- Segunda ronda: celdas de DOCX -----------------------------------------------------------------------------------


@pytest.mark.parametrize("atributo", ["", 'w:val=""', 'w:val="dos"', 'w:val="0"', 'w:val="-3"'])
def test_docx_un_grid_span_o_grid_before_invalido_toma_el_valor_por_defecto(atributo: str) -> None:
    cuerpo = (
        f"<w:tbl><w:tr>{_celda('a', '<w:vMerge w:val="restart"/>')}{_celda('b')}</w:tr>"
        f"<w:tr><w:trPr><w:gridBefore {atributo}/></w:trPr>{_celda('', f'<w:gridSpan {atributo}/><w:vMerge/>')}"
        f"{_celda('c')}</w:tr></w:tbl>"
    )

    assert _textos(leer_docx(_docx_con_cuerpo(cuerpo)))[1] == ("tabla 1, fila 2", "a | c")


@pytest.mark.parametrize(("limite", "admite"), [(13, True), (12, False)])
def test_docx_la_fila_se_acota_antes_de_unirla(monkeypatch: pytest.MonkeyPatch, limite: int, admite: bool) -> None:
    monkeypatch.setattr(comun, "TEXTO_BLOQUE_MAX", limite)
    monkeypatch.setattr(lector_docx, "acotar", lambda bloques, _: list(bloques))
    contenido = _docx_con_cuerpo(f"<w:tbl><w:tr>{_celda('SINTa')}{_celda('SINTb')}</w:tr></w:tbl>")
    if admite:
        assert _textos(leer_docx(contenido)) == [("tabla 1, fila 1", "SINTa | SINTb")]
    else:
        with pytest.raises(LecturaFallida):
            leer_docx(contenido)


def test_docx_una_celda_de_continuacion_con_texto_propio_lo_conserva() -> None:
    cuerpo = (
        f"<w:tbl><w:tr>{_celda('a', '<w:vMerge w:val="restart"/>')}</w:tr>"
        f"<w:tr>{_celda('SINT propio', '<w:vMerge/>')}</w:tr><w:tr>{_celda('', '<w:vMerge/>')}</w:tr></w:tbl>"
    )

    assert [t for _, t in _textos(leer_docx(_docx_con_cuerpo(cuerpo)))] == ["a", "SINT propio", "a"]


# --- Segunda ronda: DTD solo en las partes que se analizan -----------------------------------------------------------

_CON_ENTIDADES = b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "s.dtd" [<!ENTITY a "a">]><svg>&a;</svg>'
_RELACIONES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
_HOJA_PRINCIPAL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"


def _paquete(parte: str, tipos: list[str], relaciones: list[tuple[str, str]], extra: str = "") -> bytes:
    """Un ZIP con `parte` (con DTD), sus tipos de contenido y sus relaciones `(origen, tipo)`."""
    declarados = "".join(f'<Override PartName="/{parte}" ContentType="{t}"/>' for t in tipos)
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        archivo.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{declarados}{extra}</Types>',
        )
        for numero, (origen, tipo) in enumerate(relaciones):
            carpeta, _, nombre = origen.rpartition("/")
            archivo.writestr(
                f"{carpeta}/_rels/{nombre}.rels" if numero == 0 else f"{carpeta}/_rels/{nombre}{numero}.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="r1" Type="{_RELACIONES}{tipo}" Target="/{parte}"/></Relationships>',
            )
        archivo.writestr(parte, _CON_ENTIDADES)
    return salida.getvalue()


@pytest.mark.parametrize(
    ("parte", "tipo", "relacion"),
    [
        ("word/media/a.svg", "image/svg+xml", "image"),
        ("word/media/a.xml", "image/svg+xml", "image"),
        ("word/afchunk.htm", "text/html", "aFChunk"),
        ("word/afchunk.dat", "application/xhtml+xml", "aFChunk"),
    ],
)
def test_un_dtd_en_una_parte_que_no_se_analiza_se_admite(parte: str, tipo: str, relacion: str) -> None:
    comprobar_ooxml(_paquete(parte, [tipo], [("word/document.xml", relacion)]), "lectura:docx_ilegible")


@pytest.mark.parametrize(
    ("parte", "tipos", "relaciones", "extra"),
    [
        ("word/a.svg", ["image/svg+xml"], [], ""),
        ("word/a.svg", [], [("word/document.xml", "image")], ""),
        ("word/a.svg", ["application/xml"], [("word/document.xml", "image")], ""),
        ("word/a.svg", ["image/svg+xml", "application/xml"], [("word/document.xml", "image")], ""),
        ("word/a.svg", ["image/svg+xml"], [("word/document.xml", "styles")], ""),
        ("word/a.svg", ["image/svg+xml"], [("word/header1.xml", "image"), ("word/document.xml", "footnotes")], ""),
        ("xl/styles.xml", ["image/svg+xml"], [("xl/drawings/drawing1.xml", "image")], ""),
        (
            "xl/a.svg",
            ["image/svg+xml"],
            [("xl/libro.xml", "image")],
            f'<Override PartName="/xl/libro.xml" ContentType="{_HOJA_PRINCIPAL}"/>',
        ),
        ("xl/a.svg", ["image/svg+xml"], [("xl/workbook.xml", "image")], ""),
    ],
    ids=[
        "sin-relacion",
        "sin-tipo",
        "tipo-xml",
        "dos-tipos",
        "relacion-de-estilos",
        "tambien-notas",
        "nombre-fijo",
        "desde-el-libro",
        "desde-xl-workbook",
    ],
)
def test_renombrar_o_redeclarar_una_parte_no_esquiva_el_control(
    parte: str, tipos: list[str], relaciones: list[tuple[str, str]], extra: str
) -> None:
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(_paquete(parte, tipos, relaciones, extra), "lectura:docx_ilegible")


@pytest.mark.parametrize("antes", [65_536 - 4, 65_536 - 8, 65_536 - 1])
def test_un_doctype_partido_entre_dos_trozos_se_rechaza(antes: int) -> None:
    with pytest.raises(LecturaFallida):
        comprobar_ooxml(_ooxml("a.xml", b" " * antes + b"<!DOCTYPE a><a/>"), "lectura:docx_ilegible")


@pytest.mark.parametrize(("sobran", "admite"), [(0, True), (-1, False)])
def test_entradas_max_es_el_ultimo_valor_admitido(monkeypatch: pytest.MonkeyPatch, sobran: int, admite: bool) -> None:
    contenido = docx_sint()
    with zipfile.ZipFile(BytesIO(contenido)) as archivo:
        monkeypatch.setattr(comun, "ENTRADAS_MAX", len(archivo.infolist()) + sobran)
    if admite:
        comprobar_ooxml(contenido, "lectura:docx_ilegible")
    else:
        with pytest.raises(LecturaFallida):
            comprobar_ooxml(contenido, "lectura:docx_ilegible")


# --- Segunda ronda: XLSX ---------------------------------------------------------------------------------------------


def _con_filas(filas: bytes) -> bytes:
    return _con_entrada(
        xlsx_sint(), "xl/worksheets/sheet2.xml", lambda x: x.replace(b"</sheetData>", filas + b"</sheetData>")
    )


def test_xlsx_con_formato_hasta_la_ultima_fila_se_lee(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_xlsx, "CELDAS_MAX", 100)
    vacias = b"".join(b'<row r="%d" s="1" customFormat="1"/>' % n for n in range(50, 1_048_577, 1000))
    assert _textos(leer_xlsx(_con_filas(vacias))) == _textos(leer_xlsx(xlsx_sint()))


def test_xlsx_demasiados_elementos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lector_xlsx, "ELEMENTOS_MAX", 100)
    monkeypatch.setattr(lector_xlsx, "load_workbook", lambda *_, **__: pytest.fail("no debe abrir el libro"))
    with pytest.raises(LecturaFallida):
        leer_xlsx(_con_filas(b"<row/>" * 101))


@pytest.mark.parametrize("hija", [b"<c/>", b"<x/>"])
def test_xlsx_una_fila_enorme_se_corta_al_analizarla(monkeypatch: pytest.MonkeyPatch, hija: bytes) -> None:
    monkeypatch.setattr(lector_xlsx, "load_workbook", lambda *_, **__: pytest.fail("no debe abrir el libro"))
    with pytest.raises(LecturaFallida):
        leer_xlsx(_con_filas(b"<row>" + hija * 16_385 + b"</row>"))


def _compartida(cuantas: int, valor: bytes) -> bytes:
    formula = b"A1&amp;" * 20 + b"A1"
    celdas = b'<c r="A9"><f t="shared" si="0" ref="A9:A99">' + formula + b"</f>" + valor + b"</c>"
    celdas = b'<row r="9">' + celdas + b"</row>"
    for n in range(10, 10 + cuantas):
        celdas += b'<row r="%d"><c r="A%d"><f t="shared" si="0"/>%s</c></row>' % (n, n, valor)
    return _con_filas(celdas)


def test_xlsx_una_formula_compartida_se_corta_al_pasar_del_texto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comun, "TEXTO_TOTAL_MAX", 500)
    monkeypatch.setattr(lector_xlsx, "acotar", lambda *_: None)  # sin el tope posterior
    with pytest.raises(LecturaFallida):
        leer_xlsx(_compartida(10, b""))


def test_xlsx_las_formulas_compartidas_calculadas_no_gastan_texto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(comun, "TEXTO_TOTAL_MAX", 500)
    calculadas = _compartida(30, b"<v>1</v>")
    contenido = _con_entrada(
        calculadas,
        "xl/worksheets/sheet2.xml",
        lambda x: x.replace(b"</sheetData>", b'<row r="200"><c r="B200"><f>1+1</f></c></row></sheetData>'),
    )
    assert "=1+1" in [t for _, t in _textos(leer_xlsx(contenido))]


@pytest.mark.parametrize(("limite", "admite"), [(2, True), (1, False)])
def test_hojas_max_es_el_ultimo_valor_admitido(monkeypatch: pytest.MonkeyPatch, limite: int, admite: bool) -> None:
    monkeypatch.setattr(lector_xlsx, "HOJAS_MAX", limite)
    contenido = _libro(_dos_hojas)
    if admite:
        assert len(leer_xlsx(contenido).unidades) == 2
    else:
        with pytest.raises(LecturaFallida):
            leer_xlsx(contenido)


# --- Segunda ronda: HTML ---------------------------------------------------------------------------------------------


def test_html_una_fila_con_encabezado_es_maquetacion() -> None:
    pagina = (
        b"<table><tr><td>2026 SINT portal<h2>SINT seccion</h2><p>SINT uno</p></td>"
        b"<td><ul><li>1. SINT pregunta</li></ul></td></tr></table>"
    )
    bloques = [b for u in leer_html_proceso(pagina).unidades for b in u.bloques]

    assert [(b.tipo.value, b.localizador, b.texto) for b in bloques] == [
        ("texto", "inicio", "2026 SINT portal"),
        ("encabezado", "SINT seccion", "SINT seccion"),
        ("texto", "SINT seccion", "SINT uno"),
        ("pregunta", "pregunta 1", "1. SINT pregunta"),
    ]


@pytest.mark.parametrize("omitido", ["nav", "template", "noscript", "script"])
@pytest.mark.parametrize(
    "molde",
    ["<table><tr><td>3.1 SINT{}</td></tr></table>", "<ul><li>3.1 SINT{}</li></ul>"],
    ids=["fila", "li"],
)
def test_html_lo_omitido_no_sale_de_una_pregunta(omitido: str, molde: str) -> None:
    dentro = "<ul><li>SINT oculto</li></ul>" if omitido != "script" else "SINT oculto"
    pagina = molde.format(f"<{omitido}>{dentro}</{omitido}><div><{omitido}>{dentro}</{omitido}></div>").encode()

    assert _textos(leer_html_proceso(pagina)) == [("pregunta 3.1", "3.1 SINT")]


def test_html_los_comentarios_no_entran_en_el_arbol() -> None:
    arbol = lector_html._arbol(b"<!--a--><html><!--b--><body><!--c--><table><!--d--></table>x<!--e-->y</body><!--f-->")

    assert all(isinstance(e.tag, str) and e.tag != "<!--" for e in arbol.iter())
    assert len(list(arbol.iter())) < 8


@pytest.mark.parametrize(
    "pagina",
    [b"<table>" + b"x<tr></tr>" * 200, b"<table>" + b"<br>" * 200, b"<p>" + b"a&amp;" * 200],
    ids=["texto-recolocado", "elementos-recolocados", "texto-a-trozos"],
)
def test_html_el_contenido_que_obliga_a_copiar_esta_acotado(monkeypatch: pytest.MonkeyPatch, pagina: bytes) -> None:
    assert leer_html_proceso(pagina)
    monkeypatch.setattr(lector_html, "COPIAS_MAX", 5000)
    with pytest.raises(LecturaFallida):
        leer_html_proceso(pagina)
