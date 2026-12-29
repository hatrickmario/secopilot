"""Lector de la página HTML del proceso de SECOP II con html5lib (ADR-005, FR-02, FR-05).

Cada encabezado `h1` a `h4` abre una sección, que es una unidad (o varias si es larga). Una pregunta es una fila de tabla
o un elemento de lista cuyo texto empieza por un numeral; su localizador es `pregunta <numeral>`. El resto del texto va
en bloques `texto`, con el encabezado de su sección como localizador (`inicio` antes del primero). Se omiten `head`,
`script`, `style`, `nav`, `template` y `noscript`.

La codificación es la que declare el archivo (BOM o `meta`); sin declaración, UTF-8 si lo es y, si no, windows-1252.
"""

import itertools
import re
from collections.abc import Iterator
from typing import Any, NamedTuple
from xml.etree.ElementTree import Element

import html5lib

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.comun import (
    LONGITUD_LOCALIZADOR,
    BloqueLeido,
    Lectura,
    LecturaFallida,
    acotar,
    por_caracteres,
    unidades,
)

CAUSA_ILEGIBLE = "lectura:html_ilegible"
# html5lib es Python puro y su coste crece con el cuadrado de la anidación.
TAMANO_MAX = 20 * 1024 * 1024
PROFUNDIDAD_MAX = 500
# html5lib vuelve a crear, con sus atributos, las etiquetas de formato sin cerrar: unos KB piden cientos de MB.
ELEMENTOS_MAX = 200_000
ATRIBUTOS_MAX = 1_000_000
# Lo que html5lib vuelve a copiar al añadir texto por trozos o recolocar contenido suelto de una tabla, en caracteres:
# sin tope, el coste crece con el cuadrado del archivo. Recorrer un hijo cuesta como copiar unos 100 caracteres.
COPIAS_MAX = 20_000_000_000
_COSTE_HIJO = 100
LONGITUD_SECCION = 200  # del encabezado, como localizador y como `seccion`
SEPARADOR_CELDAS = " | "
_NUMERAL = re.compile(r"(\d+(?:\.\d+)*)[.)]?\s")
_ENCABEZADOS = frozenset({"h1", "h2", "h3", "h4"})
_OMITIDOS = frozenset({"head", "script", "style", "nav", "template", "noscript"})
_EN_LINEA = frozenset(
    [
        "a",
        "abbr",
        "acronym",
        "b",
        "bdi",
        "bdo",
        "big",
        "cite",
        "code",
        "data",
        "del",
        "dfn",
        "em",
        "font",
        "i",
        "img",
        "input",
        "ins",
        "kbd",
        "label",
        "mark",
        "q",
        "s",
        "samp",
        "small",
        "span",
        "strike",
        "strong",
        "sub",
        "sup",
        "time",
        "tt",
        "u",
        "var",
        "wbr",
    ]
)
# Lo que cuelga de una pregunta. Una fila con un encabezado, o con lista o tabla y sin numeral, es maquetación.
_ESTRUCTURA = frozenset({"table", "ul", "ol"}) | _ENCABEZADOS


def numeral_de(texto: str) -> str | None:
    """El numeral con el que empieza una pregunta (`3.2`), sin el punto o el paréntesis final; `None` si no lo tiene."""
    hallado = _NUMERAL.match(texto)
    return hallado[1] if hallado else None


_ARBOL: Any = html5lib.getTreeBuilder("etree")


class _Constructor(_ARBOL):  # type: ignore[misc]
    """El árbol de html5lib sin comentarios, con topes de anidación, de elementos y atributos creados y de copias."""

    def reset(self) -> None:
        super().reset()
        base: Any = _ARBOL.elementClass
        elementos, atributos, copias = itertools.count(1), [0], [0]

        class _Contado(base):  # type: ignore[misc]
            """Cuenta también las copias, que html5lib hace sin pasar por el constructor del árbol."""

            def __init__(self, name: str, namespace: str | None = None) -> None:
                if next(elementos) > ELEMENTOS_MAX:
                    raise LecturaFallida(CAUSA_ILEGIBLE)
                super().__init__(name, namespace)

            def cloneNode(self) -> Any:
                copia = super().cloneNode()
                _sumar(len(copia.attributes))
                return copia

            @property
            def attributes(self) -> Any:
                return base.attributes.__get__(self)

            @attributes.setter
            def attributes(self, valores: Any) -> None:
                _sumar(len(valores or ()))
                base.attributes.__set__(self, valores)

            def insertText(self, data: str, insertBefore: Any = None) -> None:
                nodo = self._element
                # el texto crece copiándose entero; antes de una tabla, además, se copia la lista de hijos
                anterior = 1 if insertBefore is None else 2
                previo = nodo[-anterior].tail if len(nodo) >= anterior else nodo.text
                _copiar(len(previo or "") + (0 if insertBefore is None else len(nodo) * _COSTE_HIJO))
                super().insertText(data, insertBefore)

            def insertBefore(self, node: Any, refNode: Any) -> None:
                _copiar(len(self._element) * _COSTE_HIJO)
                super().insertBefore(node, refNode)

            def removeChild(self, node: Any) -> None:
                _copiar(len(self._element) * _COSTE_HIJO)
                super().removeChild(node)

        def _sumar(cuantos: int) -> None:
            atributos[0] += cuantos
            if atributos[0] > ATRIBUTOS_MAX:
                raise LecturaFallida(CAUSA_ILEGIBLE)

        def _copiar(cuanto: int) -> None:
            copias[0] += cuanto
            if copias[0] > COPIAS_MAX:
                raise LecturaFallida(CAUSA_ILEGIBLE)

        self.elementClass = _Contado

    def insertComment(self, token: Any, parent: Any = None) -> None:
        """Los comentarios no se leen y no cuentan como elementos: no entran en el árbol."""

    def _exigir_profundidad(self) -> None:
        if len(self.openElements) > PROFUNDIDAD_MAX:
            raise LecturaFallida(CAUSA_ILEGIBLE)

    def insertElementNormal(self, token: Any) -> Any:
        self._exigir_profundidad()
        return super().insertElementNormal(token)

    def insertElementTable(self, token: Any) -> Any:
        self._exigir_profundidad()
        return super().insertElementTable(token)


