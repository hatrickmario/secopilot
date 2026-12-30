"""Texto superpuesto en un PDF (FR-05 y FR-07, change `fondos-y-texto-superpuesto`).

Un trazo son los caracteres seguidos en el PDF con la misma fuente, tamaño y línea de base, sin retroceder ni saltar un
hueco (un PDF puede dibujar primero todo lo normal y después las negritas). Si un trazo
está encima de otro de su línea, ordenar sus caracteres por posición los intercala. `separar_trazos` les da una posición
solo para leer, en la que cada texto queda entero, ordenados por `x0`. Sin texto pisado no cambia nada.

No está encima el que solo roza: el que empieza dentro del último carácter del otro y sigue más allá (texto apretado).
Los trazos que continúan así uno a otro son un mismo texto. Las tildes dibujadas aparte no cuentan como pisadas.
"""

from itertools import pairwise
from typing import Any
from unicodedata import category

TOLERANCIA_BASE_PT = 0.5
TOLERANCIA_LINEA_PT = 3.0
# Dos caracteres se pisan si comparten más de esta fracción del ancho del más estrecho.
SOLAPE_MAXIMO = 1 / 3
# Un trazo continúa otro si empieza donde este acaba, hasta estos puntos antes (texto apretado) o después.
SOLAPE_CONTIGUO_PT = 1.5
HUECO_CONTIGUO_PT = 0.5
# Dentro de un trazo, el siguiente carácter empieza como mucho a esto del final del anterior.
SALTO_MAXIMO_PT = 8.0
# Empezar a más de esto del inicio del último carácter es empezar dentro de él.
DENTRO_PT = 0.5
# pdfplumber separa palabras con más de 3 pt de hueco.
SEPARACION_PT = 4.0
# Agudo, grave, virgulilla, diéresis y circunflejo como signos sueltos.
TILDES = frozenset("\u00b4\u0060\u02dc\u00a8\u005e\u02c6")
# La clave del carácter movido que guarda el original, con su posición en la página.
REAL = "real"

Trazo = list[dict[str, Any]]
# Trazos contiguos que se leen de una vez.
Texto = list[Trazo]


