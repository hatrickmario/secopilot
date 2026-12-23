"""Aceptación de leer DOCX, XLSX y la página HTML del proceso (EBI-47, change `leer-docx-xlsx-html`).

Caja negra sobre la API: se adjunta a un borrador o se carga en el repositorio de una empresa, se drena la cola y se
consultan el listado de documentos, los bloques y los requisitos. La extracción usa `ClienteSimulado`.

Las fábricas `tests.fabricas.docx`, `xlsx` y `html` (firmas de `design.md`) las escribe el dev; se importan dentro de
cada prueba. Lo que estas pruebas esperan de ellas, además de las firmas:
- cada fragmento de las constantes aparece en un solo bloque;
- el DOCX tiene una celda combinada en horizontal (`w:gridSpan`) y otra en vertical (`w:vMerge`), con un texto que no
  se repite en su fila, y tres notas al pie;
- el XLSX tiene dos hojas de 150 filas como mucho y una fórmula sin valor calculado;
- `FRAGMENTOS_XLSX` son pares (valor, localizador), sueltos o agrupados en un diccionario;
- la página HTML lleva `<body>` y `</body>`.

La estructura esperada se calcula del XML del propio archivo, no con python-docx ni openpyxl. Varias pruebas reescriben
ese XML (o el HTML) para fijar decisiones del design que las fábricas no tienen por qué cubrir.
"""

import importlib
import re
import zipfile
from io import BytesIO
from typing import Any
from xml.etree import ElementTree

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REQUISITO = "SINT El proponente debe aportar el certificado de existencia y representacion legal vigente."
VACIA: dict[str, Any] = {"requisitos": []}
HTML_MINIMO = b"<!DOCTYPE html><html><body><h1>SINT seccion</h1><p>SINT texto</p></body></html>"


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _fabrica(formato: str, nombre: str) -> Any:
    modulo = _importar(f"tests.fabricas.{formato}")
    if not hasattr(modulo, nombre):
        pytest.fail(f"`tests.fabricas.{formato}` debe definir `{nombre}` (leer-docx-xlsx-html, `## Public interface`)")
    return getattr(modulo, nombre)


def _docx() -> bytes:
    contenido: bytes = _fabrica("docx", "docx_sint")()
    return contenido


def _xlsx() -> bytes:
    contenido: bytes = _fabrica("xlsx", "xlsx_sint")()
    return contenido