def _arbol(contenido: bytes) -> Element:
    try:
        contenido.decode("utf-8")
        probable = "utf-8"
    except UnicodeDecodeError:
        probable = "windows-1252"
    analizador: Any = html5lib.HTMLParser(tree=_Constructor, namespaceHTMLElements=False)
    raiz: Element = analizador.parse(contenido, likely_encoding=probable)
    return raiz


def _etiqueta(elemento: Element) -> str:
    """El nombre en minúsculas, sin espacio de nombres; vacío en un comentario."""
    etiqueta: object = elemento.tag
    return etiqueta.rsplit("}", 1)[-1] if isinstance(etiqueta, str) else ""


def _plano(partes: list[str]) -> str:
    return " ".join("".join(partes).split())


def _texto(elemento: Element, *, sin: frozenset[str] = frozenset()) -> str:
    """El texto visible de un elemento, sin los descendientes de `sin`. Sin recursión sobre el árbol."""
    partes: list[str] = []
    pendientes: list[Element | str] = [elemento]
    while pendientes:
        nodo = pendientes.pop()
        if isinstance(nodo, str):
            partes.append(nodo)
            continue
        etiqueta = _etiqueta(nodo)
        if not etiqueta or etiqueta in _OMITIDOS or (etiqueta in sin and nodo is not elemento):
            continue
        dentro: list[Element | str] = [nodo.text or ""]
        for hijo in nodo:
            dentro.extend((hijo, hijo.tail or ""))
        if etiqueta not in _EN_LINEA:  # `<td>a</td><td>b</td>` no es «ab»
            dentro = [" ", *dentro, " "]
        pendientes.extend(reversed(dentro))
    return _plano(partes)


class _Pagina:
    """Los bloques de la página por sección, según se recorre el árbol en orden."""

    def __init__(self) -> None:
        self.secciones: list[list[BloqueLeido]] = [[]]
        self.encabezado: str | None = None
        self.sueltos: list[str] = []

    def _localizador(self) -> str:
        return "inicio" if self.encabezado is None else self.encabezado

    def anadir(self, texto: str) -> None:
        self.secciones[-1].append(BloqueLeido(texto, TipoBloque.texto, self._localizador()))

    def cerrar_texto(self) -> None:
        texto = _plano(self.sueltos)
        self.sueltos.clear()
        if texto:
            self.anadir(texto)

    def abrir_seccion(self, titulo: str) -> None:
        if not titulo:
            return
        self.encabezado = titulo[:LONGITUD_SECCION]
        self.secciones.append([BloqueLeido(titulo, TipoBloque.encabezado, self._localizador())])

    def pregunta(self, numeral: str, texto: str) -> None:
        localizador = f"pregunta {numeral}"[:LONGITUD_LOCALIZADOR]
        self.secciones[-1].append(BloqueLeido(texto, TipoBloque.pregunta, localizador, seccion=self.encabezado))


def _descendientes(elemento: Element) -> Iterator[Element]:
    """Los descendientes visibles, sin recursión."""
    pendientes = list(elemento)
    while pendientes:
        hijo = pendientes.pop()
        if _etiqueta(hijo) not in _OMITIDOS:
            yield hijo
            pendientes.extend(hijo)


def _estructuras(elemento: Element) -> list[Element]:
    """Las listas, tablas y encabezados de dentro que no van dentro de otro de ellos, en orden."""
    halladas: list[Element] = []
    pendientes = list(reversed(elemento))
    while pendientes:
        hijo = pendientes.pop()
        etiqueta = _etiqueta(hijo)
        if etiqueta in _OMITIDOS:
            continue
        if etiqueta in _ESTRUCTURA:
            halladas.append(hijo)
        else:
            pendientes.extend(reversed(hijo))
    return halladas


