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

La excepción es la hoja girada sin `/Rotate` (EBI-135): si todo el texto de fuera de las tablas está girado igual, y el
de dentro en su mayoría también, la página se lee entera en la orientación del texto.

Qué bordes forman una tabla lo decide `lectores.bordes` (un fondo que no se ve no es un borde), y un recuadro en el que
ninguna fila tiene más de una celda con texto se lee como texto. Los trazos que se pisan se leen enteros, uno detrás de
otro (`lectores.trazos`).

Cada tabla pasa por `lectores.tablas`: un bloque `encabezado` y uno `fila_tabla` por registro, con sus pares. La primera
tabla de una página hereda el encabezado de la última de la anterior solo si la continúa (`lectores.continuacion`), y
una fila de rótulos sola al final de una página pasa a encabezado de la tabla que la sigue. Cada valor lleva el rótulo
que tiene encima; dos verticales a 6 pt o menos sin texto entre ellas son la misma. Las celdas combinadas en horizontal repiten
su texto solo en las filas de encabezado; si una columna no tiene borde en una fila pero sus textos quedan claramente a
un lado y a otro, se separan.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from io import BytesIO
from itertools import pairwise
from math import atan2, cos, degrees, hypot, radians
from typing import Any, NamedTuple

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException
from pdfplumber.utils.exceptions import PdfminerException
from pdfplumber.utils.text import extract_text, extract_words

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.bordes import buscar_tablas, trazos_dibujados
from secopilot.lectores.comun import (
    BloqueLeido,
    Caja,
    Geometria,
    Lectura,
    LecturaFallida,
    Linea,
    Pendiente,
    Rotulo,
    TablaDePagina,
    Unidad,
)
from secopilot.lectores.continuacion import (
    MARGEN_DE_PAGINA,
    alinear,
    anterior_que_sigue,
    puede_ser_resto,
    rotulo_de,
    rotulo_sobre,
    se_repite,
)
from secopilot.lectores.huecos import en_celda, huecos_con_texto
from secopilot.lectores.tablas import (
    SEPARADOR_CELDAS,
    Celda,
    TablaNormalizada,
    bloques_de_tabla,
    encabezado_para_seguir,
    es_rotulo,
    normalizar_tabla,
)
from secopilot.lectores.trazos import REAL, separar_trazos

TOLERANCIA_LINEA_PT = 3.0
SEPARACION_MAXIMA_LINEAS = 1.5  # en alturas de línea; con más hueco es otro párrafo
SEPARACION_MAXIMA_PALABRAS = 5.0  # en alturas de línea y solo en texto girado; con más hueco es otro rótulo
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

# Más que esto, en puntos, y una celda ocupa la columna de al lado.
HOLGURA_COLUMNA = 0.5
# Dos verticales a esto o menos, sin texto entre ellas, salen de un desfase de líneas.
DESFASE_COLUMNAS_PT = 6.01
# Dos tramos de una vertical a esto o menos son la misma línea, y un borde de este ancho o menos es vertical.
HOLGURA_TRAMOS_PT = 1.0


class Encontrado(NamedTuple):
    """Un bloque al que aún le falta el orden. `sitio` completa su localizador dentro de la página."""

    texto: str
    caja: Caja
    tipo: TipoBloque
    texto_extraccion: str | None = None
    sitio: str = ""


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
        resultado.append(Encontrado(_texto_en_diagonal(linea), caja, TipoBloque.marca_agua))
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


def _dentro_caja(caja: Caja, cajas: list[Caja]) -> bool:
    """Si el centro de `caja` cae en alguna de `cajas`."""
    centro_x = (caja.x0 + caja.x1) / 2
    centro_y = (caja.y0 + caja.y1) / 2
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
        return _Vista([c for c in self.caracteres if en_celda(c, propia)], self.giro)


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


