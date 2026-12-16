"""Lector de PDF con pdfplumber (ADR-005, FR-05): bloques de texto con página, caja y orden.

Fuera de una tabla un bloque es una línea de texto (palabras agrupadas por `top` con tolerancia de 3 pt); dentro de una
tabla con bordes, una fila (celdas unidas con ` | `). Los bloques de una página van mezclados, de arriba abajo y, a
igualdad de `top`, de izquierda a derecha. Una página sin ningún carácter imprimible `requiere_ocr` y no tiene bloques.
Las cajas están en puntos PDF con el origen arriba a la izquierda: `y0` es el `top` y `y1` el `bottom`.
"""

from dataclasses import dataclass
from io import BytesIO
from typing import Any, Literal

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException
from pdfplumber.utils.exceptions import PdfminerException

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
    return any(c["text"].strip() and c["text"].isprintable() for c in pagina.chars)


def _dentro(palabra: dict[str, Any], cajas: list[tuple[float, float, float, float]]) -> bool:
    centro_x = (palabra["x0"] + palabra["x1"]) / 2
    centro_y = (palabra["top"] + palabra["bottom"]) / 2
    return any(x0 <= centro_x <= x1 and top <= centro_y <= bottom for x0, top, x1, bottom in cajas)


def _lineas(palabras: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa las palabras en líneas: una palabra se une a la línea si su `top` dista de la primera ≤ 3 pt."""
    lineas: list[list[dict[str, Any]]] = []
    for palabra in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if lineas and abs(palabra["top"] - lineas[-1][0]["top"]) <= TOLERANCIA_LINEA_PT:
            lineas[-1].append(palabra)
        else:
            lineas.append([palabra])
    return lineas


def _bloques_de_texto(pagina: Any, tablas: list[Any]) -> list[tuple[str, Caja, TipoBloque]]:
    cajas = [tuple(t.bbox) for t in tablas]
    palabras = [w for w in pagina.extract_words() if not _dentro(w, cajas)]
    resultado: list[tuple[str, Caja, TipoBloque]] = []
    for linea in _lineas(palabras):
        ordenada = sorted(linea, key=lambda w: w["x0"])
        caja = Caja(
            min(w["x0"] for w in ordenada),
            min(w["top"] for w in ordenada),
            max(w["x1"] for w in ordenada),
            max(w["bottom"] for w in ordenada),
        )
        resultado.append((" ".join(w["text"] for w in ordenada), caja, "texto"))
    return resultado


def _filas_de_tabla(tablas: list[Any]) -> list[tuple[str, Caja, TipoBloque]]:
    resultado: list[tuple[str, Caja, TipoBloque]] = []
    for tabla in tablas:
        for fila, celdas in zip(tabla.rows, tabla.extract(), strict=True):
            textos = [_normalizar(c) for c in celdas]
            if not any(textos):
                continue
            x0, top, x1, bottom = fila.bbox
            resultado.append((SEPARADOR_CELDAS.join(textos), Caja(x0, top, x1, bottom), "fila_tabla"))
    return resultado


def _leer_pagina(pagina: Any) -> Pagina:
    numero = int(pagina.page_number)
    if not _tiene_texto(pagina):
        return Pagina(numero, True, [])
    tablas = pagina.find_tables(AJUSTES_TABLA)
    encontrados = _bloques_de_texto(pagina, tablas) + _filas_de_tabla(tablas)
    encontrados.sort(key=lambda b: (b[1].y0, b[1].x0))
    bloques = [Bloque(texto, numero, caja, tipo, orden) for orden, (texto, caja, tipo) in enumerate(encontrados)]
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
