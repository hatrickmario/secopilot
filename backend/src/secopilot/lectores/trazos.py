"""Texto superpuesto en un PDF (FR-05 y FR-07, change `fondos-y-texto-superpuesto`).

Un trazo son los caracteres seguidos en el PDF con la misma fuente, tamaño y línea de base, sin retroceder. Si dos trazos
de una línea se pisan, ordenar sus caracteres por posición los intercala. `separar_trazos` les da una posición solo para
leer, en la que cada uno queda entero: el de encima va detrás del texto que pisa. Sin trazos pisados no cambia nada.
"""

from itertools import pairwise
from typing import Any

TOLERANCIA_BASE_PT = 0.5
TOLERANCIA_LINEA_PT = 3.0
# Dos trazos se pisan si dos caracteres comparten más de esta fracción del ancho del más estrecho.
SOLAPE_MAXIMO = 1 / 3
# pdfplumber separa palabras con más de 3 pt de hueco: hasta ahí, dos trazos son el mismo tramo de texto.
HUECO_PALABRA_PT = 3.0
SEPARACION_PT = HUECO_PALABRA_PT + 1
# La clave del carácter movido que guarda el original, con su posición en la página.
REAL = "real"

Trazo = list[dict[str, Any]]


def _sigue(anterior: dict[str, Any], caracter: dict[str, Any]) -> bool:
    return bool(
        caracter.get("fontname") == anterior.get("fontname")
        and abs(caracter.get("size", 0) - anterior.get("size", 0)) < 0.01
        and abs(caracter["bottom"] - anterior["bottom"]) <= TOLERANCIA_BASE_PT
        and caracter["x0"] >= anterior["x0"]
    )


def _trazos(caracteres: list[dict[str, Any]]) -> list[Trazo]:
    trazos = [caracteres[:1]]
    for anterior, caracter in pairwise(caracteres):
        if not _sigue(anterior, caracter):
            trazos.append([])
        trazos[-1].append(caracter)
    return trazos


def _x0(trazo: Trazo) -> float:
    return float(min(c["x0"] for c in trazo))


def _x1(trazo: Trazo) -> float:
    return float(max(c["x1"] for c in trazo))


def _se_pisan(a: Trazo, b: Trazo) -> bool:
    if _x1(a) <= _x0(b) or _x1(b) <= _x0(a):
        return False
    visibles = [c for c in b if c["text"].strip()]
    return any(
        min(c["x1"], d["x1"]) - max(c["x0"], d["x0"]) > SOLAPE_MAXIMO * min(c["x1"] - c["x0"], d["x1"] - d["x0"])
        for c in a
        if c["text"].strip()
        for d in visibles
    )


def _lineas(trazos: list[Trazo]) -> list[list[Trazo]]:
    """Los trazos por línea: su `top` dista 3 pt o menos del primero.

    Los de solo espacios también van: no pisan a nadie, pero tienen que correrse con el texto o partirían palabras.
    """
    lineas: list[list[Trazo]] = []
    for trazo in sorted(trazos, key=lambda t: t[0]["top"]):
        if lineas and trazo[0]["top"] - lineas[-1][0][0]["top"] <= TOLERANCIA_LINEA_PT:
            lineas[-1].append(trazo)
        else:
            lineas.append([trazo])
    return lineas


def _tramos(linea: list[Trazo]) -> list[list[Trazo]]:
    """Los trazos de una línea, de izquierda a derecha, cortados donde hay un hueco entre palabras."""
    tramos: list[list[Trazo]] = []
    fin = 0.0
    for trazo in sorted(linea, key=_x0):  # estable: a igualdad de `x0`, el orden del PDF
        if not tramos or _x0(trazo) > fin + HUECO_PALABRA_PT:
            tramos.append([])
            fin = _x1(trazo)
        tramos[-1].append(trazo)
        fin = max(fin, _x1(trazo))
    return tramos


def _capas(tramo: list[Trazo]) -> list[list[Trazo]]:
    """Cada trazo va a la primera capa en la que no pisa a ninguno."""
    capas: list[list[Trazo]] = []
    for trazo in tramo:
        for capa in capas:
            if not any(_se_pisan(otro, trazo) for otro in capa):
                capa.append(trazo)
                break
        else:
            capas.append([trazo])
    return capas


def separar_trazos(caracteres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Los mismos caracteres, con los trazos pisados puestos uno detrás de otro; la misma lista si no hay ninguno.

    Un carácter movido es una copia que guarda el original en `REAL`: su posición solo sirve para ordenar el texto.
    """
    if not caracteres:
        return caracteres
    movidos: dict[int, tuple[float, float]] = {}  # `id` del carácter -> (desplazamiento en `x`, `top` de lectura)
    for linea in _lineas(_trazos(caracteres)):
        if len(linea) < 2:
            continue
        corrido = 0.0  # lo que las capas ya puestas empujan al resto de la línea
        for tramo in _tramos(linea):
            primera, *encima = _capas(tramo)
            arriba = primera[0][0]["top"]
            fin = max(map(_x1, primera)) + corrido
            if corrido:
                movidos |= {id(c): (corrido, c["top"]) for trazo in primera for c in trazo}
            for capa in encima:
                salto = fin + SEPARACION_PT - min(map(_x0, capa))
                movidos |= {id(c): (salto, arriba) for trazo in capa for c in trazo}
                fin = max(map(_x1, capa)) + salto
            corrido = fin - max(map(_x1, tramo))
    if not movidos:
        return caracteres
    resultado = []
    for caracter in caracteres:
        if id(caracter) not in movidos:
            resultado.append(caracter)
            continue
        salto, arriba = movidos[id(caracter)]
        baja = arriba - caracter["top"]
        resultado.append(
            caracter
            | {
                "x0": caracter["x0"] + salto,
                "x1": caracter["x1"] + salto,
                "top": arriba,
                "doctop": caracter["doctop"] + baja,
                "bottom": caracter["bottom"] + baja,
                REAL: caracter,
            }
        )
    return resultado