def _sigue(anterior: dict[str, Any], caracter: dict[str, Any]) -> bool:
    return bool(
        caracter.get("fontname") == anterior.get("fontname")
        and abs(caracter.get("size", 0) - anterior.get("size", 0)) < 0.01
        and abs(caracter["bottom"] - anterior["bottom"]) <= TOLERANCIA_BASE_PT
        and anterior["x0"] <= caracter["x0"] <= anterior["x1"] + SALTO_MAXIMO_PT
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


def _cuenta(caracter: dict[str, Any]) -> bool:
    """Si puede pisar o ser pisado: ni un espacio ni una tilde suelta."""
    texto = caracter["text"].strip()
    return bool(texto) and not all(c in TILDES or category(c).startswith("M") for c in texto)


def _encima(a: Trazo, b: Trazo) -> bool:
    """Si uno de los dos trazos está dibujado sobre el otro, y no solo rozando su extremo."""
    if _x1(a) <= _x0(b) or _x1(b) <= _x0(a):
        return False
    izquierda, derecha = sorted(([c for c in t if _cuenta(c)] for t in (a, b)), key=lambda t: _x0(t) if t else 0.0)
    pisados = [
        (c, d)
        for c in izquierda
        for d in derecha
        if min(c["x1"], d["x1"]) - max(c["x0"], d["x0"]) > SOLAPE_MAXIMO * min(c["x1"] - c["x0"], d["x1"] - d["x0"])
    ]
    if not pisados:
        return False
    ultimo = max(izquierda, key=lambda c: c["x0"])
    primero = min(derecha, key=lambda c: c["x0"])
    roce = (
        primero["x0"] > ultimo["x0"] + DENTRO_PT
        and _x1(derecha) > _x1(izquierda)
        and all(c is ultimo and d is primero for c, d in pisados)
    )
    return not roce


def _lineas(trazos: list[Trazo]) -> list[list[Trazo]]:
    """Los trazos por línea (su `top` dista 3 pt o menos del primero), cada una en el orden del PDF."""
    lineas: list[list[int]] = []
    for n in sorted(range(len(trazos)), key=lambda i: trazos[i][0]["top"]):
        if lineas and trazos[n][0]["top"] - trazos[lineas[-1][0]][0]["top"] <= TOLERANCIA_LINEA_PT:
            lineas[-1].append(n)
        else:
            lineas.append([n])
    return [[trazos[n] for n in sorted(linea)] for linea in lineas]


def _textos(linea: list[Trazo]) -> list[Texto]:
    """Los trazos de una línea, juntando cada uno con el que continúa."""
    textos: list[Texto] = []
    for trazo in linea:
        for texto in reversed(textos):
            fin = _x1(texto[-1])
            continua = fin - SOLAPE_CONTIGUO_PT <= _x0(trazo) <= fin + HUECO_CONTIGUO_PT
            if continua and not any(_encima(otro, trazo) for otro in texto):
                texto.append(trazo)
                break
        else:
            textos.append([trazo])
    return textos


def _izquierda(texto: Texto) -> float:
    return min(map(_x0, texto))


def _derecha(texto: Texto) -> float:
    return max(map(_x1, texto))


def _grupos(textos: list[Texto]) -> list[list[Texto]]:
    """Los textos que se pisan entre sí, directamente o a través de otros; cada grupo y sus textos, por `x0`."""
    grupos: list[list[Texto]] = []
    for texto in sorted(textos, key=_izquierda):  # estable: a igualdad de `x0`, el orden del PDF
        pisados = [g for g in grupos if any(_encima(a, b) for otro in g for a in otro for b in texto)]
        if not pisados:
            grupos.append([texto])
            continue
        for grupo in pisados[1:]:
            pisados[0].extend(grupo)
            grupos.remove(grupo)
        pisados[0].append(texto)
        pisados[0].sort(key=_izquierda)
    return grupos


def _desplazamientos(grupos: list[list[Texto]]) -> dict[int, tuple[float, float]]:
    """Por `id` de cada carácter que se mueve, cuánto en `x` y a qué `top`."""
    movidos: dict[int, tuple[float, float]] = {}
    corrido = 0.0  # lo que los textos ya separados empujan al resto de la línea
    separados: list[tuple[float, float, float]] = []  # `x0` y `x1` reales y salto de cada uno
    for grupo in grupos:
        primero = grupo[0]
        if len(grupo) == 1:
            # El que cae dentro de uno ya separado (una tilde, un espacio) se mueve con él.
            salto = next((s for x0, x1, s in separados if x0 <= _izquierda(primero) < x1), corrido)
            if salto:
                movidos |= {id(c): (salto, c["top"]) for trazo in primero for c in trazo}
            continue
        arriba = primero[0][0]["top"]
        salto, fin = corrido, _derecha(primero) + corrido
        for n, texto in enumerate(grupo):
            if n:
                salto = fin + SEPARACION_PT - _izquierda(texto)
                fin = _derecha(texto) + salto
            movidos |= {id(c): (salto, arriba if n else c["top"]) for trazo in texto for c in trazo}
            separados.append((_izquierda(texto), _derecha(texto), salto))
        corrido = fin - max(map(_derecha, grupo))
    return movidos


def separar_trazos(caracteres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Los mismos caracteres, con los textos pisados puestos uno detrás de otro; la misma lista si no hay ninguno.

    Un carácter movido es una copia que guarda el original en `REAL`: su posición solo sirve para ordenar el texto.
    """
    if not caracteres:
        return caracteres
    movidos: dict[int, tuple[float, float]] = {}
    for linea in _lineas(_trazos(caracteres)):
        if len(linea) > 1:
            movidos |= _desplazamientos(_grupos(_textos(linea)))
    if not movidos:
        return caracteres
    resultado = []
    for caracter in caracteres:
        salto, arriba = movidos.get(id(caracter), (0.0, caracter["top"]))
        baja = arriba - caracter["top"]
        if not salto and not baja:
            resultado.append(caracter)
            continue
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
