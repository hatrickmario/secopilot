"""El texto de una tabla que no queda en ninguna de sus celdas (FR-05, change `fondos-y-texto-superpuesto`).

pdfplumber solo forma una celda donde hay sus cuatro lados. Una fila que viene de la página anterior puede tener línea
superior en una sola columna: esa celda sube el `bbox` de la tabla y el texto de las demás queda dentro de él, pero en
ninguna celda. Cada hueco con texto se completa con los límites de su columna y de su fila.
"""

from bisect import bisect_right
from collections.abc import Sequence
from itertools import pairwise
from typing import Any, NamedTuple

from secopilot.lectores.comun import Caja

# Lo que pdfplumber y las rejillas dan por el mismo borde.
HOLGURA_PT = 0.5
TOLERANCIA_LINEA_PT = 3.0
# Dos caracteres a menos de esto, en alturas de letra, son del mismo texto y una columna no los separa.
HUECO_ENTRE_COLUMNAS = 0.5


class Hueco(NamedTuple):
    """`arriba` es el de su fila; ocupa las columnas de `desde` a `hasta` (sin incluirla)."""

    arriba: float
    desde: int
    hasta: int
    caja: Caja


def en_celda(caracter: dict[str, Any], celda: Caja) -> bool:
    """Como pdfplumber: el centro del carácter, sin contar los bordes derecho e inferior (son de la celda vecina)."""
    centro_x = (caracter["x0"] + caracter["x1"]) / 2
    centro_y = (caracter["top"] + caracter["bottom"]) / 2
    return bool(celda.x0 <= centro_x < celda.x1 and celda.y0 <= centro_y < celda.y1)


def _fuera_de_las_celdas(celdas: Sequence[Caja], caracteres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Los caracteres imprimibles que no están en ninguna celda.

    Cada uno se busca solo entre las de su franja horizontal: contra todas, una tabla grande tarda varias veces más.
    """
    cortes = sorted({y for c in celdas for y in (c.y0, c.y1)})
    franjas = [[c for c in celdas if c.y0 <= arriba and abajo <= c.y1] for arriba, abajo in pairwise(cortes)]
    resultado: list[dict[str, Any]] = []
    for caracter in caracteres:
        if not caracter["text"].strip():
            continue
        n = bisect_right(cortes, (caracter["top"] + caracter["bottom"]) / 2) - 1
        if not (0 <= n < len(franjas) and any(en_celda(caracter, celda) for celda in franjas[n])):
            resultado.append(caracter)
    return resultado


def _continua(caracteres: list[dict[str, Any]], x: float) -> bool:
    """Si algún texto pasa de un lado a otro de la vertical `x` sin dejar hueco."""
    for c in caracteres:
        if c["x0"] >= x:
            continue
        limite = c["x1"] + HUECO_ENTRE_COLUMNAS * (c["bottom"] - c["top"])
        if any(
            d["x1"] > x and d["x0"] <= limite and abs(d["top"] - c["top"]) <= TOLERANCIA_LINEA_PT for d in caracteres
        ):
            return True
    return False


def huecos_con_texto(celdas: Sequence[Caja], caracteres: list[dict[str, Any]]) -> list[Hueco]:
    """Los huecos de la tabla que tienen alguno de los `caracteres` imprimibles; las cajas, en sus coordenadas."""
    columnas = sorted({c.x0 for c in celdas})
    filas = sorted({c.y0 for c in celdas})
    derecha, abajo = max(c.x1 for c in celdas), max(c.y1 for c in celdas)
    sueltos = _fuera_de_las_celdas(celdas, caracteres)
    if not sueltos:
        return []
    limites = [*columnas, derecha]
    resultado: list[Hueco] = []
    for arriba, siguiente in pairwise([*filas, abajo]):
        # Las posiciones de la fila que ya tienen una celda, contando las que abarca una combinada.
        propias = [c for c in celdas if c.y0 == arriba]
        ocupadas = {n for n, x in enumerate(columnas) if any(c.x0 <= x < c.x1 - HOLGURA_PT for c in propias)}
        con_texto: dict[int, list[dict[str, Any]]] = {}
        for n, (izquierda, hasta) in enumerate(pairwise(limites)):
            dentro = [c for c in sueltos if en_celda(c, Caja(izquierda, arriba, hasta, siguiente))]
            if dentro and n not in ocupadas:
                con_texto[n] = dentro
        tramos: list[list[int]] = []
        for n in con_texto:
            anterior = tramos[-1][-1] if tramos else None
            if anterior == n - 1 and _continua(con_texto[anterior] + con_texto[n], columnas[n]):
                tramos[-1].append(n)
            else:
                tramos.append([n])
        for tramo in tramos:
            caja = Caja(limites[tramo[0]], arriba, limites[tramo[-1] + 1], siguiente)
            resultado.append(Hueco(arriba, tramo[0], tramo[-1] + 1, caja))
    return resultado