def _fila(pagina: _Pagina, fila: Element) -> list[Element] | None:
    """La fila como pregunta o como texto, y lo que cuelga de ella; `None` si es maquetación y hay que entrar."""
    celdas = [_texto(c, sin=_ESTRUCTURA) for c in fila if _etiqueta(c) in ("td", "th")]
    llenas = [c for c in celdas if c]
    numeral = numeral_de(" ".join(llenas))
    dentro = {_etiqueta(e) for e in _descendientes(fila)} & _ESTRUCTURA
    if dentro & _ENCABEZADOS or (dentro and not numeral):
        return None
    pagina.cerrar_texto()
    if numeral:
        pagina.pregunta(numeral, SEPARADOR_CELDAS.join(llenas))
    elif llenas:
        pagina.anadir(SEPARADOR_CELDAS.join(celdas))
    return _estructuras(fila)


def _recorrer(pagina: _Pagina, raiz: Element) -> None:
    """Los textos y los elementos en orden de documento; una marca `None` cierra el bloque de texto en curso."""
    pendientes: list[Element | str | None] = [raiz]
    while pendientes:
        nodo = pendientes.pop()
        if nodo is None:
            pagina.cerrar_texto()
            continue
        if isinstance(nodo, str):
            pagina.sueltos.append(nodo)
            continue
        etiqueta = _etiqueta(nodo)
        if not etiqueta or etiqueta in _OMITIDOS:
            continue
        if etiqueta in _ENCABEZADOS:
            pagina.cerrar_texto()
            pagina.abrir_seccion(_texto(nodo))
            continue
        if etiqueta == "tr" and (colgando := _fila(pagina, nodo)) is not None:
            pendientes.extend(reversed(colgando))
            continue
        hijos = list(nodo)
        if etiqueta == "li":
            propio = _texto(nodo, sin=_ESTRUCTURA)
            if numeral := numeral_de(f"{propio} "):
                pagina.cerrar_texto()
                pagina.pregunta(numeral, propio)
                pendientes.extend(reversed(_estructuras(nodo)))  # lo que cuelga de la pregunta
                continue
        dentro: list[Element | str | None] = [nodo.text or ""]
        for hijo in hijos:
            dentro.extend((hijo, hijo.tail or ""))
        if etiqueta not in _EN_LINEA:
            dentro = [None, *dentro, None]
        pendientes.extend(reversed(dentro))
    pagina.cerrar_texto()


def _tramos(secciones: list[list[BloqueLeido]]) -> Iterator[list[BloqueLeido]]:
    for seccion in secciones:
        yield from por_caracteres(seccion)


class CeldaHtml(NamedTuple):
    """Una celda `td` o `th` de un fragmento, con sus `colspan` y `rowspan` sin interpretar."""

    texto: str
    es_th: bool
    colspan: str
    rowspan: str


def celdas_de_tablas(fragmento: str) -> list[list[CeldaHtml]]:
    """Las celdas de cada `tr` del fragmento, en orden.

    Para las tablas que devuelve el OCR (EBI-48), con los mismos topes de anidación y de elementos que la página.
    `LecturaFallida` si una tabla lleva otra dentro: sus filas se mezclarían con las de fuera.
    """
    analizador: Any = html5lib.HTMLParser(tree=_Constructor, namespaceHTMLElements=False)
    raiz: Element = analizador.parse(fragmento)
    for tabla in raiz.iter():
        if _etiqueta(tabla) == "table" and any(_etiqueta(d) == "table" for d in _descendientes(tabla)):
            raise LecturaFallida(CAUSA_ILEGIBLE)
    return [
        [
            CeldaHtml(_texto(c), _etiqueta(c) == "th", c.get("colspan", ""), c.get("rowspan", ""))
            for c in fila
            if _etiqueta(c) in ("td", "th")
        ]
        for fila in raiz.iter()
        if _etiqueta(fila) == "tr"
    ]


def texto_de_fragmento(fragmento: str) -> str:
    """El texto visible de un fragmento, con los mismos topes que `celdas_de_tablas` (EBI-48)."""
    analizador: Any = html5lib.HTMLParser(tree=_Constructor, namespaceHTMLElements=False)
    raiz: Element = analizador.parse(fragmento)
    return _texto(raiz)


def leer_html_proceso(contenido: bytes) -> Lectura:
    """La página por secciones. `LecturaFallida` si no se puede analizar o pasa de los topes."""
    if len(contenido) > TAMANO_MAX:
        raise LecturaFallida(CAUSA_ILEGIBLE)
    pagina = _Pagina()
    try:
        _recorrer(pagina, _arbol(contenido))
        acotar((b for s in pagina.secciones for b in s), CAUSA_ILEGIBLE)
    except LecturaFallida:
        raise
    except Exception:  # html5lib no falla con HTML mal formado: lo que llegue aquí es un archivo hostil
        raise LecturaFallida(CAUSA_ILEGIBLE) from None
    return unidades(_tramos(pagina.secciones))