def _palabras(caracteres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Las palabras, con los trazos pisados enteros. `caja` es la de la vista; `x0` y `top` solo sirven para ordenar."""
    palabras: list[dict[str, Any]] = []
    for palabra in extract_words(separar_trazos(caracteres), return_chars=True):
        reales = [c.get(REAL, c) for c in palabra["chars"]]
        palabra["caja"] = _union([Caja(c["x0"], c["top"], c["x1"], c["bottom"]) for c in reales])
        palabras.append(palabra)
    return palabras


def _bloques_de_texto(vista: _Vista, tablas: list[Any], en_tablas: set[int]) -> list[Encontrado]:
    """Las líneas de la vista que quedan fuera de las tablas, en orden y con su caja en la página sin girar."""
    cajas = [vista.desde_pagina(Caja(*t.bbox)) for t in tablas]
    todas = _palabras(vista.caracteres)
    palabras = [w for w in todas if not _dentro_caja(w["caja"], cajas)]
    # Una palabra que cae dentro de una tabla la dan sus celdas; lo que de ella no está en ninguna sale como texto.
    leidos = en_tablas | {id(c.get(REAL, c)) for w in palabras for c in w["chars"]}
    de_tabla = {id(c.get(REAL, c)) for w in todas if _dentro_caja(w["caja"], cajas) for c in w["chars"]}
    sin_celda = de_tabla - leidos
    sueltos = [c for c in vista.caracteres if _imprimible(c) and id(c) in sin_celda]
    lineas = [sorted(linea, key=lambda w: w["x0"]) for linea in _lineas(palabras)]
    if vista.giro:
        lineas = [
            trozo for n, linea in enumerate(lineas) for trozo in (_rotulos(linea) if _sola(lineas, n) else [linea])
        ]
    if sueltos:
        lineas += [sorted(linea, key=lambda w: w["x0"]) for linea in _lineas(_palabras(sueltos))]
        lineas.sort(key=lambda linea: (linea[0]["top"], linea[0]["x0"]))
    resultado: list[Encontrado] = []
    for linea in lineas:
        caja = _union([w["caja"] for w in linea])
        resultado.append(Encontrado(" ".join(w["text"] for w in linea), vista.a_pagina(caja), TipoBloque.texto))
    return resultado


def _texto_de_celda(celda: Caja, vistas: list[_Vista]) -> str:
    """El texto de una celda; si lo tiene en varias direcciones, primero el de la más usada en la página."""
    textos = [extract_text(separar_trazos(vista.recortada(celda).caracteres)) for vista in vistas]
    return _normalizar(" ".join(textos))


def _posicion(bloque: Encontrado) -> tuple[float, float]:
    return bloque.caja.y0, bloque.caja.x0


def _parrafos(lineas: list[Encontrado], vista: _Vista) -> list[list[Encontrado]]:
    """Las líneas de la vista agrupadas en párrafos: cada una va con la que tiene justo encima, si la hay."""
    parrafos: list[list[Encontrado]] = []
    for linea in lineas:
        caja = vista.desde_pagina(linea.caja)
        for parrafo in parrafos:
            ultima = vista.desde_pagina(parrafo[-1].caja)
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
            cajas = [vista.desde_pagina(b.caja) for b in parrafo]
            x0, x1 = min(c.x0 for c in cajas), max(c.x1 for c in cajas)
            encima = [posicion for desde, hasta, posicion in puestos if es_el_texto or (x0 < hasta and desde < x1)]
            posicion = max([min(_posicion(b) for b in parrafo), *encima])
            puestos.append((x0, x1, posicion))
            ordenados += [(posicion, b) for b in parrafo]
    ordenados.sort(key=lambda b: b[0])  # estable: las líneas de un párrafo conservan su orden
    return [b for _, b in ordenados]


def _en_negrita(caracteres: list[dict[str, Any]]) -> bool:
    visibles = [c for c in caracteres if _imprimible(c)]
    return bool(visibles) and all("bold" in str(c.get("fontname", "")).lower() for c in visibles)


def _separa(caracteres: list[dict[str, Any]], x: float) -> bool:
    """Si la vertical `x` deja texto a los dos lados sin tocar ningún carácter y con un hueco mayor que la letra."""
    if any(c["x0"] < x < c["x1"] for c in caracteres):
        return False
    visibles = [c for c in caracteres if _imprimible(c)]
    antes = [c["x1"] for c in visibles if c["x1"] <= x]
    despues = [c["x0"] for c in visibles if c["x0"] >= x]
    if not antes or not despues:
        return False
    return bool(min(despues) - max(antes) > max(c["bottom"] - c["top"] for c in visibles))


def _union(cajas: list[Caja]) -> Caja:
    return Caja(min(c.x0 for c in cajas), min(c.y0 for c in cajas), max(c.x1 for c in cajas), max(c.y1 for c in cajas))


@dataclass(frozen=True)
class _Rejilla:
    """Las celdas de una tabla por fila y columna, con sus cajas en las coordenadas de la vista en que se lee.

    `repetidas` son las posiciones que ocupa una celda combinada además de la primera, con su mismo texto. `leidos` es
    el `id` de cada carácter de las vistas que está en alguna celda.
    """

    celdas: list[list[Celda]]
    cajas: list[list[Caja | None]]
    filas: list[Caja]
    repetidas: set[tuple[int, int]]
    leidos: set[int] = field(default_factory=set)
    limites: list[float] = field(default_factory=list)  # las verticales que separan las columnas, con los dos bordes


def _visibles(vistas: list[_Vista], principal: _Vista, bbox: Caja) -> list[dict[str, Any]]:
    """Los caracteres de la tabla, en las coordenadas de la vista `principal`."""
    visibles: list[dict[str, Any]] = []
    for vista in vistas:
        for c in vista.recortada(bbox).caracteres:
            caja = principal.desde_pagina(vista.a_pagina(Caja(c["x0"], c["top"], c["x1"], c["bottom"])))
            visibles.append({"text": c["text"], "x0": caja.x0, "top": caja.y0, "x1": caja.x1, "bottom": caja.y1})
    return visibles


def _sin_desfases(cajas: list[Caja], visibles: list[dict[str, Any]]) -> list[Caja]:
    """Las celdas con las verticales que solo se distinguen por un desfase llevadas a una.

    Como entre ellas no hay texto, cada carácter sigue en la misma celda. La que queda sin ancho desaparece.
    """
    centros = [(c["x0"] + c["x1"]) / 2 for c in visibles if c["text"].strip()]
    bordes = sorted({x for c in cajas for x in (c.x0, c.x1)})
    unida: dict[float, float] = {}
    base = bordes[0]
    for x in bordes:
        if x - base > DESFASE_COLUMNAS_PT or any(base <= centro < x for centro in centros):
            base = x
        unida[x] = base
    return [Caja(unida[c.x0], c.y0, unida[c.x1], c.y1) for c in cajas if unida[c.x0] < unida[c.x1]]


def _rejilla(tabla: Any, vistas: list[_Vista], principal: _Vista) -> _Rejilla:
    cajas = [principal.desde_pagina(Caja(*celda)) for celda in tabla.cells]
    visibles = _visibles(vistas, principal, Caja(*tabla.bbox))
    cajas = _sin_desfases(cajas, visibles)
    columnas = sorted({c.x0 for c in cajas})
    huecos = huecos_con_texto(cajas, visibles)
    rejilla = _Rejilla([], [], [], set(), limites=[*columnas, max(c.x1 for c in cajas)])
    for fila, arriba in enumerate(sorted({c.y0 for c in cajas})):
        propias = sorted((c for c in cajas if c.y0 == arriba), key=lambda c: c.x0)
        de_hueco = [h for h in huecos if h.arriba == arriba]
        caja_fila = _union(propias + [h.caja for h in de_hueco])
        # Buscar cada celda solo en su fila: en toda la página, una tabla grande tarda varias veces más.
        de_la_fila = [vista.recortada(principal.a_pagina(caja_fila)) for vista in vistas]
        vacia = Celda("")
        celdas = [vacia] * len(columnas)
        puestas: list[Caja | None] = [None] * len(columnas)
        escritas: list[tuple[Celda, set[int]]] = []  # cada celda, con los caracteres que se le leyeron
        for caja in propias:
            en_pagina = principal.a_pagina(caja)
            dentro = [(v.giro, v.recortada(en_pagina).caracteres) for v in de_la_fila]
            derechos = [c for giro, cs in dentro if giro == principal.giro for c in cs]
            primera = columnas.index(caja.x0)
            fin = primera + 1
            while fin < len(columnas) and columnas[fin] < caja.x1 - HOLGURA_COLUMNA:
                fin += 1
            cortes: list[int] = []
            if not any(_imprimible(c) for giro, cs in dentro if giro != principal.giro for c in cs):
                cortes = [i for i in range(primera + 1, fin) if _separa(derechos, columnas[i])]
            for desde, hasta in pairwise([primera, *cortes, fin]):
                derecha = caja.x1 if hasta == fin else columnas[hasta]
                trozo = Caja(columnas[desde], caja.y0, derecha, caja.y1)
                zona = principal.a_pagina(trozo)
                de_la_celda = [c for v in de_la_fila for c in v.recortada(zona).caracteres]
                celda = Celda(_texto_de_celda(zona, de_la_fila), negrita=_en_negrita(de_la_celda), abarca=hasta - desde)
                escritas.append((celda, {id(c) for c in de_la_celda}))
                puestas[desde] = trozo
                celdas[desde:hasta] = [celda] * (hasta - desde)
        for hueco in de_hueco:
            zona = principal.a_pagina(hueco.caja)
            # Sin lo que ya está en una celda: una combinada de una fila anterior puede asomar en el hueco.
            ya = {i for _, ids in escritas for i in ids} | rejilla.leidos
            libres = [_Vista([c for c in v.recortada(zona).caracteres if id(c) not in ya], v.giro) for v in de_la_fila]
            celda = Celda(
                _normalizar(" ".join(extract_text(separar_trazos(v.caracteres)) for v in libres)),
                negrita=_en_negrita([c for v in libres for c in v.caracteres]),
                abarca=hueco.hasta - hueco.desde,
            )
            escritas.append((celda, {id(c) for v in libres for c in v.caracteres}))
            puestas[hueco.desde] = hueco.caja
            celdas[hueco.desde : hueco.hasta] = [celda] * (hueco.hasta - hueco.desde)
        # Con celdas irregulares una puede quedar tapada por otra: su texto no cuenta como leído y saldrá como texto.
        puesta: set[int] = set()
        for columna, celda in enumerate(celdas):
            if id(celda) in puesta:
                rejilla.repetidas.add((fila, columna))
            elif celda is not vacia:
                puesta.add(id(celda))
        rejilla.leidos.update(i for celda, ids in escritas if id(celda) in puesta for i in ids)
        rejilla.celdas.append(celdas)
        rejilla.cajas.append(puestas)
        rejilla.filas.append(caja_fila)
    return rejilla


def _sin_repetir(tabla: TablaNormalizada, repetidas: set[tuple[int, int]]) -> TablaNormalizada:
    """Los registros sin las repeticiones de sus celdas combinadas: su literal es el de la página."""
    if tabla.orientacion in ("izquierda", "derecha"):
        return tabla
    filas = [
        ["" if (registro, campo) in repetidas else valor for campo, valor in zip(tabla.campos, fila, strict=True)]
        for registro, fila in zip(tabla.registros, tabla.filas, strict=True)
    ]
    return replace(tabla, filas=filas)


@dataclass(frozen=True)
class _Tablas:
    """Los bloques de las tablas de una página, en orden de lectura.

    `recuadros` son las posiciones de las que resultaron ser texto en un recuadro: no dan bloques.
    """

    bloques: list[Encontrado]
    sin_estructura: bool
    encabezado_final: tuple[str, ...] | None
    recuadros: set[int] = field(default_factory=set)
    geometria: Geometria | None = None


def _es_recuadro(rejilla: _Rejilla) -> bool:
    """Si tiene texto y ninguna fila lo tiene en más de una celda (una combinada cuenta como una)."""
    con_texto = [
        sum(bool(c.texto) and (fila, columna) not in rejilla.repetidas for columna, c in enumerate(celdas))
        for fila, celdas in enumerate(rejilla.celdas)
    ]
    return max(con_texto, default=0) == 1


def _envuelve(rejilla: _Rejilla, rejillas: list[_Rejilla]) -> bool:
    """Si es un marco: dentro de él hay otra tabla."""
    marco = _union(rejilla.filas)
    return any(otra is not rejilla and _dentro_caja(_union(otra.filas), [marco]) for otra in rejillas)


def _distintas(rejilla: _Rejilla, fila: int) -> list[tuple[Celda, Caja | None]]:
    """Las celdas de la fila, sin las repeticiones de las combinadas."""
    return [
        (celda, rejilla.cajas[fila][columna])
        for columna, celda in enumerate(rejilla.celdas[fila])
        if (fila, columna) not in rejilla.repetidas
    ]


def _hasta_donde(x: float, desde: float, verticales: list[Caja], sentido: int) -> float:
    """Hasta dónde llega, desde `desde` y hacia abajo (`sentido` 1) o arriba (-1), la vertical `x` sin cortarse."""
    alcance = desde * sentido
    propias = [v for v in verticales if abs(v.x0 - x) <= DESFASE_COLUMNAS_PT]
    tramos = sorted(tuple(sorted((v.y0 * sentido, v.y1 * sentido))) for v in propias)
    for inicio, fin in tramos:
        if inicio <= alcance + HOLGURA_TRAMOS_PT:
            alcance = max(alcance, fin)
    return alcance * sentido


def _alcance(rejilla: _Rejilla, verticales: list[Caja]) -> tuple[float, float]:
    """Desde y hasta dónde siguen dibujadas todas las verticales de la tabla."""
    caja = _union(rejilla.filas)
    return (
        max(_hasta_donde(x, caja.y0, verticales, -1) for x in rejilla.limites),
        min(_hasta_donde(x, caja.y1, verticales, 1) for x in rejilla.limites),
    )


def _de_pagina(rejilla: _Rejilla, principal: _Vista, verticales: list[Caja]) -> TablaDePagina:
    """La posición de la tabla y el texto de sus filas."""
    filas: list[Linea] = []
    con_texto: set[float] = set()
    for n, caja in enumerate(rejilla.filas):
        celdas = [(celda, propia) for celda, propia in _distintas(rejilla, n) if celda.texto]
        if celdas:
            texto = SEPARADOR_CELDAS.join(celda.texto for celda, _ in celdas)
            filas.append(Linea(texto, principal.a_pagina(caja), caja))
        con_texto |= {x for _, propia in celdas if propia is not None for x in (propia.x0, propia.x1)}
    return TablaDePagina(
        0,
        tuple(filas),
        _union(rejilla.filas),
        principal.giro,
        tuple(rejilla.limites),
        tuple(sorted(con_texto)),
        alcance=_alcance(rejilla, verticales),
    )


def _pendiente(rejilla: _Rejilla, principal: _Vista, numero: int) -> Pendiente | None:
    """La fila de rótulos sola, o bajo su título, que puede ser el encabezado de la tabla que siga.

    Todas sus celdas llevan un texto que no es un número, son dos o más y van todas en negrita o ninguna.
    """
    con_texto = [n for n, celdas in enumerate(rejilla.celdas) if any(c.texto for c in celdas)]
    if len(con_texto) not in (1, 2):
        return None
    fila = con_texto[-1]
    celdas = [(celda, caja) for celda, caja in _distintas(rejilla, fila) if caja is not None]
    if len(celdas) < 2 or len({c.negrita for c, _ in celdas}) > 1 or not all(es_rotulo(c.texto) for c, _ in celdas):
        return None
    bloques: list[tuple[str, Caja, str]] = []
    if len(con_texto) == 2:
        titulo = [c for c, _ in _distintas(rejilla, con_texto[0]) if c.texto]
        if len(titulo) != 1 or titulo[0].abarca < len(rejilla.celdas[fila]):
            return None
        caja = principal.a_pagina(rejilla.filas[con_texto[0]])
        bloques.append((titulo[0].texto, caja, f"tabla {numero}, título"))
    texto = SEPARADOR_CELDAS.join(c.texto for c, _ in celdas)
    bloques.append((texto, principal.a_pagina(rejilla.filas[fila]), f"tabla {numero}, encabezado"))
    return Pendiente(tuple(Rotulo(caja.x0, caja.x1, c.texto) for c, caja in celdas), tuple(bloques))


def _rotulos_de_columna(tabla: TablaNormalizada, rejilla: _Rejilla) -> tuple[Rotulo, ...]:
    """Cada rótulo del encabezado con los lados de su celda, la más cercana a los datos si tiene varias filas."""
    rotulos: list[Rotulo] = []
    for columna, texto in zip(tabla.campos, tabla.encabezados, strict=True):
        cajas = [c for i in tabla.lineas_encabezado if (c := rejilla.cajas[i][columna]) is not None]
        if cajas:
            rotulos.append(Rotulo(cajas[-1].x0, cajas[-1].x1, texto))
    return tuple(rotulos)


def _por_registro(tabla: TablaNormalizada, rejilla: _Rejilla, rotulos: tuple[Rotulo, ...]) -> list[list[str]]:
    """Los rótulos de cada registro: el de la celda de encabezado que cada valor tiene encima."""
    resultado: list[list[str]] = []
    for fila in tabla.registros:
        cajas = [rejilla.cajas[fila][columna] for columna in tabla.campos]
        propios = [
            propio if caja is None else rotulo_de(caja, rotulos, propio)
            for caja, propio in zip(cajas, tabla.encabezados, strict=True)
        ]
        valores = tabla.filas[len(resultado)]
        con_valor = [caja if valor else None for caja, valor in zip(cajas, valores, strict=True)]
        for n, caja in enumerate(con_valor):
            if caja is not None and not propios[n]:
                vecinas = [otra for m, otra in enumerate(con_valor) if otra is not None and m != n]
                propios[n] = rotulo_sobre(caja, rotulos, vecinas)
        resultado.append(propios)
    return resultado


class _Seguida(NamedTuple):
    """La tabla normalizada y lo que le viene de la página anterior.

    `anterior` es la tabla a la que continúa y `rotulos`, los que hereda; `encabeza`, que la fila sola de `anterior` pasa
    a ser su encabezado.
    """

    tabla: TablaNormalizada | None
    anterior: TablaDePagina | None = None
    rotulos: tuple[Rotulo, ...] = ()
    encabeza: bool = False


def _continuacion(rejilla: _Rejilla, info: TablaDePagina, actual: Geometria, previa: Geometria | None) -> _Seguida:
    anterior = None if previa is None else anterior_que_sigue(info, actual, previa)
    if anterior is None:
        return _Seguida(normalizar_tabla(rejilla.celdas))
    pendiente = anterior.pendiente
    rotulos = anterior.rotulos if pendiente is None else pendiente.rotulos
    previo = alinear(rotulos, rejilla.limites)
    tabla = normalizar_tabla(rejilla.celdas, encabezado_previo=previo, continua=True)
    if pendiente is None or tabla is None or previo is None:
        return _Seguida(tabla, anterior, () if pendiente else rotulos)
    if tabla.lineas_encabezado and tabla.encabezados != [previo[j] for j in tabla.campos]:
        return _Seguida(normalizar_tabla(rejilla.celdas))  # trae otro encabezado: es una tabla nueva
    return _Seguida(tabla, anterior, rotulos, encabeza=True)


def _bloques_de_tablas(
    rejillas: list[_Rejilla], principal: _Vista, actual: Geometria, previa: Geometria | None, verticales: list[Caja]
) -> _Tablas:
    resultado: list[Encontrado] = []
    sin_estructura, final, numero = False, None, 0
    recuadros: set[int] = set()
    halladas = [_de_pagina(r, principal, verticales) for r in rejillas]
    marcos = {n for n, r in enumerate(rejillas) if _es_recuadro(r) and _envuelve(r, rejillas)}
    # Para saber si algo se repite en la otra página cuentan todas las filas, también las de los recuadros.
    actual = replace(actual, tablas=tuple(t for n, t in enumerate(halladas) if t.filas and n not in marcos))
    de_pagina: list[TablaDePagina] = []
    primera, encabeza = True, None
    for posicion, (rejilla, info) in enumerate(zip(rejillas, halladas, strict=True)):
        # Solo la primera tabla con texto de la página, sin contar cabeceras repetidas, puede seguir a otra.
        puede = primera and bool(info.filas) and posicion not in marcos
        puede = puede and (previa is None or not se_repite(info, previa))
        primera = primera and not puede
        seguida = _continuacion(rejilla, info, actual, previa if puede else None)
        tabla = seguida.tabla
        # La que hereda un encabezado sigue siendo tabla: puede ser el final de la de la página anterior.
        hereda = tabla is not None and bool(tabla.encabezados) and not tabla.lineas_encabezado
        if _es_recuadro(rejilla):
            marco = posicion in marcos
            if marco or not hereda:
                recuadros.add(posicion)
                if not marco:  # es texto: no hay encabezado que pasar a una página sin texto
                    final = None
                    if info.filas:
                        de_pagina.append(replace(info, es_texto=True))
                continue
        if seguida.encabeza:
            encabeza = seguida.anterior
        if tabla is None:
            numero, sin_estructura, final = numero + 1, True, None
            de_pagina.append(replace(info, numero=numero, verticales=()))
            for celdas, caja in zip(rejilla.celdas, rejilla.filas, strict=True):
                texto = SEPARADOR_CELDAS.join(c.texto for c in celdas)
                resultado.append(Encontrado(texto, principal.a_pagina(caja), TipoBloque.texto))
            continue
        if not tabla.filas and not tabla.lineas_encabezado:
            continue  # una tabla sin texto: no cuenta
        numero, final = numero + 1, encabezado_para_seguir(tabla)
        rotulos: tuple[Rotulo, ...] = ()
        if tabla.orientacion in ("arriba", "abajo"):
            rotulos = _rotulos_de_columna(tabla, rejilla) if tabla.lineas_encabezado else seguida.rotulos
        # La primera tabla que puede ser el resto de otra, o que la continúa, no deja su fila como encabezado de la que
        # la siga: puede ser el final de aquella.
        resto = False
        if previa is not None and all(t.es_texto or se_repite(t, previa) for t in de_pagina):
            recuadros_encima = [fila for t in de_pagina if t.es_texto for fila in t.filas]
            resto = puede_ser_resto(info, recuadros_encima, actual, previa)
        de_pagina.append(
            replace(
                info,
                numero=numero,
                rotulos=rotulos,
                pendiente=None if resto else _pendiente(rejilla, principal, numero),
            )
        )
        tabla = _sin_repetir(tabla, rejilla.repetidas)
        por_registro = _por_registro(tabla, rejilla, rotulos) if rotulos else None
        transpuesta = tabla.orientacion in ("izquierda", "derecha")
        for b in bloques_de_tabla(tabla, numero, por_registro):
            if b.registro is not None:
                indices = [tabla.registros[b.registro]]
            elif tabla.linea_titulo is not None and b.sitio.endswith(", título"):
                indices = [tabla.linea_titulo]
            else:
                indices = tabla.lineas_encabezado
            if transpuesta:  # cada línea es una columna
                cajas = [c for fila in rejilla.cajas for i in indices if (c := fila[i]) is not None]
            else:
                cajas = [rejilla.filas[i] for i in indices]
            caja = principal.a_pagina(_union(cajas or rejilla.filas))
            resultado.append(Encontrado(b.texto, caja, b.tipo, b.texto_extraccion, b.sitio))
    geometria = replace(actual, tablas=tuple(de_pagina), encabeza_anterior=encabeza)
    return _Tablas(resultado, sin_estructura, final, recuadros, geometria)


def _giro_de_tabla(caracteres: list[dict[str, Any]], tablas: list[Any]) -> int:
    """Grados a los que hay que leer una hoja girada sin `/Rotate`; 0 si no lo está.

    Lo está si todo el texto de fuera de las tablas va girado igual, y el de dentro en su mayoría también.
    """
    cajas = [Caja(*t.bbox) for t in tablas]
    fuera: Counter[int] = Counter()
    dentro: Counter[int] = Counter()
    for caracter in caracteres:
        if _imprimible(caracter):
            propia = Caja(caracter["x0"], caracter["top"], caracter["x1"], caracter["bottom"])
            (dentro if _dentro_caja(propia, cajas) else fuera)[_giro(caracter)] += 1
    if len(fuera) != 1 or not dentro:
        return 0
    (giro,) = fuera
    return giro if dentro.most_common(1)[0][0] == giro else 0


def _texto_fuera(
    vistas: list[_Vista], principal: _Vista, halladas: list[Any], rejillas: list[_Rejilla], margen: float
) -> tuple[Linea, ...]:
    """Las líneas de texto de fuera de las tablas; un marco no es una de ellas."""
    propias = [n for n, r in enumerate(rejillas) if not (_es_recuadro(r) and _envuelve(r, rejillas))]
    leidos = {i for n in propias for i in rejillas[n].leidos}
    lineas: list[Linea] = []
    for vista in vistas:
        for b in _bloques_de_texto(vista, [halladas[n] for n in propias], leidos):
            # La negrita solo decide arriba: es un título, no una cabecera.
            negrita = b.caja.y0 < margen and _en_negrita(vista.recortada(b.caja).caracteres)
            lineas.append(Linea(b.texto, b.caja, principal.desde_pagina(b.caja), negrita))
    return tuple(lineas)


def _encontrados(
    pagina: Any, caracteres: list[dict[str, Any]], previa: Geometria | None
) -> tuple[list[Encontrado], _Tablas]:
    """Las líneas y filas de tabla que forman `caracteres`, que no incluyen los que van en diagonal."""
    giros = [giro for giro, _ in Counter(_giro(c) for c in caracteres if _imprimible(c)).most_common()]
    vistas = [_Vista([_girar_caracter(c, giro) for c in caracteres if _giro(c) == giro], giro) for giro in giros]
    halladas = buscar_tablas(pagina, caracteres, AJUSTES_TABLA)
    giro_tabla = _giro_de_tabla(caracteres, halladas)
    principal = next((v for v in vistas if v.giro == giro_tabla), _Vista([], giro_tabla))

    def en_vista(caja: Caja) -> tuple[float, float]:
        propia = principal.desde_pagina(caja)
        return propia.y0, propia.x0

    ordenadas = sorted(halladas, key=lambda t: en_vista(Caja(*t.bbox)))
    rejillas = [_rejilla(t, vistas, principal) for t in ordenadas]
    _, arriba, _, abajo = pagina.bbox
    # Sin tablas, sus líneas no se comparan con nada.
    margen = arriba + MARGEN_DE_PAGINA * (abajo - arriba)
    fuera = _texto_fuera(vistas, principal, ordenadas, rejillas, margen) if ordenadas else ()
    actual = Geometria(arriba, abajo, fuera)
    trazos = [principal.desde_pagina(c) for c in trazos_dibujados(pagina)] if rejillas else []
    verticales = [c for c in trazos if c.x1 - c.x0 <= HOLGURA_TRAMOS_PT]
    tablas = _bloques_de_tablas(rejillas, principal, actual, previa, verticales)
    de_tabla = [t for n, t in enumerate(ordenadas) if n not in tablas.recuadros]
    en_tablas = {i for n, r in enumerate(rejillas) if n not in tablas.recuadros for i in r.leidos}
    textos = [(vista, _bloques_de_texto(vista, de_tabla, en_tablas)) for vista in vistas]
    if giro_tabla:  # toda la página se lee en la orientación del texto
        # Las otras vistas solo tienen texto fuera de las tablas si había alguno dentro de un recuadro.
        todos = [b for _, bloques in textos for b in bloques] + tablas.bloques
        return sorted(todos, key=lambda b: en_vista(b.caja)), tablas
    derechos = [b for vista, bloques in textos if vista.giro == 0 for b in bloques] + tablas.bloques
    return _ordenar(derechos, [(vista, bloques) for vista, bloques in textos if vista.giro != 0]), tablas


def _separar_diagonales(pagina: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rectos: list[dict[str, Any]] = []
    diagonales: list[dict[str, Any]] = []
    for caracter in pagina.chars:
        (diagonales if _es_diagonal(caracter) else rectos).append(caracter)
    return rectos, diagonales


def _leer_pagina(pagina: Any, previo: Unidad | None) -> Unidad:
    numero = int(pagina.page_number)
    rectos, diagonales = _separar_diagonales(pagina)
    requiere_ocr = not any(_imprimible(c) for c in rectos)
    previa = None if previo is None else previo.geometria
    encontrados, tablas = ([], _Tablas([], False, None)) if requiere_ocr else _encontrados(pagina, rectos, previa)
    encontrados += _marcas_de_agua(diagonales)
    bloques = [
        BloqueLeido(
            b.texto,
            b.tipo,
            f"p. {numero}, {b.sitio}" if b.sitio else f"p. {numero}",
            b.caja,
            orden,
            texto_extraccion=b.texto_extraccion,
        )
        for orden, b in enumerate(encontrados)
    ]
    return Unidad(numero, requiere_ocr, bloques, tablas.sin_estructura, tablas.encabezado_final, tablas.geometria)


def _con_encabezado(unidad: Unidad, numero: int, pendiente: Pendiente) -> Unidad:
    """La página con la fila de rótulos de la tabla `numero` como encabezado, en lugar de como datos."""
    prefijo = f"p. {unidad.numero}, tabla {numero}, "
    propios = [n for n, b in enumerate(unidad.bloques) if b.localizador.startswith(prefijo)]
    nuevos = [
        BloqueLeido(texto, TipoBloque.encabezado, f"p. {unidad.numero}, {sitio}", caja)
        for texto, caja, sitio in pendiente.bloques
    ]
    bloques = [*unidad.bloques[: propios[0]], *nuevos, *unidad.bloques[propios[-1] + 1 :]]
    return replace(unidad, bloques=[replace(b, orden=orden) for orden, b in enumerate(bloques)])


def paginas_con_tabla_girada(contenido: bytes) -> list[int]:
    """Las páginas (desde 1) que cumplen la señal de tabla girada sin `/Rotate`, para la comprobación local."""
    with pdfplumber.open(BytesIO(contenido)) as pdf:
        rectos = [(p, _separar_diagonales(p)[0]) for p in pdf.pages]
        return [int(p.page_number) for p, cs in rectos if _giro_de_tabla(cs, buscar_tablas(p, cs, AJUSTES_TABLA))]


def leer_pdf(contenido: bytes) -> Lectura:
    """Lee el PDF página a página. `LecturaFallida` si está cifrado o no se puede abrir."""
    try:
        with pdfplumber.open(BytesIO(contenido)) as pdf:
            paginas: list[Unidad] = []
            for pagina in pdf.pages:
                leida = _leer_pagina(pagina, paginas[-1] if paginas else None)
                tabla = None if leida.geometria is None else leida.geometria.encabeza_anterior
                if tabla is not None and tabla.pendiente is not None:
                    paginas[-1] = _con_encabezado(paginas[-1], tabla.numero, tabla.pendiente)
                paginas.append(leida)
    except PdfminerException as error:  # pdfplumber envuelve el error de pdfminer al abrir
        origen = error.args[0] if error.args else None
        raise LecturaFallida(CAUSA_CIFRADO if isinstance(origen, PDFPasswordIncorrect) else CAUSA_ILEGIBLE) from None
    except (PSException, PDFSyntaxError):  # errores de parseo de pdfminer al recorrer páginas; el resto es un bug
        raise LecturaFallida(CAUSA_ILEGIBLE) from None
    if not paginas:
        raise LecturaFallida(CAUSA_ILEGIBLE)
    return Lectura(paginas)
