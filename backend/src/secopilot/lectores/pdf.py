"""Lector de PDF con pdfplumber (ADR-005, FR-05): bloques de texto con página, caja y orden.

Fuera de una tabla un bloque es una línea de texto (palabras agrupadas por `top` con tolerancia de 3 pt); dentro de una
tabla con bordes, una fila (celdas unidas con ` | `). Los bloques de una página van mezclados, de arriba abajo y, a
igualdad de `top`, de izquierda a derecha. Una página sin ningún carácter imprimible `requiere_ocr` y no tiene bloques.
Las cajas están en puntos PDF con el origen arriba a la izquierda: `y0` es el `top` y `y1` el `bottom`.

El texto girado (una matriz de riesgos apaisada en una hoja vertical) se lee como se vería al girar la hoja. El giro de la
mayoría de los caracteres decide las filas y el orden de la página; las cajas son siempre las de la página sin girar.
"""

from collections import Counter
from copy import copy
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Literal

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException
from pdfplumber.utils.text import extract_text

TOLERANCIA_LINEA_PT = 3.0
SEPARADOR_CELDAS = " | "
# ADR-005 §21 y respuesta 3 de `leer-pdf`: solo tablas con bordes; las demás salen como líneas de texto.
AJUSTES_TABLA: dict[str, Any] = {
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "snap_tolerance": 1,
    "join_tolerance": 1,
    "intersection_tolerance": 1,
}
CAUSA_ILEGIBLE = "lectura:pdf_ilegible"
CAUSA_CIFRADO = "lectura:pdf_cifrado"

TipoBloque = Literal["texto", "fila_tabla"]


class LecturaFallida(Exception):
    """El PDF no se puede leer; `causa` es `lectura:pdf_ilegible` o `lectura:pdf_cifrado`."""

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


@dataclass(frozen=True)
class Caja:
    """Rectángulo en puntos PDF con el origen arriba a la izquierda."""

    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class Bloque:
    texto: str
    pagina: int
    caja: Caja
    tipo: TipoBloque
    orden: int


@dataclass(frozen=True)
class Pagina:
    numero: int
    requiere_ocr: bool
    bloques: list[Bloque]


@dataclass(frozen=True)
class LecturaPdf:
    paginas: list[Pagina]


