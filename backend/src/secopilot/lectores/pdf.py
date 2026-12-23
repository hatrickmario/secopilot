"""Lector de PDF con pdfplumber (ADR-005, FR-05): bloques de texto con página, caja y orden.

Fuera de una tabla un bloque es una línea de texto (palabras agrupadas por `top` con tolerancia de 3 pt); dentro de una
tabla con bordes, una fila (celdas unidas con ` | `). Los bloques de una página van mezclados, de arriba abajo y, a
igualdad de `top`, de izquierda a derecha. Una página sin ningún carácter imprimible `requiere_ocr` y no tiene bloques.

El texto en diagonal (una marca de agua: entre 15 y 75 grados respecto a la horizontal o la vertical) se aparta antes de
leer lo demás, así que sus letras no entran en líneas ni en celdas ni cuentan para saber si la página tiene texto. Sale en
bloques `marca_agua`, uno por línea de base, después de todos los de la página. Una página con solo marcas `requiere_ocr`
y conserva esos bloques.

Las cajas están en puntos PDF con el origen arriba a la izquierda: `y0` es el `top` y `y1` el `bottom`.

El texto girado se lee como se vería al girar la hoja: cada párrafo va entero donde empieza, en su orden de lectura, y no
cambia el orden del texto derecho ni de las tablas. Las filas de una tabla son siempre las de la página tal como se ve,
aunque el texto de sus celdas vaya en vertical (la matriz de riesgos de un pliego tiene una fila por riesgo). Las cajas
son las de la página sin girar.
"""

from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from math import atan2, cos, degrees, hypot, radians
from typing import Any, Literal

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException
from pdfplumber.utils.exceptions import PdfminerException
from pdfplumber.utils.text import extract_text, extract_words

TOLERANCIA_LINEA_PT = 3.0
SEPARACION_MAXIMA_LINEAS = 1.5  # en alturas de línea; con más hueco es otro párrafo
SEPARACION_MAXIMA_PALABRAS = 5.0  # en alturas de línea y solo en texto girado; con más hueco es otro rótulo
SEPARADOR_CELDAS = " | "
# Grados respecto a la horizontal o la vertical, extremos incluidos (marcas-de-agua, respuesta 1).
DIAGONAL_DESDE = 15.0
DIAGONAL_HASTA = 75.0
# Dos caracteres en diagonal son de la misma línea de base si avanzan casi igual y distan poco en perpendicular.
COSENO_MISMA_DIRECCION = cos(radians(1))
DISTANCIA_LINEA_BASE_PT = 3.0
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

TipoBloque = Literal["texto", "fila_tabla", "marca_agua"]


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


Encontrado = tuple[str, Caja, TipoBloque]  # un bloque al que aún le falta el orden


