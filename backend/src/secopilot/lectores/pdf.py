"""Lector de PDF con pdfplumber (ADR-005, FR-05): bloques de texto con página, caja y orden.

Fuera de una tabla un bloque es una línea de texto (palabras agrupadas por `top` con tolerancia de 3 pt); dentro de una
tabla con bordes, una fila (celdas unidas con ` | `). Los bloques de una página van mezclados, de arriba abajo y, a
igualdad de `top`, de izquierda a derecha, salvo el texto girado. Una página sin ningún carácter imprimible
`requiere_ocr` y no tiene bloques. Las cajas están en puntos PDF con el origen arriba a la izquierda: `y0` es el `top` y
`y1` el `bottom`.

El texto girado se lee como se vería al girar la hoja. Cada dirección conserva su propio orden de lectura. Manda
la que tiene más líneas, y los párrafos de las otras se intercalan enteros donde empiezan. Las filas de
una tabla son siempre las de la página tal como se ve, aunque el texto de sus celdas vaya en vertical (la matriz de
riesgos de un pliego tiene una fila por riesgo). Las cajas son las de la página sin girar.
"""

from bisect import bisect
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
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


Encontrado = tuple[str, Caja, TipoBloque]  # un bloque al que aún le falta el orden


def _normalizar(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _tiene_texto(pagina: Any) -> bool:
    return any(_imprimible(c) for c in pagina.chars)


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


def _bloques_de_texto(vista: _Vista, tablas: list[Any], partir: bool) -> list[Encontrado]:
    """Las líneas de la vista que quedan fuera de las tablas, en orden y con su caja en la página sin girar.

    Con `partir`, los rótulos lejanos de una misma línea son bloques distintos.
    """
    cajas = [vista.desde_pagina(Caja(*t.bbox)) for t in tablas]
    palabras = [w for w in extract_words(vista.caracteres) if not _dentro(w, cajas)]
    resultado: list[Encontrado] = []
    for linea in _lineas(palabras):
        ordenada = sorted(linea, key=lambda w: w["x0"])
        for trozo in _rotulos(ordenada) if partir else [ordenada]:
            caja = Caja(
                min(w["x0"] for w in trozo),
                min(w["top"] for w in trozo),
                max(w["x1"] for w in trozo),
                max(w["bottom"] for w in trozo),
            )
            resultado.append((" ".join(w["text"] for w in trozo), vista.a_pagina(caja), "texto"))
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


def _ancho(bloques: list[Encontrado], vista: _Vista) -> tuple[float, float]:
    cajas = [vista.desde_pagina(b[1]) for b in bloques]
    return min(c.x0 for c in cajas), max(c.x1 for c in cajas)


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


def _ordenar(textos: list[tuple[_Vista, list[Encontrado]]], tablas: list[list[Encontrado]]) -> list[Encontrado]:
    """Todos los bloques en orden de lectura. Cada dirección del texto conserva su propio orden.

    La primera de `textos` es la principal y marca, con las tablas, el hilo de la página. Las otras se intercalan donde
    empieza cada párrafo, sin adelantar a los que tiene encima en su misma dirección.
    """
    (principal, propios), *resto = textos

    def posicion(bloque: Encontrado) -> tuple[float, float]:
        caja = principal.desde_pagina(bloque[1])
        return caja.y0, caja.x0

    hilo = [(posicion(b), b) for b in propios]
    for filas in tablas:
        if principal.giro == 0:
            hilo += [(posicion(b), b) for b in filas]
        else:  # las filas van como se ve la página y el texto no: la tabla entera va donde empieza
            hilo += [(min(posicion(f) for f in filas), b) for b in filas]
    hilo.sort(key=lambda b: b[0])  # estable: las filas de una tabla conservan su orden
    posiciones = [p for p, _ in hilo]
    huecos: list[list[Encontrado]] = [[] for _ in range(len(hilo) + 1)]  # lo que va antes de cada bloque, y al final
    for vista, bloques in resto:
        # El texto derecho va línea a línea, como siempre: agruparlo cambiaría el orden de dos columnas.
        grupos = _parrafos(bloques, vista) if vista.giro else [[b] for b in bloques]
        puestos: list[tuple[float, float, int]] = []
        for grupo in grupos:
            x0, x1 = _ancho(grupo, vista)
            encima = [h for desde, hasta, h in puestos if vista.giro == 0 or (x0 < hasta and desde < x1)]
            hueco = max([bisect(posiciones, min(posicion(b) for b in grupo)), *encima])
            huecos[hueco] += grupo
            puestos.append((x0, x1, hueco))
    ordenados = [b for antes, (_, propio) in zip(huecos, hilo, strict=False) for b in (*antes, propio)]
    return ordenados + huecos[-1]


def _filas_de_tabla(vistas: list[_Vista], tablas: list[Any]) -> list[list[Encontrado]]:
    """Las filas de cada tabla que tiene algún texto."""
    resultado: list[list[Encontrado]] = []
    for tabla in tablas:
        filas: list[Encontrado] = []
        for fila in tabla.rows:
            # Buscar cada celda solo en su fila: en toda la página, una tabla grande tarda varias veces más.
            de_la_fila = [vista.recortada(Caja(*fila.bbox)) for vista in vistas]
            textos = ["" if celda is None else _texto_de_celda(Caja(*celda), de_la_fila) for celda in fila.cells]
            if any(textos):
                filas.append((SEPARADOR_CELDAS.join(textos), Caja(*fila.bbox), "fila_tabla"))
        if filas:
            resultado.append(filas)
    return resultado


def _giro_principal(vistas: list[_Vista], tablas: list[Any]) -> int:
    """La dirección con más líneas, que es la que ordena la página. Con las mismas, la del texto derecho.

    Cuenta líneas y no caracteres, para que no mande un sello largo. Las filas de las tablas cuentan como derechas, porque
    se leen así aunque sus celdas vayan en vertical.
    """
    lineas = Counter({0: sum(len(tabla.rows) for tabla in tablas)})
    for vista in vistas:
        lineas[vista.giro] += len(_bloques_de_texto(vista, tablas, partir=False))
    return max(lineas, key=lambda giro: (lineas[giro], giro == 0))


def _leer_pagina(pagina: Any) -> Pagina:
    numero = int(pagina.page_number)
    if not _tiene_texto(pagina):
        return Pagina(numero, True, [])
    tablas = pagina.find_tables(AJUSTES_TABLA)
    usados = Counter(_giro(c) for c in pagina.chars if _imprimible(c))
    vistas = [
        _Vista([_girar_caracter(c, giro) for c in pagina.chars if _giro(c) == giro], giro)
        for giro, _ in usados.most_common()
    ]
    principal = _giro_principal(vistas, tablas)
    textos = [(v, _bloques_de_texto(v, tablas, partir=v.giro not in (0, principal))) for v in vistas]
    if principal not in usados:
        textos.append((_Vista([], principal), []))
    textos.sort(key=lambda t: t[0].giro != principal)
    encontrados = _ordenar(textos, _filas_de_tabla(vistas, tablas))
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