def _html() -> bytes:
    contenido: bytes = _fabrica("html", "pagina_proceso_sint")()
    return contenido


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria que solo ejecuta `lectura`; con `indirect`, las etapas que diga el parámetro."""
    etapas = set(getattr(request, "param", ("lectura",)))
    instancia = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(etapas=etapas)
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _borrador(cliente: Any) -> str:
    consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


@pytest.fixture
def licitacion_id(cliente_admin: Any) -> str:
    return _borrador(cliente_admin)


@pytest.fixture
def ruta(licitacion_id: str) -> str:
    """La ruta de documentos de un borrador nuevo."""
    return f"{RUTA_LICITACIONES}/{licitacion_id}/documentos"


def _subir(cliente: Any, ruta: str, *archivos: tuple[str, bytes]) -> dict[str, Any]:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(ruta, files=partes)
    assert respuesta.status_code == 201, f"la subida a {ruta} devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _guardar(cliente: Any, ruta: str, nombre: str, contenido: bytes) -> str:
    cuerpo = _subir(cliente, ruta, (nombre, contenido))
    assert cuerpo["rechazados"] == [], f"{nombre} debe admitirse; rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    return str(guardado["id"])


def _drenar(contenedor: Any) -> None:
    _importar("secopilot.trabajos.worker").drenar(contenedor)


def _listado(cliente: Any, ruta: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200, f"el listado de {ruta} devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


def _documento(cliente: Any, ruta: str, documento_id: str) -> dict[str, Any]:
    (documento,) = [d for d in _listado(cliente, ruta) if str(d["id"]) == documento_id]
    return documento


def _procesado(cliente: Any, ruta: str, documento_id: str) -> dict[str, Any]:
    documento = _documento(cliente, ruta, documento_id)
    assert documento["estado"] == "procesado", f"{documento['nombre']} quedó {documento['estado']}"
    return documento


def _bloques(cliente: Any, ruta: str, documento_id: str) -> list[dict[str, Any]]:
    """Todos los bloques del documento, por unidad y orden."""
    todos: list[dict[str, Any]] = []
    while True:
        respuesta = cliente.get(f"{ruta}/{documento_id}/bloques", params={"limite": 200, "desplazamiento": len(todos)})
        assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
        pagina = respuesta.json()["elementos"]
        todos.extend(pagina)
        if len(pagina) < 200:
            break
    assert todos, "la lectura no produjo bloques"
    for bloque in todos:
        assert bloque.get("localizador"), f"bloque sin `localizador`: {bloque}"
        assert "seccion" in bloque, "`Bloque` debe traer `seccion`"
    return sorted(todos, key=lambda b: (b["pagina"], b["orden"]))


def _leer(
    cliente: Any, contenedor: Any, ruta: str, nombre: str, contenido: bytes
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    documento_id = _guardar(cliente, ruta, nombre, contenido)
    _drenar(contenedor)
    documento = _procesado(cliente, ruta, documento_id)
    return documento, _bloques(cliente, ruta, documento_id)


def _plano(texto: str) -> str:
    return " ".join(texto.split())


def _zip(entradas: dict[str, bytes]) -> bytes:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as archivo:
        for nombre, contenido in entradas.items():
            archivo.writestr(nombre, contenido)
    return salida.getvalue()


def _partes(contenido: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(BytesIO(contenido)) as archivo:
        return {nombre: archivo.read(nombre) for nombre in archivo.namelist()}


def _xml(contenido: bytes) -> Any:
    return ElementTree.fromstring(contenido)  # noqa: S314 - es el XML de la fábrica sintética


def _texto_w(elemento: Any) -> str:
    return "".join(t.text or "" for t in elemento.iter(f"{W}t"))


# --- DOCX ---------------------------------------------------------------------------------------------------------


def _estructura_docx(contenido: bytes) -> list[tuple[str, str, str, Any]]:
    """`(localizador, tipo, texto, celdas)` de cada bloque esperado: el cuerpo en su orden y después las notas."""
    partes = _partes(contenido)
    cuerpo = _xml(partes["word/document.xml"]).find(f"{W}body")
    esperados: list[tuple[str, str, str, Any]] = []
    parrafos = tablas = 0
    for hijo in cuerpo:
        if hijo.tag == f"{W}p" and _texto_w(hijo).strip():
            parrafos += 1
            estilo = hijo.find(f"{W}pPr/{W}pStyle")
            titulo = estilo is not None and re.match(r"(Heading|T[ií]?tulo|Ttulo)\s*\d", estilo.get(f"{W}val", ""))
            esperados.append((f"párrafo {parrafos}", "encabezado" if titulo else "texto", _texto_w(hijo), None))
        elif hijo.tag == f"{W}tbl":
            tablas += 1
            for numero, celdas in enumerate(_filas_docx(hijo), start=1):
                esperados.append((f"tabla {tablas}, fila {numero}", "fila_tabla", "", celdas))
    assert "word/footnotes.xml" in partes, "la fábrica DOCX debe traer notas al pie"
    notas = {n.get(f"{W}id"): _texto_w(n) for n in _xml(partes["word/footnotes.xml"]).findall(f"{W}footnote")}
    referencias = [r.get(f"{W}id") for r in cuerpo.iter(f"{W}footnoteReference")]
    assert len(referencias) == 3, "la fábrica DOCX tiene tres notas al pie"
    esperados.extend((f"nota {n}", "nota", notas[i], None) for n, i in enumerate(referencias, start=1))
    return esperados


def _filas_docx(tabla: Any) -> list[list[tuple[str, bool]]]:
    """`(texto, combinada)` de las celdas de cada fila; la que continúa en vertical lleva el texto de su origen."""
    filas: list[list[tuple[str, bool]]] = []
    origen: dict[int, str] = {}
    for fila in tabla.findall(f"{W}tr"):
        celdas: list[tuple[str, bool]] = []
        columna = 0
        for celda in fila.findall(f"{W}tc"):
            horizontal = celda.find(f"{W}tcPr/{W}gridSpan")
            vertical = celda.find(f"{W}tcPr/{W}vMerge")
            texto = _plano(_texto_w(celda))
            if vertical is not None and vertical.get(f"{W}val") != "restart":
                texto = origen[columna]
            else:
                origen[columna] = texto
            celdas.append((texto, horizontal is not None or vertical is not None))
            columna += 1 if horizontal is None else int(horizontal.get(f"{W}val"))
        filas.append(celdas)
    return filas


def _exigir_bloques_docx(contenido: bytes, bloques: list[dict[str, Any]]) -> None:
    esperados = _estructura_docx(contenido)
    assert [b["localizador"] for b in bloques] == [e[0] for e in esperados]
    for bloque, (localizador, tipo, texto, celdas) in zip(bloques, esperados, strict=True):
        assert bloque["tipo"] == tipo, f"{localizador}: tipo {bloque['tipo']}"
        assert bloque["caja"] is None, f"{localizador}: solo el PDF lleva caja"
        assert bloque["seccion"] is None
        if celdas is None:
            assert _plano(texto) in _plano(bloque["texto"]), f"{localizador}: «{bloque['texto']}»"
            continue
        partes = [_plano(p) for p in bloque["texto"].split("|")]
        assert len(partes) <= len(celdas), f"{localizador}: una celda combinada aparece repetida: {partes}"
        for texto_celda, combinada in celdas:
            if not texto_celda:
                continue
            assert texto_celda in _plano(bloque["texto"]), f"{localizador}: falta «{texto_celda}»"
            if combinada:
                assert partes.count(texto_celda) == 1, f"{localizador}: «{texto_celda}» debe salir una vez: {partes}"


def _renumerar_notas(contenido: bytes) -> bytes:
    """Los mismos textos con otros `w:id`: la primera nota que aparece pasa a tener el id mayor."""
    partes = _partes(contenido)
    documento = partes["word/document.xml"].decode()
    notas = partes["word/footnotes.xml"].decode()
    referencia = r'(<w:footnoteReference\b[^>]*?w:id=")(-?\d+)(")'
    ids = [m[1] for m in re.findall(referencia, documento)]
    nuevos = {viejo: str(100 - posicion) for posicion, viejo in enumerate(ids)}

    def cambiar(m: re.Match[str]) -> str:
        return f"{m[1]}{nuevos.get(m[2], m[2])}{m[3]}"

    partes["word/document.xml"] = re.sub(referencia, cambiar, documento).encode()
    partes["word/footnotes.xml"] = re.sub(r'(<w:footnote\b[^>]*?w:id=")(-?\d+)(")', cambiar, notas).encode()
    return _zip(partes)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:parrafos-filas-y-notas")
def test_parrafos_filas_y_notas(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _docx()
    xml = _partes(contenido)["word/document.xml"]
    assert b"w:gridSpan" in xml, "la fábrica DOCX debe combinar celdas en horizontal"
    assert b"w:vMerge" in xml, "la fábrica DOCX debe combinar celdas en vertical"
    documento, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-anexo.docx", contenido)

    assert documento["formato"] == "docx"
    _exigir_bloques_docx(contenido, bloques)
    unidades = [b["pagina"] for b in bloques]
    assert sorted(set(unidades)) == list(range(1, documento["paginas"] + 1))


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:parrafos-filas-y-notas")
def test_la_nota_se_numera_por_aparicion(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _renumerar_notas(_docx())
    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-notas.docx", contenido)

    _exigir_bloques_docx(contenido, bloques)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:parrafos-filas-y-notas")
def test_dos_tablas_con_un_parrafo_en_medio(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    partes = _partes(_docx())
    documento_xml = partes["word/document.xml"].decode()
    filas = "".join(
        f"<w:tr><w:tc><w:p><w:r><w:t>SINT concepto {n}</w:t></w:r></w:p></w:tc>"
        f"<w:tc><w:p><w:r><w:t>SINT dato {n}</w:t></w:r></w:p></w:tc></w:tr>"
        for n in (1, 2)
    )
    tabla = f"<w:tbl><w:tblPr/><w:tblGrid><w:gridCol/><w:gridCol/></w:tblGrid>{filas}</w:tbl>"
    nuevos = f"<w:p><w:r><w:t>SINT parrafo entre tablas</w:t></w:r></w:p>{tabla}"
    assert documento_xml.count("</w:tbl>") == 1, "la fábrica DOCX tiene una tabla"
    partes["word/document.xml"] = documento_xml.replace("</w:tbl>", f"</w:tbl>{nuevos}").encode()
    contenido = _zip(partes)

    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-tablas.docx", contenido)

    localizadores = [b["localizador"] for b in bloques]
    assert localizadores == [e[0] for e in _estructura_docx(contenido)], "los bloques van en el orden del documento"
    (intermedio,) = [b for b in bloques if "SINT parrafo entre tablas" in b["texto"]]
    posicion = localizadores.index(intermedio["localizador"])
    assert re.fullmatch(r"párrafo \d+", intermedio["localizador"])
    assert re.fullmatch(r"tabla 1, fila \d+", localizadores[posicion - 1])
    assert localizadores[posicion + 1 : posicion + 3] == ["tabla 2, fila 1", "tabla 2, fila 2"]
    textos = {b["localizador"]: _plano(b["texto"]) for b in bloques}
    assert textos["tabla 2, fila 2"] == "SINT concepto 2 | SINT dato 2"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:fragmentos-de-docx-con-su-localizador")
def test_fragmentos_de_docx_con_su_localizador(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    fragmentos = _fabrica("docx", "FRAGMENTOS_DOCX")
    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-anexo.docx", _docx())

    formas = {"parrafo": r"párrafo \d+", "fila": r"tabla \d+, fila \d+", "nota": r"nota \d+"}
    assert set(fragmentos) == set(formas)
    for clase, pares in fragmentos.items():
        assert len(pares) >= 3, f"3 fragmentos fijados de la clase {clase}"
        for fragmento, localizador in pares:
            assert re.fullmatch(formas[clase], localizador), f"localizador de {clase} mal escrito: {localizador}"
            donde = [b["localizador"] for b in bloques if _plano(fragmento) in _plano(b["texto"])]
            assert donde == [localizador], f"«{fragmento}» debía estar en {localizador}, está en {donde}"


# --- XLSX ---------------------------------------------------------------------------------------------------------


def _localizador_de_celda(hoja: str, coordenada: str) -> str:
    return f"{hoja}!{coordenada}" if re.fullmatch(r"\w+", hoja) else f"'{hoja}'!{coordenada}"


def _celdas(contenido: bytes) -> dict[str, tuple[int, str | None, str | None]]:
    """`{localizador: (número de hoja, fórmula sin valor, texto fijo)}` de las celdas con contenido."""
    partes = _partes(contenido)
    destinos = {r.get("Id"): r.get("Target") for r in _xml(partes["xl/_rels/workbook.xml.rels"])}
    compartidas = []
    if "xl/sharedStrings.xml" in partes:
        compartidas = ["".join(t.text or "" for t in si.iter(f"{S}t")) for si in _xml(partes["xl/sharedStrings.xml"])]
    celdas: dict[str, tuple[int, str | None, str | None]] = {}
    hojas = _xml(partes["xl/workbook.xml"]).findall(f"{S}sheets/{S}sheet")
    for numero, hoja in enumerate(hojas, start=1):
        destino = destinos[hoja.get(f"{R}id")].lstrip("/")
        for celda in _xml(partes[destino if destino.startswith("xl/") else f"xl/{destino}"]).iter(f"{S}c"):
            formula, valor, en_linea = celda.find(f"{S}f"), celda.find(f"{S}v"), celda.find(f"{S}is")
            # Una cadena vacía (`t="str"`) es un valor calculado; un `<v></v>` sin ese tipo, no.
            cadena_vacia = celda.get("t") == "str" and valor is not None and not valor.text
            con_valor = valor is not None and bool(valor.text)
            sin_valor = None
            texto = None
            if cadena_vacia:
                continue
            if formula is not None and not con_valor:
                sin_valor = f"={formula.text}"
            elif en_linea is not None:
                texto = "".join(t.text or "" for t in en_linea.iter(f"{S}t"))
            elif con_valor and celda.get("t") == "s":
                texto = compartidas[int(valor.text)]
            elif not con_valor:
                continue
            celdas[_localizador_de_celda(hoja.get("name"), celda.get("r"))] = (numero, sin_valor, texto)
    return celdas


def _exigir_celdas(contenido: bytes, bloques: list[dict[str, Any]]) -> None:
    celdas = _celdas(contenido)
    assert sorted(b["localizador"] for b in bloques) == sorted(celdas)
    for bloque in bloques:
        hoja, formula, texto = celdas[bloque["localizador"]]
        assert bloque["pagina"] == hoja, f"{bloque['localizador']}: cada hoja es una unidad"
        assert bloque["caja"] is None
        assert bloque["seccion"] is None
        assert bloque["tipo"] == ("formula_sin_valor" if formula else "celda"), bloque["localizador"]
        if formula or texto:
            assert _plano(bloque["texto"]) == _plano(formula or texto or ""), bloque["localizador"]


def _fragmentos_xlsx() -> list[tuple[str, str]]:
    fragmentos = _fabrica("xlsx", "FRAGMENTOS_XLSX")
    if isinstance(fragmentos, dict):
        return [par for pares in fragmentos.values() for par in pares]
    return list(fragmentos)


def _exigir_libro_sintetico(contenido: bytes) -> None:
    celdas = _celdas(contenido)
    assert {hoja for hoja, _, _ in celdas.values()} == {1, 2}, "la fábrica XLSX tiene dos hojas"
    filas = [int(re.sub(r"\D", "", loc.rsplit("!", 1)[1])) for loc in celdas]
    assert max(filas) < 150, "cada hoja de la fábrica cabe en una unidad"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:celdas-con-hoja-y-coordenada")
def test_celdas_con_hoja_y_coordenada(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _xlsx()
    _exigir_libro_sintetico(contenido)
    documento, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-cuadro.xlsx", contenido)

    assert documento["formato"] == "xlsx"
    assert documento["paginas"] == 2
    _exigir_celdas(contenido, bloques)
    fragmentos = _fragmentos_xlsx()
    assert len(fragmentos) >= 3
    por_localizador = {b["localizador"]: b["texto"] for b in bloques}
    for valor, localizador in fragmentos:
        assert localizador in por_localizador, f"no hay bloque en {localizador}"
        assert str(valor) in por_localizador[localizador], f"{localizador}: «{por_localizador[localizador]}»"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:celdas-con-hoja-y-coordenada")
def test_hoja_con_espacios_y_formato_de_los_numeros(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _xlsx()
    _exigir_libro_sintetico(contenido)
    partes = _partes(contenido)
    libro = partes["xl/workbook.xml"].decode()
    nombres = [h.get("name") for h in _xml(partes["xl/workbook.xml"]).findall(f"{S}sheets/{S}sheet")]
    partes["xl/workbook.xml"] = libro.replace(f'name="{nombres[1]}"', 'name="SINT hoja 2"').encode()
    primera = partes["xl/worksheets/sheet1.xml"].decode()
    fila = '<row r="150"><c r="A150"><v>3.0</v></c><c r="B150"><v>2.5</v></c></row>'
    primera = re.sub(r"<dimension [^>]*/>", '<dimension ref="A1:Z150"/>', primera)
    partes["xl/worksheets/sheet1.xml"] = primera.replace("</sheetData>", f"{fila}</sheetData>").encode()
    variante = _zip(partes)

    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-variante.xlsx", variante)

    _exigir_celdas(variante, bloques)
    assert any(b["localizador"].startswith("'SINT hoja 2'!") for b in bloques)
    textos = {b["localizador"]: b["texto"] for b in bloques}
    assert textos[_localizador_de_celda(nombres[0], "A150")] == "3"
    assert textos[_localizador_de_celda(nombres[0], "B150")] == "2.5"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:formula-sin-valor-calculado")
def test_formula_sin_valor_calculado(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _xlsx()
    formulas = {loc: formula for loc, (_, formula, _) in _celdas(contenido).items() if formula}
    assert formulas, "la fábrica XLSX debe tener una fórmula sin valor calculado"
    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-cuadro.xlsx", contenido)

    obtenidas = {b["localizador"]: b["texto"] for b in bloques if b["tipo"] == "formula_sin_valor"}
    assert obtenidas == formulas


def _con_celdas_al_final(contenido: bytes, celdas: str) -> bytes:
    """Añade una fila 150 con esas celdas a la primera hoja."""
    partes = _partes(contenido)
    primera = re.sub(r"<dimension [^>]*/>", '<dimension ref="A1:Z150"/>', partes["xl/worksheets/sheet1.xml"].decode())
    partes["xl/worksheets/sheet1.xml"] = primera.replace(
        "</sheetData>", f'<row r="150">{celdas}</row></sheetData>'
    ).encode()
    return _zip(partes)


def _primera_hoja(contenido: bytes) -> str:
    primera = _xml(_partes(contenido)["xl/workbook.xml"]).find(f"{S}sheets/{S}sheet")
    return str(primera.get("name"))


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:formula-sin-valor-calculado")
def test_formula_con_valor_calculado_es_una_celda(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _con_celdas_al_final(
        _xlsx(),
        '<c r="A150"><f>40+2</f><v>42</v></c><c r="B150" t="str"><f>"SINT "&amp;"total"</f><v>SINT total</v></c>',
    )

    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-calculado.xlsx", contenido)

    _exigir_celdas(contenido, bloques)
    hoja = _primera_hoja(contenido)
    por_localizador = {b["localizador"]: (b["tipo"], b["texto"]) for b in bloques}
    assert por_localizador[_localizador_de_celda(hoja, "A150")] == ("celda", "42")
    assert por_localizador[_localizador_de_celda(hoja, "B150")] == ("celda", "SINT total")


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:formula-sin-valor-calculado")
def test_formula_cuyo_valor_es_la_cadena_vacia(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    contenido = _con_celdas_al_final(_xlsx(), '<c r="A150" t="str"><f>""</f><v></v></c>')

    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-vacia.xlsx", contenido)

    vacia = _localizador_de_celda(_primera_hoja(contenido), "A150")
    assert [b["tipo"] for b in bloques if b["localizador"] == vacia] == []
    _exigir_celdas(contenido, bloques)


# --- HTML ---------------------------------------------------------------------------------------------------------


def _inyectar(pagina: bytes, al_principio: bytes = b"", al_final: bytes = b"") -> bytes:
    cuerpo = re.search(rb"<body[^>]*>", pagina, re.IGNORECASE)
    assert cuerpo, "la página sintética debe llevar `<body>`"
    assert b"</body>" in pagina, "la página sintética debe llevar `</body>`"
    pagina = pagina[: cuerpo.end()] + al_principio + pagina[cuerpo.end() :]
    return pagina.replace(b"</body>", al_final + b"</body>")


def _exigir_preguntas(bloques: list[dict[str, Any]]) -> None:
    preguntas = _fabrica("html", "PREGUNTAS_HTML")
    assert len(preguntas) >= 3
    for numeral, texto, seccion in preguntas:
        donde = [b for b in bloques if b["localizador"] == f"pregunta {numeral}"]
        assert len(donde) == 1, f"debe haber un bloque `pregunta {numeral}`, hay {len(donde)}"
        (bloque,) = donde
        assert bloque["tipo"] == "pregunta"
        assert _plano(texto) in _plano(bloque["texto"])
        assert numeral in bloque["texto"], "el texto de la pregunta incluye su numeral"
        assert bloque["seccion"] == seccion, f"pregunta {numeral}: sección {bloque['seccion']!r}"


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:preguntas-del-cuestionario")
@pytest.mark.parametrize("nombre", ["SINT-Index.html", "SINT-Index.htm", "SINT-INDEX.HTM"])
def test_preguntas_del_cuestionario(nombre: str, cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    documento, bloques = _leer(cliente_admin, contenedor, ruta, nombre, _html())

    assert documento["formato"] == "html"
    _exigir_preguntas(bloques)
    encabezados = {b["texto"] for b in bloques if b["tipo"] == "encabezado"}
    unidades: dict[str, set[int]] = {}
    for bloque in bloques:
        assert bloque["caja"] is None
        if bloque["tipo"] == "pregunta":
            assert re.fullmatch(r"pregunta \d+(\.\d+)*", bloque["localizador"])
            assert bloque["seccion"] in encabezados
            unidades.setdefault(bloque["seccion"], set()).add(bloque["pagina"])
        else:
            assert bloque["tipo"] in {"texto", "encabezado"}
            assert bloque["seccion"] is None
    todas = [u for de_seccion in unidades.values() for u in de_seccion]
    assert len(todas) == len(set(todas)), f"cada sección abre una unidad: {unidades}"


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:preguntas-del-cuestionario")
def test_localizadores_del_texto_de_la_pagina(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    """Comentario antes de `<!DOCTYPE`, texto previo al primer encabezado, título largo y elementos omitidos."""
    largo = "SINT encabezado " + "largo " * 45
    pagina = _inyectar(
        _html().removeprefix(b"\xef\xbb\xbf"),
        al_principio=(
            b"<p>SINT antes de todo</p><script>var x='SINT-OCULTO-script';</script>"
            b"<style>.x{content:'SINT-OCULTO-style'}</style><nav><p>SINT-OCULTO-nav</p></nav>"
        ),
        al_final=f"<h2>{largo.strip()}</h2><p>SINT texto tras el largo</p>".encode(),
    )
    pagina = b"\xef\xbb\xbf <!-- saved from url=(0020)https://sint.invalid -->\r\n" + pagina
    _, bloques = _leer(cliente_admin, contenedor, ruta, "SINT-guardada.html", pagina)

    assert not [b for b in bloques if "SINT-OCULTO" in b["texto"]]
    (antes,) = [b for b in bloques if "SINT antes de todo" in b["texto"]]
    assert antes["localizador"] == "inicio"
    (despues,) = [b for b in bloques if "SINT texto tras el largo" in b["texto"]]
    assert despues["localizador"] == largo.strip()[:200]
    actual = "inicio"
    for bloque in bloques:
        if bloque["tipo"] == "encabezado":
            actual = bloque["texto"][:200]
        if bloque["tipo"] != "pregunta":
            assert bloque["localizador"] == actual, f"«{bloque['texto'][:60]}»: {bloque['localizador']!r}"
    _exigir_preguntas(bloques)


# --- Los tres formatos --------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:localizador-y-calidad-en-los-tres-formatos")
def test_localizador_y_calidad_en_los_tres_formatos(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    pdf = _importar("tests.fabricas.pdf").pliego_sint(2, "SINT junto a los otros formatos")
    archivos = [("docx", _docx()), ("xlsx", _xlsx()), ("html", _html()), ("pdf", pdf)]
    ids = {formato: _guardar(cliente_admin, ruta, f"SINT-doc.{formato}", datos) for formato, datos in archivos}
    _drenar(contenedor)

    for formato, documento_id in ids.items():
        documento = _procesado(cliente_admin, ruta, documento_id)
        bloques = _bloques(cliente_admin, ruta, documento_id)
        assert documento.get("formato") == formato
        assert documento["tipo_contenido"] == "archivo"
        assert documento["paginas"] == max(b["pagina"] for b in bloques)
        if formato == "pdf":
            for bloque in bloques:
                assert bloque["localizador"] == f"p. {bloque['pagina']}"
                assert bloque["caja"] is not None
                assert len(bloque["caja"]) == 4
                assert bloque["seccion"] is None
            continue
        assert all(b["localizador"].strip() and b["caja"] is None for b in bloques), formato
        assert documento["calidad"] == 1, f"{formato}: calidad {documento['calidad']}"
        assert documento["calidades"] == [{"pagina": n, "calidad": 1} for n in range(1, documento["paginas"] + 1)]
        assert documento["paginas_lectura_deficiente"] == []
        assert documento["paginas_requieren_ocr"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-docx-xlsx-html:requisito-extraido-de-un-docx")
@pytest.mark.parametrize("contenedor", [("lectura", "extraccion")], indirect=True)
def test_requisito_extraido_de_un_docx(cliente_admin: Any, contenedor: Any, licitacion_id: str, ruta: str) -> None:
    """Tres párrafos delante, los dos primeros de 2.500 caracteres: el 4 no puede caer en la primera unidad."""
    relleno = "SINT texto de relleno. " * 110
    partes = _partes(_docx())
    nuevos = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{texto}</w:t></w:r></w:p>'
        for texto in (relleno, relleno, "SINT antecedente corto.", REQUISITO)
    )
    documento_xml = partes["word/document.xml"].decode()
    partes["word/document.xml"] = documento_xml.replace("<w:body>", f"<w:body>{nuevos}", 1).encode()
    documento_id = _guardar(cliente_admin, ruta, "SINT-pliego.docx", _zip(partes))
    worker = _importar("secopilot.trabajos.worker")
    worker.drenar(contenedor, etapas={"lectura"})
    documento = _documento(cliente_admin, ruta, documento_id)
    assert documento["estado"] == "en_cola", "leído y con la extracción pendiente"
    (parrafo,) = [b for b in _bloques(cliente_admin, ruta, documento_id) if b["localizador"] == "párrafo 4"]
    assert _plano(parrafo["texto"]) == REQUISITO
    unidad = parrafo["pagina"]
    assert unidad > 1, "las unidades se cortan hacia los 3.000 caracteres"

    propuesta = {"texto_literal": REQUISITO, "pagina": unidad, "tipo": "habilitante", "categoria": "documental"}
    respuestas: list[str | dict[str, Any]] = [VACIA] * documento["paginas"]
    respuestas[unidad - 1] = {"requisitos": [propuesta]}
    modelo = _importar("secopilot.ia.modelo")
    contenedor.cliente_modelo = modelo.ClienteValidado(
        modelo.ClienteSimulado(respuestas), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    _drenar(contenedor)

    respuesta = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200
    (requisito,) = respuesta.json()["elementos"]
    assert requisito.get("localizador") == "párrafo 4"
    assert requisito["pagina"] == unidad
    assert requisito["bloque_id"] == parrafo["id"]
    assert REQUISITO.rstrip(".") in _plano(requisito["fragmento_citado"])
    documento = _procesado(cliente_admin, ruta, documento_id)
    assert documento["requisitos_descartados"] == 0, "la cita se verifica"
    assert documento["paginas_sin_extraer"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:formatos-en-el-repositorio-de-la-empresa")
@pytest.mark.parametrize("contenedor", [("lectura", "indexacion")], indirect=True)
def test_formatos_en_el_repositorio_de_la_empresa(
    cliente_admin: Any, cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, ruta: str
) -> None:
    archivos = {"docx": _docx(), "xlsx": _xlsx()}
    fijados = {
        "docx": [f for pares in _fabrica("docx", "FRAGMENTOS_DOCX").values() for f, _ in pares],
        "xlsx": [str(valor) for valor, _ in _fragmentos_xlsx()],
    }
    en_licitacion = {f: _guardar(cliente_admin, ruta, f"SINT-doc.{f}", d) for f, d in archivos.items()}
    en_repositorio = {f: _guardar(cliente_sint_a, RUTA_REPOSITORIO, f"SINT-doc.{f}", d) for f, d in archivos.items()}
    _drenar(contenedor)

    for formato, documento_id in en_repositorio.items():
        propio = _procesado(cliente_sint_a, RUTA_REPOSITORIO, documento_id)
        ajeno = _procesado(cliente_admin, ruta, en_licitacion[formato])
        for campo in ("formato", "paginas", "calidad", "calidades"):
            assert propio[campo] == ajeno[campo], f"{formato}: `{campo}` difiere entre los dos orígenes"
        assert propio["formato"] == formato
        assert propio["fragmentos"] >= 1
        bloques = _bloques(cliente_admin, ruta, en_licitacion[formato])
        indexadas: set[int] = set()
        for fragmento in fijados[formato]:
            hallado = contenedor.indice.buscar(fragmento, owner_id=EMPRESA_SINT_A, doc_ids=[documento_id], limite=30)
            payloads = [dict(hit.payload) for hit in hallado.lexica + hallado.densa]
            for payload in payloads:
                assert payload["owner_id"] == EMPRESA_SINT_A
                assert payload["owner_type"] == "empresa"
                assert payload["documento_id"] == documento_id
            unidades = {b["pagina"] for b in bloques if _plano(fragmento) in _plano(b["texto"])}
            assert any(_plano(fragmento) in _plano(p["texto"]) and p["pagina"] in unidades for p in payloads), (
                f"{formato}: «{fragmento}» no está indexado en su unidad"
            )
            indexadas |= {int(p["pagina"]) for p in payloads}
        assert indexadas <= {b["pagina"] for b in bloques}
        de_b = contenedor.indice.buscar(fijados[formato][0], owner_id=EMPRESA_SINT_B, doc_ids=None, limite=30)
        assert de_b.lexica == []
        assert de_b.densa == []
    assert _listado(cliente_sint_b, RUTA_REPOSITORIO) == []


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:firma-que-no-coincide-en-un-docx")
def test_firma_que_no_coincide(cliente_admin: Any, contenedor: Any, ruta: str) -> None:
    falso = b"SINT no es un ZIP"
    cuerpo = _subir(
        cliente_admin,
        ruta,
        ("SINT-falso.docx", falso),
        ("SINT-desplazado.docx", b"SINT" + _zip({"SINT.txt": b"SINT"})),
        ("SINT-falso.xlsx", falso + b" 2"),
        ("SINT-falso.html", b"SINT texto sin marcado"),
        ("SINT-tarde.html", b" " * 1100 + HTML_MINIMO),
    )
    assert cuerpo["guardados"] == []
    assert [(r["nombre"], r["causa"]) for r in cuerpo["rechazados"]] == [
        ("SINT-falso.docx", "firma_no_coincide"),
        ("SINT-desplazado.docx", "firma_no_coincide"),
        ("SINT-falso.xlsx", "firma_no_coincide"),
        ("SINT-falso.html", "firma_no_coincide"),
        ("SINT-tarde.html", "firma_no_coincide"),
    ]
    assert _listado(cliente_admin, ruta) == []
    assert contenedor.objetos.claves() == set()


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:firma-que-no-coincide-en-un-docx")
@pytest.mark.parametrize("formato", ["docx", "xlsx"])
def test_un_zip_que_no_es_del_formato_queda_ilegible(
    formato: str, cliente_admin: Any, contenedor: Any, ruta: str
) -> None:
    documento_id = _guardar(cliente_admin, ruta, f"SINT-roto.{formato}", _zip({"SINT.txt": b"SINT"}))
    _drenar(contenedor)

    documento = _documento(cliente_admin, ruta, documento_id)
    assert documento["estado"] == "error_lectura"
    assert documento["causa_fallo"] == f"lectura:{formato}_ilegible"


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:html-rechazado-en-el-repositorio")
def test_html_rechazado_en_el_repositorio(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, ruta: str) -> None:
    pagina = _html()
    cuerpo = _subir(cliente_sint_a, RUTA_REPOSITORIO, ("SINT-Index.html", pagina), ("SINT-Index.htm", pagina))

    assert cuerpo["guardados"] == []
    assert [(r["nombre"], r["causa"]) for r in cuerpo["rechazados"]] == [
        ("SINT-Index.html", "formato_no_admitido"),
        ("SINT-Index.htm", "formato_no_admitido"),
    ]
    assert _listado(cliente_sint_a, RUTA_REPOSITORIO) == []
    assert contenedor.objetos.claves() == set()
    _guardar(cliente_admin, ruta, "SINT-Index.html", pagina)  # la licitación sí la admite


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-02")
@pytest.mark.scenario("leer-docx-xlsx-html:html-rechazado-en-el-repositorio")
def test_html_dentro_de_un_zip(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, ruta: str) -> None:
    """El ZIP de la empresa rechaza la página; el mismo ZIP en la licitación la admite."""
    lote = _zip({"SINT-Index.html": HTML_MINIMO, "SINT-otra.htm": HTML_MINIMO + b" "})
    de_empresa = _guardar(cliente_sint_a, RUTA_REPOSITORIO, "SINT-lote.zip", lote)
    de_licitacion = _guardar(cliente_admin, ruta, "SINT-lote.zip", lote)
    _drenar(contenedor)

    documento = _procesado(cliente_admin, ruta, de_licitacion)
    assert documento["rechazados"] == []
    assert documento.get("formato") == "zip"
    hijos = [d for d in _listado(cliente_admin, ruta) if d.get("origen_zip_id") == de_licitacion]
    assert sorted((h["ruta_interna"], h["formato"], h["estado"]) for h in hijos) == [
        ("SINT-Index.html", "html", "procesado"),
        ("SINT-otra.htm", "html", "procesado"),
    ]
    documento = _procesado(cliente_sint_a, RUTA_REPOSITORIO, de_empresa)
    assert sorted((r["ruta_interna"], r["causa"]) for r in documento["rechazados"]) == [
        ("SINT-Index.html", "formato_no_admitido"),
        ("SINT-otra.htm", "formato_no_admitido"),
    ]
    assert [d["id"] for d in _listado(cliente_sint_a, RUTA_REPOSITORIO)] == [de_empresa]