def _normalizar(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _imprimible(caracter: dict[str, Any]) -> bool:
    return bool(caracter["text"].strip()) and caracter["text"].isprintable()


def _giro(caracter: dict[str, Any]) -> int:
    """Grados (0, 90, 180 o 270) que hay que girar la hoja a la derecha para leer el carácter."""
    a, b = caracter["matrix"][:2]  # hacia dónde avanza el texto, con `b` hacia arriba
    if caracter["adv"] < 0:  # un cuerpo de letra negativo lo hace avanzar al revés
        a, b = -a, -b
    if abs(b) > abs(a):
        return 90 if b > 0 else 270
    return 0 if a >= 0 else 180


def _es_diagonal(caracter: dict[str, Any]) -> bool:
    """Si avanza en diagonal en la página tal como se ve (`matrix` ya incluye `/Rotate`)."""
    a, b = caracter["matrix"][:2]
    # El redondeo absorbe el error de la matriz: un texto a 15 grados exactos puede llegar como 14,99999.
    return DIAGONAL_DESDE <= round(degrees(atan2(b, a)) % 90, 2) <= DIAGONAL_HASTA


def _avance(caracter: dict[str, Any]) -> tuple[float, float]:
    """El vector unitario hacia el que se escribe, con la `y` hacia arriba."""
    a, b = caracter["matrix"][:2]
    largo = hypot(a, b) if caracter["adv"] >= 0 else -hypot(a, b)
    return a / largo, b / largo


def _en_linea_base(caracter: dict[str, Any], primero: dict[str, Any]) -> bool:
    (ux, uy), (vx, vy) = _avance(primero), _avance(caracter)
    dx = caracter["matrix"][4] - primero["matrix"][4]
    dy = caracter["matrix"][5] - primero["matrix"][5]
    return ux * vx + uy * vy >= COSENO_MISMA_DIRECCION and abs(ux * dy - uy * dx) <= DISTANCIA_LINEA_BASE_PT


def _texto_en_diagonal(linea: list[dict[str, Any]]) -> str:
    """Los caracteres en el orden de escritura, con un espacio donde el hueco supera media anchura del anterior."""
    ux, uy = _avance(linea[0])
    partes: list[str] = []
    fin: float | None = None
    media_anchura = 0.0
    for inicio, caracter in sorted(
        ((ux * c["matrix"][4] + uy * c["matrix"][5], c) for c in linea), key=lambda par: par[0]
    ):
        if fin is not None and inicio - fin > media_anchura:
            partes.append(" ")
        partes.append(caracter["text"] if caracter["text"].isprintable() else " ")
        ancho = abs(caracter["adv"]) * hypot(*caracter["matrix"][:2])
        fin, media_anchura = inicio + ancho, ancho / 2
    return _normalizar("".join(partes))


def _marcas_de_agua(caracteres: list[dict[str, Any]]) -> list[Encontrado]:
    """Un bloque por cada línea de base de los caracteres en diagonal, de arriba abajo."""
    lineas: list[list[dict[str, Any]]] = []
    for caracter in caracteres:
        for linea in lineas:
            if _en_linea_base(caracter, linea[0]):
                linea.append(caracter)
                break
        else:
            lineas.append([caracter])
    resultado: list[Encontrado] = []
    for linea in lineas:
        visibles = [c for c in linea if _imprimible(c)]
        if not visibles:
            continue
        caja = Caja(
            min(c["x0"] for c in visibles),
            min(c["top"] for c in visibles),
            max(c["x1"] for c in visibles),
            max(c["bottom"] for c in visibles),
        )
        resultado.append((_texto_en_diagonal(linea), caja, "marca_agua"))
    return sorted(resultado, key=_posicion)


def _girar_caja(caja: Caja, giro: int) -> Caja:
    """La caja después de girar la hoja `giro` grados a la derecha alrededor del origen de coordenadas.

    Las coordenadas pueden quedar negativas: solo sirven para comparar dentro de la misma vista y para deshacer el giro.
    """
    if giro == 90:
        return Caja(-caja.y1, caja.x0, -caja.y0, caja.x1)
    if giro == 180:
        return Caja(-caja.x1, -caja.y1, -caja.x0, -caja.y0)
    if giro == 270:
        return Caja(caja.y0, -caja.x1, caja.y1, -caja.x0)
    return caja


def _girar_caracter(caracter: dict[str, Any], giro: int) -> dict[str, Any]:
    """El carácter visto, ya derecho, al girar la hoja `giro` grados a la derecha."""
    caja = _girar_caja(Caja(caracter["x0"], caracter["top"], caracter["x1"], caracter["bottom"]), giro)
    return caracter | {
        "x0": caja.x0,
        "x1": caja.x1,
        "top": caja.y0,
        "doctop": caja.y0,  # basta para ordenar: cada página se lee por separado
        "bottom": caja.y1,
        "upright": True,
    }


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
    """La página girada `giro` grados a la derecha, con solo el texto que así queda derecho."""

    caracteres: list[dict[str, Any]]
    giro: int

    def desde_pagina(self, caja: Caja) -> Caja:
        return _girar_caja(caja, self.giro)

    def a_pagina(self, caja: Caja) -> Caja:
        return _girar_caja(caja, -self.giro % 360)

    def recortada(self, caja: Caja) -> "_Vista":
        """La vista con solo los caracteres de esa caja de la página."""
        propia = self.desde_pagina(caja)
        return _Vista([c for c in self.caracteres if _en_celda(c, propia)], self.giro)


def _rotulos(linea: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Las palabras de una línea girada, separadas donde hay un hueco grande: son textos alineados en un margen."""
    rotulos = [linea[:1]]
    for anterior, palabra in pairwise(linea):
        if palabra["x0"] - anterior["x1"] > SEPARACION_MAXIMA_PALABRAS * (palabra["bottom"] - palabra["top"]):
            rotulos.append([])
        rotulos[-1].append(palabra)
    return rotulos


def _sola(lineas: list[list[dict[str, Any]]], n: int) -> bool:
    """Si la línea no tiene otra justo encima ni debajo. Si la tiene, un hueco puede separar una etiqueta de su valor."""
    alto = lineas[n][0]["bottom"] - lineas[n][0]["top"]
    vecinas = [(lineas[n - 1], lineas[n])] if n else []
    vecinas += [(lineas[n], lineas[n + 1])] if n + 1 < len(lineas) else []
    return all(abajo[0]["top"] - arriba[0]["bottom"] > SEPARACION_MAXIMA_LINEAS * alto for arriba, abajo in vecinas)


def _bloques_de_texto(vista: _Vista, tablas: list[Any]) -> list[Encontrado]:
    """Las líneas de la vista que quedan fuera de las tablas, en orden y con su caja en la página sin girar."""
    cajas = [vista.desde_pagina(Caja(*t.bbox)) for t in tablas]
    palabras = [w for w in extract_words(vista.caracteres) if not _dentro(w, cajas)]
    lineas = [sorted(linea, key=lambda w: w["x0"]) for linea in _lineas(palabras)]
    if vista.giro:
        lineas = [
            trozo for n, linea in enumerate(lineas) for trozo in (_rotulos(linea) if _sola(lineas, n) else [linea])
        ]
    resultado: list[Encontrado] = []
    for linea in lineas:
        caja = Caja(
            min(w["x0"] for w in linea),
            min(w["top"] for w in linea),
            max(w["x1"] for w in linea),
            max(w["bottom"] for w in linea),
        )
        resultado.append((" ".join(w["text"] for w in linea), vista.a_pagina(caja), "texto"))
    return resultado


def _en_celda(caracter: dict[str, Any], celda: Caja) -> bool:
    """Como pdfplumber: el centro del carácter, sin contar los bordes derecho e inferior (son de la celda vecina)."""
    centro_x = (caracter["x0"] + caracter["x1"]) / 2
    centro_y = (caracter["top"] + caracter["bottom"]) / 2
    return bool(celda.x0 <= centro_x < celda.x1 and celda.y0 <= centro_y < celda.y1)


def _texto_de_celda(celda: Caja, vistas: list[_Vista]) -> str:
    """El texto de una celda; si lo tiene en varias direcciones, primero el de la más usada en la página."""
    textos = [extract_text(vista.recortada(celda).caracteres) for vista in vistas]
    return _normalizar(" ".join(textos))


def _posicion(bloque: Encontrado) -> tuple[float, float]:
    return bloque[1].y0, bloque[1].x0


def _parrafos(lineas: list[Encontrado], vista: _Vista) -> list[list[Encontrado]]:
    """Las líneas de la vista agrupadas en párrafos: cada una va con la que tiene justo encima, si la hay."""
    parrafos: list[list[Encontrado]] = []
    for linea in lineas:
        caja = vista.desde_pagina(linea[1])
        for parrafo in parrafos:
            ultima = vista.desde_pagina(parrafo[-1][1])
            cerca = caja.y0 - ultima.y1 <= SEPARACION_MAXIMA_LINEAS * (caja.y1 - caja.y0)
            if cerca and caja.x0 < ultima.x1 and ultima.x0 < caja.x1:
                parrafo.append(linea)
                break
        else:
            parrafos.append([linea])
    return parrafos


def _ordenar(derechos: list[Encontrado], girados: list[tuple[_Vista, list[Encontrado]]]) -> list[Encontrado]:
    """Todos los bloques en orden de lectura.

    El texto derecho y las filas de las tablas van por su posición, haya o no texto girado. Cada párrafo girado se
    intercala entero donde empieza en la página, pero nunca antes que los que tiene encima al girar la hoja. Si hay más
    líneas giradas que derechas no son sellos sueltos, sino el texto de la página, y conservan todas su orden.
    """
    ordenados = [(_posicion(b), b) for b in derechos]
    for vista, bloques in girados:
        es_el_texto = len(bloques) > len(derechos)
        puestos: list[tuple[float, float, tuple[float, float]]] = []
        for parrafo in _parrafos(bloques, vista):
            cajas = [vista.desde_pagina(b[1]) for b in parrafo]
            x0, x1 = min(c.x0 for c in cajas), max(c.x1 for c in cajas)
            encima = [posicion for desde, hasta, posicion in puestos if es_el_texto or (x0 < hasta and desde < x1)]
            posicion = max([min(_posicion(b) for b in parrafo), *encima])
            puestos.append((x0, x1, posicion))
            ordenados += [(posicion, b) for b in parrafo]
    ordenados.sort(key=lambda b: b[0])  # estable: las líneas de un párrafo conservan su orden
    return [b for _, b in ordenados]


def _filas_de_tabla(vistas: list[_Vista], tablas: list[Any]) -> list[Encontrado]:
    resultado: list[Encontrado] = []
    for tabla in tablas:
        for fila in tabla.rows:
            # Buscar cada celda solo en su fila: en toda la página, una tabla grande tarda varias veces más.
            de_la_fila = [vista.recortada(Caja(*fila.bbox)) for vista in vistas]
            textos = ["" if celda is None else _texto_de_celda(Caja(*celda), de_la_fila) for celda in fila.cells]
            if not any(textos):
                continue
            resultado.append((SEPARADOR_CELDAS.join(textos), Caja(*fila.bbox), "fila_tabla"))
    return resultado


def _encontrados(pagina: Any, caracteres: list[dict[str, Any]]) -> list[Encontrado]:
    """Las líneas y filas de tabla que forman `caracteres`, que no incluyen los que van en diagonal."""
    giros = [giro for giro, _ in Counter(_giro(c) for c in caracteres if _imprimible(c)).most_common()]
    vistas = [_Vista([_girar_caracter(c, giro) for c in caracteres if _giro(c) == giro], giro) for giro in giros]
    tablas = pagina.find_tables(AJUSTES_TABLA)
    textos = [(vista, _bloques_de_texto(vista, tablas)) for vista in vistas]
    derechos = [b for vista, bloques in textos if vista.giro == 0 for b in bloques] + _filas_de_tabla(vistas, tablas)
    return _ordenar(derechos, [(vista, bloques) for vista, bloques in textos if vista.giro != 0])


def _leer_pagina(pagina: Any) -> Pagina:
    numero = int(pagina.page_number)
    rectos: list[dict[str, Any]] = []
    diagonales: list[dict[str, Any]] = []
    for caracter in pagina.chars:
        (diagonales if _es_diagonal(caracter) else rectos).append(caracter)
    requiere_ocr = not any(_imprimible(c) for c in rectos)
    encontrados = [] if requiere_ocr else _encontrados(pagina, rectos)
    encontrados += _marcas_de_agua(diagonales)
    bloques = [Bloque(texto, numero, caja, tipo, orden) for orden, (texto, caja, tipo) in enumerate(encontrados)]
    return Pagina(numero, requiere_ocr, bloques)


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
