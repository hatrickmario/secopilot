"""Cuándo una tabla continúa a la de la página anterior (FR-05, change `encabezados-entre-paginas`).

Continúa si es la primera de su página, la otra era la última de la inmediatamente anterior, entre las dos no hay texto y
coinciden los bordes exteriores y las verticales de las columnas con texto. No cuentan las líneas que se repiten en las
dos páginas en la misma posición (cabeceras y pies, también dibujados como tabla), ni el de una fila cortada que queda
abierta, entre verticales que siguen dibujadas. El texto del 10 % superior o inferior tampoco, si coinciden todas las
verticales, salvo que arriba vaya en negrita (es un título). Las marcas de agua no llegan aquí.
"""

import re
from collections.abc import Sequence
from itertools import pairwise

from secopilot.lectores.comun import Caja, Geometria, Linea, Rotulo, TablaDePagina

TOLERANCIA_PT = 3.0
MARGEN_DE_PAGINA = 0.1
_CIFRAS = re.compile(r"\d+")


def _sin_cifras(texto: str) -> str:
    return " ".join(_CIFRAS.sub("", texto).split())


def _cerca(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCIA_PT


def _se_repite(linea: Linea, otra: Geometria) -> bool:
    """Si la otra página tiene el mismo texto, sin sus cifras, en la misma posición."""
    texto = _sin_cifras(linea.texto)
    return any(
        _cerca(linea.caja.y0, o.caja.y0)
        and (_cerca(linea.caja.x0, o.caja.x0) or _cerca(linea.caja.x1, o.caja.x1))
        and _sin_cifras(o.texto) == texto
        for o in [*otra.lineas, *(fila for tabla in otra.tablas for fila in tabla.filas)]
    )


def se_repite(tabla: TablaDePagina, otra: Geometria) -> bool:
    """Si la tabla entera está igual en la otra página: una cabecera o un pie dibujado como tabla.

    Una tabla solo de cifras no lo es: sin ellas, cualquier otra sería igual.
    """
    return any(_sin_cifras(fila.texto).strip(" |") for fila in tabla.filas) and all(
        _se_repite(fila, otra) for fila in tabla.filas
    )


def _estan(verticales: Sequence[float], en: Sequence[float]) -> bool:
    return all(any(_cerca(x, y) for y in en) for x in verticales)


def _mismas_columnas(a: TablaDePagina, b: TablaDePagina) -> bool:
    return bool(
        a.giro == b.giro
        and a.verticales
        and b.verticales
        and _cerca(a.verticales[0], b.verticales[0])
        and _cerca(a.verticales[-1], b.verticales[-1])
        and _estan(a.con_texto, b.verticales)
        and _estan(b.con_texto, a.verticales)
    )


def _en_margen(linea: Linea, pagina: Geometria) -> bool:
    centro = _centro(linea.caja)
    margen = MARGEN_DE_PAGINA * (pagina.abajo - pagina.arriba)
    return (centro < pagina.arriba + margen and not linea.negrita) or centro > pagina.abajo - margen


def _en_fila_abierta(linea: Linea, tabla: TablaDePagina) -> bool:
    """Si la línea está entre los bordes de la tabla, fuera de su caja pero donde siguen sus verticales."""
    if tabla.alcance is None or not tabla.verticales:
        return False
    desde, hasta = tabla.alcance
    dentro = (
        tabla.verticales[0] - TOLERANCIA_PT <= linea.vista.x0 and linea.vista.x1 <= tabla.verticales[-1] + TOLERANCIA_PT
    )
    return dentro and desde <= _centro(linea.vista) <= hasta


def _anteriores(previa: Geometria, actual: Geometria) -> list[TablaDePagina]:
    """Las tablas de la página anterior, sin recuadros ni cabeceras o pies repetidos."""
    return [t for t in previa.tablas if not t.es_texto and not se_repite(t, actual)]


def puede_ser_resto(tabla: TablaDePagina, encima: Sequence[Linea], actual: Geometria, previa: Geometria) -> bool:
    """Si la primera tabla de la página puede ser el resto de una de la anterior, aunque no se vea que la continúa.

    Lo puede ser si la anterior tenía tablas y alguna tiene sus mismas columnas o la página no trae texto propio encima.
    `encima` es el texto de los recuadros que la preceden.
    """
    anteriores = _anteriores(previa, actual)
    if not anteriores:
        return False
    if any(_mismas_columnas(t, tabla) for t in anteriores):
        return True
    return not any(
        _centro(linea.vista) < tabla.caja.y0 and not _se_repite(linea, previa) and not _en_fila_abierta(linea, tabla)
        for linea in [*actual.lineas, *encima]
    )


def _centro(caja: Caja) -> float:
    return (caja.y0 + caja.y1) / 2


def anterior_que_sigue(tabla: TablaDePagina, actual: Geometria, previa: Geometria) -> TablaDePagina | None:
    """La tabla de la página `previa` a la que continúa `tabla`, la primera de la `actual`; `None` si a ninguna."""
    candidatas = _anteriores(previa, actual)
    if not candidatas:
        return None
    ultima = candidatas[-1]
    if not _mismas_columnas(ultima, tabla):
        return None
    debajo = [*previa.lineas, *(fila for t in previa.tablas if t.es_texto for fila in t.filas)]
    en_medio = [
        (linea, previa, actual)
        for linea in debajo
        if _centro(linea.vista) > ultima.caja.y1 and not _en_fila_abierta(linea, ultima)
    ] + [
        (linea, actual, previa)
        for linea in actual.lineas
        if _centro(linea.vista) < tabla.caja.y0 and not _en_fila_abierta(linea, tabla)
    ]
    todas = _estan(ultima.verticales, tabla.verticales) and _estan(tabla.verticales, ultima.verticales)
    for linea, propia, otra in en_medio:
        if not _se_repite(linea, otra) and not (todas and _en_margen(linea, propia)):
            return None
    return ultima


def _comun(a0: float, a1: float, b0: float, b1: float) -> float:
    return min(a1, b1) - max(a0, b0)


def alinear(rotulos: Sequence[Rotulo], limites: Sequence[float]) -> tuple[str, ...] | None:
    """El rótulo que tiene encima cada columna de `limites`; `None` si ninguna tiene."""
    resultado: list[str] = []
    for izquierda, derecha in pairwise(limites):
        comunes = [(_comun(izquierda, derecha, r.x0, r.x1), r.texto) for r in rotulos]
        ancho, texto = max(comunes, key=lambda par: par[0], default=(0.0, ""))
        resultado.append(texto if ancho > 0 else "")
    return tuple(resultado) if any(resultado) else None


def rotulo_de(caja: Caja, rotulos: Sequence[Rotulo], propio: str) -> str:
    """El rótulo de una celda de datos que empieza un poco antes que la celda de encabezado que tiene encima.

    `propio` es el de la columna en que empieza. Se cambia por el de la columna siguiente solo si la celda empieza dentro
    de un rótulo (no en una de sus verticales) y lo que comparte con él es menos de su mitad y menos de lo que pasa al
    siguiente. En los demás casos `propio` es el de la celda con la que más comparte, o el de la primera columna de una
    celda combinada.
    """
    if any(_cerca(caja.x0, x) for r in rotulos for x in (r.x0, r.x1)):
        return propio
    encima = next((r for r in rotulos if r.x0 < caja.x0 < r.x1), None)
    siguiente = min((r for r in rotulos if r.x0 > caja.x0), key=lambda r: r.x0, default=None)
    if encima is None or siguiente is None:
        return propio
    antes = siguiente.x0 - caja.x0
    if antes < (encima.x1 - encima.x0) / 2 and antes < caja.x1 - siguiente.x0:
        return siguiente.texto
    return propio


def rotulo_sobre(caja: Caja, rotulos: Sequence[Rotulo], vecinas: Sequence[Caja]) -> str:
    """El rótulo de un valor que se quedó sin él: el de la única celda que cubre más de la mitad de su ancho.

    Ninguna si esa celda la comparte con otro valor de `vecinas` (es un encabezado combinado) o si el valor cubre entera
    otra celda del encabezado (es una celda combinada). Una vacía de menos de la mitad del ancho de la primera no cuenta:
    es una franja que deja un desfase de líneas.
    """
    propias = [r for r in rotulos if _comun(caja.x0, caja.x1, r.x0, r.x1) > (caja.x1 - caja.x0) / 2]
    if len(propias) != 1:
        return ""
    (rotulo,) = propias
    for otro in rotulos:
        entera = caja.x0 - TOLERANCIA_PT <= otro.x0 and otro.x1 <= caja.x1 + TOLERANCIA_PT
        if otro != rotulo and entera and (otro.texto or otro.x1 - otro.x0 >= (rotulo.x1 - rotulo.x0) / 2):
            return ""
    if any(_comun(v.x0, v.x1, rotulo.x0, rotulo.x1) > (v.x1 - v.x0) / 2 for v in vecinas):
        return ""
    return rotulo.texto
