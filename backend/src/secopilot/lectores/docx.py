"""Lector de DOCX con python-docx (ADR-005, FR-05): párrafos, filas de tabla y notas al pie, con su localizador.

El cuerpo se recorre en orden de documento sobre su XML: una celda combinada en horizontal es un solo `w:tc` y la
continuación de una vertical está vacía, así que toma el texto de su origen: sale una vez en cada fila que abarca. Con
control de cambios se lee el texto vigente,
sin lo borrado ni lo movido de sitio. python-docx no expone las notas al pie: se leen de `word/footnotes.xml`. Quedan
fuera las imágenes, los gráficos, los encabezados y pies de página y las notas al final.
"""

import re
from collections.abc import Iterator
from io import BytesIO
from typing import Any

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml.ns import qn
from docx.oxml.parser import parse_xml

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.comun import (
    BloqueLeido,
    Lectura,
    LecturaFallida,
    acotar,
    comprobar_ooxml,
    por_caracteres,
    unidades,
)

CAUSA_ILEGIBLE = "lectura:docx_ilegible"
SEPARADOR_CELDAS = " | "
_TITULO = re.compile(r"(heading|t[ií]?tulo)\s*\d", re.IGNORECASE)
_PARRAFO, _TABLA, _FILA, _CELDA = qn("w:p"), qn("w:tbl"), qn("w:tr"), qn("w:tc")
_TEXTO, _REFERENCIA = qn("w:t"), qn("w:footnoteReference")
_ESPACIOS = frozenset({qn("w:tab"), qn("w:br"), qn("w:cr")})
_GUION = qn("w:noBreakHyphen")
# Lo que no es texto vigente; `mc:Fallback` repite lo de `mc:Choice`.
_OMITIDOS = frozenset(
    {
        qn("w:del"),
        qn("w:moveFrom"),
        qn("w:pPr"),
        qn("w:rPr"),
        "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
    }
)


def _vigentes(elemento: Any) -> Iterator[Any]:
    """Los descendientes en orden de documento, sin lo omitido y sin recursión."""
    pendientes = list(reversed(elemento))
    while pendientes:
        hijo = pendientes.pop()
        if hijo.tag in _OMITIDOS:
            continue
        yield hijo
        pendientes.extend(reversed(hijo))


def _hijos(elemento: Any, *buscados: str) -> Iterator[Any]:
    """Los primeros descendientes con esas etiquetas, también dentro de controles de contenido (`w:sdt`)."""
    pendientes = list(reversed(elemento))
    while pendientes:
        hijo = pendientes.pop()
        if hijo.tag in buscados:
            yield hijo
        elif hijo.tag not in _OMITIDOS:
            pendientes.extend(reversed(hijo))


def _texto(elemento: Any) -> str:
    """El texto vigente, con los espacios normalizados. Los párrafos de dentro (celdas, cuadros) van separados."""
    partes: list[str] = []
    for hijo in _vigentes(elemento):
        if hijo.tag == _TEXTO:
            partes.append(hijo.text or "")
        elif hijo.tag in _ESPACIOS or hijo.tag == _PARRAFO:
            partes.append(" ")
        elif hijo.tag == _GUION:
            partes.append("-")
    return " ".join("".join(partes).split())


def _es_titulo(parrafo: Any, nombres: dict[str, str]) -> bool:
    estilo = parrafo.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
    if estilo is None:
        return False
    identificador = estilo.get(qn("w:val"), "")
    return bool(_TITULO.match(identificador) or _TITULO.match(nombres.get(identificador, "")))


def _nombres_de_estilos(documento: Any) -> dict[str, str]:
    """De `styleId` a nombre: el de un título propio de Word es `heading N` en cualquier idioma."""
    try:
        estilos = documento.part.part_related_by(RELATIONSHIP_TYPE.STYLES).element
    except KeyError:
        return {}
    nombres: dict[str, str] = {}
    for estilo in estilos.findall(qn("w:style")):
        nombre = estilo.find(qn("w:name"))
        if nombre is not None:
            nombres[estilo.get(qn("w:styleId"), "")] = nombre.get(qn("w:val"), "")
    return nombres


def _numero(elemento: Any, ruta: str, defecto: int) -> int:
    hallado = elemento.find(ruta)
    return defecto if hallado is None else int(hallado.get(qn("w:val")))


def _celdas(fila: Any, origen: dict[int, str]) -> list[str]:
    """El texto de cada celda de la fila; `origen` guarda, por columna, el de la última que no continúa otra."""
    columna = _numero(fila, f"{qn('w:trPr')}/{qn('w:gridBefore')}", 0)
    textos: list[str] = []
    for celda in _hijos(fila, _CELDA):
        vertical = celda.find(f"{qn('w:tcPr')}/{qn('w:vMerge')}")
        if vertical is not None and vertical.get(qn("w:val")) != "restart" and columna in origen:
            textos.append(origen[columna])
        else:
            origen[columna] = _texto(celda)
            textos.append(origen[columna])
        columna += _numero(celda, f"{qn('w:tcPr')}/{qn('w:gridSpan')}", 1)
    return textos


def _cuerpo(documento: Any) -> Iterator[BloqueLeido]:
    nombres = _nombres_de_estilos(documento)
    parrafos = tablas = 0
    for elemento in _hijos(documento.element.body, _PARRAFO, _TABLA):
        if elemento.tag == _PARRAFO:
            texto = _texto(elemento)
            if texto:
                parrafos += 1
                tipo = TipoBloque.encabezado if _es_titulo(elemento, nombres) else TipoBloque.texto
                yield BloqueLeido(texto, tipo, f"párrafo {parrafos}")
            continue
        tablas += 1
        origen: dict[int, str] = {}
        for numero, fila in enumerate(_hijos(elemento, _FILA), start=1):
            celdas = _celdas(fila, origen)
            if any(celdas):
                localizador = f"tabla {tablas}, fila {numero}"
                yield BloqueLeido(SEPARADOR_CELDAS.join(celdas), TipoBloque.fila_tabla, localizador)


def _notas(documento: Any) -> Iterator[BloqueLeido]:
    """Las notas al pie que el texto vigente referencia, numeradas por orden de aparición."""
    referencias = dict.fromkeys(e.get(qn("w:id")) for e in _vigentes(documento.element.body) if e.tag == _REFERENCIA)
    if not referencias:
        return
    try:
        parte = documento.part.part_related_by(RELATIONSHIP_TYPE.FOOTNOTES)
    except KeyError:  # referencias sin parte de notas: el resto del documento se lee
        return
    raiz: Any = parse_xml(parte.blob)
    notas = {nota.get(qn("w:id")): nota for nota in raiz.findall(qn("w:footnote"))}
    for numero, identificador in enumerate(referencias, start=1):
        texto = _texto(notas[identificador]) if identificador in notas else ""
        if texto:
            yield BloqueLeido(texto, TipoBloque.nota, f"nota {numero}")


def leer_docx(contenido: bytes) -> Lectura:
    """El cuerpo y, al final, las notas. `LecturaFallida` si no es un DOCX legible o pasa de los topes."""
    try:
        comprobar_ooxml(contenido, CAUSA_ILEGIBLE)
        documento: Any = Document(BytesIO(contenido))
        bloques = acotar((b for parte in (_cuerpo, _notas) for b in parte(documento)), CAUSA_ILEGIBLE)
    except LecturaFallida:
        raise
    except Exception:  # un archivo hostil o roto hace fallar a `zipfile`, `lxml` o python-docx de muchas formas
        raise LecturaFallida(CAUSA_ILEGIBLE) from None
    return unidades(por_caracteres(bloques))