def _normalizar(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _tiene_texto(pagina: Any) -> bool:
    return any(_imprimible(c) for c in pagina.chars)


def _imprimible(caracter: dict[str, Any]) -> bool:
    return bool(caracter["text"].strip()) and caracter["text"].isprintable()


def _giro(caracter: dict[str, Any]) -> int:
    """Grados (0, 90, 180 o 270) que hay que girar la hoja a la derecha para leer el carácter."""
    a, b = caracter["matrix"][:2]  # hacia dónde avanza el texto, con `b` hacia arriba
    if abs(b) > abs(a):
        return 90 if b > 0 else 270
    return 0 if a >= 0 else 180


def _derecho(objeto: dict[str, Any]) -> bool:
    return objeto["object_type"] != "char" or _giro(objeto) == 0


def _girar_pagina(pagina: Any, giro: int) -> Any:
    """La misma página vista al girar la hoja `giro` grados a la derecha."""
    if giro == 0:
        return pagina
    objeto = copy(pagina.page_obj)
    objeto.rotate = (pagina.rotation + giro) % 360
    objeto.attrs = {**pagina.page_obj.attrs, "Rotate": objeto.rotate}
    return Page(pagina.pdf, objeto, pagina.page_number)


def _girar_caja(caja: Caja, giro: int, ancho: float, alto: float) -> Caja:
    """La caja de una hoja de `ancho` por `alto` después de girar la hoja `giro` grados a la derecha."""
    if giro == 90:
        return Caja(alto - caja.y1, caja.x0, alto - caja.y0, caja.x1)
    if giro == 180:
        return Caja(ancho - caja.x1, alto - caja.y1, ancho - caja.x0, alto - caja.y0)
    if giro == 270:
        return Caja(caja.y0, ancho - caja.x1, caja.y1, ancho - caja.x0)
    return caja


def _dentro(palabra: dict[str, Any], cajas: list[Caja]) -> bool:
    centro_x = (palabra["x0"] + palabra["x1"]) / 2
    centro_y = (palabra["top"] + palabra["bottom"]) / 2
    return any(c.x0 <= centro_x <= c.x1 and c.y0 <= centro_y <= c.y1 for c in cajas)


def _lineas(palabras: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa las palabras en líneas: una palabra se une a la línea si su `top` dista de la primera ≤ 3 pt."""
    lineas: list[list[dict[str, Any]]] = []
    for palabra in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if lineas and abs(palabra["top"] - lineas[-1][0]["top"]) <= TOLERANCIA_LINEA_PT:
            lineas[-1].append(palabra)
        else:
            lineas.append([palabra])
    return lineas


@dataclass(frozen=True)
class _Vista:
    """La página girada para leer el texto que queda derecho en ella, con solo ese texto (`derecha`).

    `giro` es lo que hay que girar la vista principal, la que fija las filas y el orden, para llegar a esta.
    """

    derecha: Any
    giro: int

    def desde_principal(self, caja: Caja) -> Caja:
        ancho, alto = self.derecha.width, self.derecha.height
        if self.giro % 180:  # la principal tiene los lados cambiados
            ancho, alto = alto, ancho
        return _girar_caja(caja, self.giro, ancho, alto)

    def a_principal(self, caja: Caja) -> Caja:
        return _girar_caja(caja, -self.giro % 360, self.derecha.width, self.derecha.height)


def _bloques_de_texto(vista: _Vista, tablas: list[Any]) -> list[tuple[str, Caja, TipoBloque]]:
    """Las líneas de la vista que quedan fuera de las tablas, con su caja en la vista principal."""
    cajas = [vista.desde_principal(Caja(*t.bbox)) for t in tablas]
    palabras = [w for w in vista.derecha.extract_words() if not _dentro(w, cajas)]
    resultado: list[tuple[str, Caja, TipoBloque]] = []
    for linea in _lineas(palabras):
        ordenada = sorted(linea, key=lambda w: w["x0"])
        caja = Caja(
            min(w["x0"] for w in ordenada),
            min(w["top"] for w in ordenada),
            max(w["x1"] for w in ordenada),
            max(w["bottom"] for w in ordenada),
        )
        resultado.append((" ".join(w["text"] for w in ordenada), vista.a_principal(caja), "texto"))
    return resultado


def _en_celda(caracter: dict[str, Any], celda: Caja) -> bool:
    """Como pdfplumber: el centro del carácter, sin contar los bordes derecho e inferior (son de la celda vecina)."""
    centro_x = (caracter["x0"] + caracter["x1"]) / 2
    centro_y = (caracter["top"] + caracter["bottom"]) / 2
    return bool(celda.x0 <= centro_x < celda.x1 and celda.y0 <= centro_y < celda.y1)


def _texto_de_celda(celda: Caja, vistas: list[_Vista]) -> str:
    """El texto de una celda; si lo tiene en varias direcciones, primero el de la vista principal."""
    textos = []
    for vista in vistas:
        propia = vista.desde_principal(celda)
        textos.append(extract_text([c for c in vista.derecha.chars if _en_celda(c, propia)]))
    return _normalizar(" ".join(textos))


def _filas_de_tabla(vistas: list[_Vista], tablas: list[Any]) -> list[tuple[str, Caja, TipoBloque]]:
    resultado: list[tuple[str, Caja, TipoBloque]] = []
    for tabla in tablas:
        for fila in tabla.rows:
            textos = ["" if celda is None else _texto_de_celda(Caja(*celda), vistas) for celda in fila.cells]
            if not any(textos):
                continue
            resultado.append((SEPARADOR_CELDAS.join(textos), Caja(*fila.bbox), "fila_tabla"))
    return resultado


def _leer_pagina(pagina: Any) -> Pagina:
    numero = int(pagina.page_number)
    if not _tiene_texto(pagina):
        return Pagina(numero, True, [])
    giros = [giro for giro, _ in Counter(_giro(c) for c in pagina.chars if _imprimible(c)).most_common()]
    principal = giros[0]
    giradas = {giro: _girar_pagina(pagina, giro) for giro in giros}
    vistas = [_Vista(girada.filter(_derecho), (giro - principal) % 360) for giro, girada in giradas.items()]
    tablas = giradas[principal].find_tables(AJUSTES_TABLA)
    encontrados = [b for vista in vistas for b in _bloques_de_texto(vista, tablas)] + _filas_de_tabla(vistas, tablas)
    encontrados.sort(key=lambda b: (b[1].y0, b[1].x0))
    ancho, alto = giradas[principal].width, giradas[principal].height
    bloques = [
        Bloque(texto, numero, _girar_caja(caja, -principal % 360, ancho, alto), tipo, orden)
        for orden, (texto, caja, tipo) in enumerate(encontrados)
    ]
    return Pagina(numero, False, bloques)


def leer_pdf(contenido: bytes) -> LecturaPdf:
    """Lee el PDF página a página. `LecturaFallida` si está cifrado o no se puede abrir."""
    try:
        with pdfplumber.open(BytesIO(contenido)) as pdf:
            paginas = [_leer_pagina(p) for p in pdf.pages]
    except PdfminerException as error:  # pdfplumber envuelve el error de pdfminer al abrir
        origen = error.args[0] if error.args else None
        raise LecturaFallida(CAUSA_CIFRADO if isinstance(origen, PDFPasswordIncorrect) else CAUSA_ILEGIBLE) from None
    except (PSException, PDFSyntaxError):  # errores de parseo de pdfminer al recorrer páginas; el resto es un bug
        raise LecturaFallida(CAUSA_ILEGIBLE) from None
    if not paginas:
        raise LecturaFallida(CAUSA_ILEGIBLE)
    return LecturaPdf(paginas)
