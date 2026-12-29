"""La estructura de una tabla, igual para el texto nativo de un PDF y para el HTML del OCR (FR-05, S2-plan §4.6).

`normalizar_tabla` quita las filas y columnas vacías, reconoce el encabezado y deja un registro por fila. Lo que no se
recupera no se adivina: devuelve `None`.

Una línea (fila o columna) de un borde es encabezado si todas sus celdas son `th`; si todas sus celdas con texto van en
negrita y la contigua no; o, sin esas marcas, si todas tienen un texto que no es un número y la contigua tiene alguno.
Un año (`2025`) cuenta como texto salvo que la celda contigua sea otro año.
"""

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.comun import LecturaFallida
from secopilot.lectores.html import CeldaHtml, celdas_de_tablas

SEPARADOR_CELDAS = " | "
# Topes contra un HTML hostil: `colspan` y `rowspan` copian el texto en cada posición que abarcan.
COLUMNAS_MAX = 100
CELDAS_MAX = 20_000
CARACTERES_MAX = 1_000_000
# Los pares repiten el encabezado en cada fila: más que esto no es una tabla que se pueda leer.
PARES_MAX = 2_000_000
_CIFRAS_DE_SPAN = 7

_SIGNOS_DE_NUMERO = re.compile(r"[\s$%()<>=+±≤≥-]+")
_NUMERO = re.compile(r"\d[\d.,/-]*")
_ANIO = re.compile(r"(?:19|20)\d\d")

Orientacion = Literal["arriba", "abajo", "izquierda", "derecha", "sin_encabezado"]


@dataclass(frozen=True)
class Celda:
    """`negrita` lo da la fuente del PDF; `es_th`, una celda `<th>` del HTML del OCR."""

    texto: str
    negrita: bool = False
    es_th: bool = False


@dataclass(frozen=True)
class TablaNormalizada:
    """Un registro por fila. Los índices dicen de dónde sale cada cosa en las celdas de entrada.

    `registros` es la fila (o la columna, si se transpuso) de cada registro; `lineas_encabezado`, las del encabezado,
    vacías si se heredó de la página anterior; `campos`, las columnas (o las filas) que se conservan.
    """

    encabezados: list[str]
    filas: list[list[str]]
    orientacion: Orientacion
    registros: list[int] = field(default_factory=list)
    lineas_encabezado: list[int] = field(default_factory=list)
    campos: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class BloqueDeTabla:
    """Un bloque de una tabla; `registro` es la posición de su fila, `None` en el del encabezado."""

    texto: str
    tipo: TipoBloque
    texto_extraccion: str | None
    sitio: str
    registro: int | None


Lineas = list[list[Celda]]


def _es_numero(texto: str) -> bool:
    return _NUMERO.fullmatch(_SIGNOS_DE_NUMERO.sub("", texto)) is not None


def _con_th(linea: list[Celda]) -> bool:
    return all(c.es_th for c in linea)


def _en_negrita(linea: list[Celda]) -> bool:
    con_texto = [c for c in linea if c.texto]
    return bool(con_texto) and all(c.negrita for c in con_texto)


def _por_marcas(lineas: Lineas, unir: bool) -> int:
    """Cuántas líneas seguidas desde el borde llevan la marca, si después queda alguna sin ella."""
    marcas: tuple[Callable[[list[Celda]], bool], ...] = (_con_th, _en_negrita)
    for marca in marcas:
        k = 0
        while k < len(lineas) and marca(lineas[k]):
            k += 1
        if 0 < k < len(lineas):
            return k if unir else 1
    return 0


def _rotula(celda: Celda, vecina: Celda) -> bool:
    """Si la celda puede ser un rótulo de encabezado, mirando la que tiene al lado."""
    if not celda.texto:
        return False
    if _ANIO.fullmatch(celda.texto):
        return not _ANIO.fullmatch(vecina.texto)
    return not _es_numero(celda.texto)


def _tiene_numero(linea: list[Celda]) -> bool:
    return any(_es_numero(c.texto) for c in linea)


def _por_numeros(lineas: Lineas, unir: bool) -> int:
    """Sin marcas: una línea de rótulos junto a una con números. Con `unir`, también dos líneas de rótulos."""
    if len(lineas) < 2 or not all(_rotula(c, v) for c, v in zip(lineas[0], lineas[1], strict=True)):
        return 0
    segunda = lineas[1]
    dos = unir and len(lineas) > 2 and any(c.texto for c in segunda) and not _tiene_numero(segunda)
    if dos and _tiene_numero(lineas[2]):
        return 2
    return 1 if _tiene_numero(segunda) else 0


def _lineas(rejilla: Lineas, orientacion: Orientacion) -> Lineas:
    """Las filas o las columnas de la rejilla, empezando por el borde de `orientacion`."""
    lineas = rejilla if orientacion in ("arriba", "abajo") else [list(c) for c in zip(*rejilla, strict=True)]
    return lineas[::-1] if orientacion in ("abajo", "derecha") else lineas


def _de_marcas(rejilla: Lineas, orientacion: Orientacion) -> int:
    return _por_marcas(_lineas(rejilla, orientacion), unir=True)


def _de_cualquiera(rejilla: Lineas, orientacion: Orientacion) -> int:
    """Cuántas líneas de encabezado hay en ese borde, por marcas o por números."""
    lineas = _lineas(rejilla, orientacion)
    if k := _por_marcas(lineas, unir=True):
        return k
    if orientacion in ("arriba", "abajo"):
        return _por_numeros(lineas, unir=True)
    # Transponer sin marcas: nunca si la primera fila podría ser el encabezado, ni con una sola fila, ni si la columna
    # contigua es toda de números (una lista de nombres y cifras sin encabezado se lee mejor como está).
    if (
        len(rejilla) < 2
        or not _tiene_numero(rejilla[0])
        or all(_es_numero(c.texto) for linea in lineas[1:2] for c in linea)
    ):
        return 0
    return _por_numeros(lineas, unir=False)


_BORDES_DE_INICIO: tuple[Orientacion, ...] = ("arriba", "izquierda")
_BORDES_DE_FILA: tuple[Orientacion, ...] = ("arriba", "abajo")
_BORDES_DE_COLUMNA: tuple[Orientacion, ...] = ("izquierda", "derecha")


def _encabezado(rejilla: Lineas, hereda: bool) -> tuple[Orientacion, int]:
    """Dónde está el encabezado y cuántas líneas ocupa; con 0, o se hereda (`arriba`) o no hay."""
    if not hereda:  # las marcas en los bordes donde empieza la lectura mandan sobre los números
        for orientacion in _BORDES_DE_INICIO:
            if k := _de_marcas(rejilla, orientacion):
                return orientacion, k
    for orientacion in _BORDES_DE_FILA:
        if k := _de_cualquiera(rejilla, orientacion):
            return orientacion, k
    if hereda:
        return "arriba", 0
    for orientacion in _BORDES_DE_COLUMNA:
        if k := _de_cualquiera(rejilla, orientacion):
            return orientacion, k
    return "sin_encabezado", 0


def _unir(partes: Sequence[str]) -> str:
    """Las partes de un encabezado, sin vacías ni repetidas seguidas (celdas combinadas)."""
    unidas: list[str] = []
    for parte in partes:
        if parte and (not unidas or unidas[-1] != parte):
            unidas.append(parte)
    return " ".join(unidas)


def normalizar_tabla(
    celdas: Sequence[Sequence[Celda]], *, encabezado_previo: Sequence[str] | None = None
) -> TablaNormalizada | None:
    """La tabla con un registro por fila, o `None` si su estructura no se recupera.

    Con `encabezado_previo` (el de la última tabla de la página anterior) y las mismas columnas, una tabla sin
    encabezado arriba ni abajo lo hereda.
    """
    anchos = Counter(len(fila) for fila in celdas if fila)
    if not anchos:
        return TablaNormalizada([], [], "sin_encabezado")
    frecuente = anchos.most_common(1)[0][0]
    if any(abs(ancho - frecuente) > 1 for ancho in anchos):
        return None
    ancho = max(anchos)
    completas = [[*fila, *[Celda("")] * (ancho - len(fila))] for fila in celdas]
    utiles = [i for i, fila in enumerate(completas) if any(c.texto for c in fila)]
    columnas = [j for j in range(ancho) if any(completas[i][j].texto for i in utiles)]
    if not utiles:
        return TablaNormalizada([], [], "sin_encabezado")
    rejilla = [[completas[i][j] for j in columnas] for i in utiles]
    hereda = encabezado_previo is not None and len(encabezado_previo) == len(columnas)
    orientacion, k = _encabezado(rejilla, hereda)

    transpuesta = orientacion in ("izquierda", "derecha")
    lineas = [list(c) for c in zip(*rejilla, strict=True)] if transpuesta else rejilla
    origen, campos = (columnas, utiles) if transpuesta else (utiles, columnas)
    al_final = orientacion in ("abajo", "derecha")
    corte = len(lineas) - k if al_final else k
    cabeza = range(corte, len(lineas)) if al_final else range(corte)
    cuerpo = range(corte) if al_final else range(corte, len(lineas))
    if k:
        encabezados = [_unir([lineas[i][j].texto for i in cabeza]) for j in range(len(campos))]
    else:
        encabezados = list(encabezado_previo or []) if hereda and orientacion == "arriba" else []
    filas = [[c.texto for c in lineas[i]] for i in cuerpo]
    if (sum(map(len, encabezados)) + 2 * len(encabezados)) * len(filas) > PARES_MAX:
        return None
    return TablaNormalizada(
        encabezados, filas, orientacion, [origen[i] for i in cuerpo], [origen[i] for i in cabeza], list(campos)
    )


def pares(encabezados: Sequence[str], fila: Sequence[str]) -> str | None:
    """`encabezado: valor` de cada celda con texto, unidos; `None` si no queda ninguno."""
    partes = [f"{e}: {v}" if e else v for e, v in zip(encabezados, fila, strict=True) if v]
    return SEPARADOR_CELDAS.join(partes) or None


def encabezado_para_seguir(tabla: TablaNormalizada) -> tuple[str, ...] | None:
    """El encabezado que hereda una tabla que sigue en la página siguiente: solo el de columnas."""
    return tuple(tabla.encabezados) or None if tabla.orientacion in ("arriba", "abajo") else None


def bloques_de_tabla(tabla: TablaNormalizada, numero: int) -> list[BloqueDeTabla]:
    """El bloque `encabezado` (si la tabla lo trae) y un `fila_tabla` por registro, con `sitio` en la tabla `numero`."""
    bloques: list[BloqueDeTabla] = []
    if tabla.lineas_encabezado:
        texto = SEPARADOR_CELDAS.join(tabla.encabezados)
        bloques.append(BloqueDeTabla(texto, TipoBloque.encabezado, None, f"tabla {numero}, encabezado", None))
    for posicion, fila in enumerate(tabla.filas):
        extraccion = pares(tabla.encabezados, fila) if tabla.encabezados else None
        sitio = f"tabla {numero}, fila {posicion + 1}"
        bloques.append(BloqueDeTabla(SEPARADOR_CELDAS.join(fila), TipoBloque.fila_tabla, extraccion, sitio, posicion))
    return bloques


def _span(valor: str) -> int | None:
    """Lo que abarca un `colspan` o `rowspan` (1 si no es un número positivo); `None` si es desmesurado."""
    cifras = valor.strip()
    if not cifras.isascii() or not cifras.isdigit():
        return 1
    return None if len(cifras) > _CIFRAS_DE_SPAN else max(int(cifras), 1)


def _expandir(filas: Sequence[Sequence[CeldaHtml]]) -> list[list[Celda]] | None:
    """Las filas con cada celda combinada repetida en las posiciones que abarca; `None` si pasa de los topes."""
    rejilla: list[list[Celda]] = []
    pendientes: dict[int, tuple[Celda, int]] = {}  # columna -> celda que baja y cuántas filas le quedan
    celdas, caracteres = 0, 0
    for fila in filas:
        hechas: dict[int, Celda] = {}
        for columna, (celda, quedan) in list(pendientes.items()):
            hechas[columna] = celda
            if quedan > 1:
                pendientes[columna] = celda, quedan - 1
            else:
                del pendientes[columna]
        columna = 0
        for origen in fila:
            ancho, alto = _span(origen.colspan), _span(origen.rowspan)
            if ancho is None or alto is None or ancho > COLUMNAS_MAX:
                return None
            celda = Celda(origen.texto, es_th=origen.es_th)
            for _ in range(ancho):
                while columna in hechas:
                    columna += 1
                hechas[columna] = celda
                if alto > 1:
                    pendientes[columna] = celda, alto - 1
                columna += 1
        if not hechas:
            continue
        largo = max(hechas) + 1
        celdas += largo
        caracteres += sum(len(c.texto) for c in hechas.values())
        if largo > COLUMNAS_MAX or celdas > CELDAS_MAX or caracteres > CARACTERES_MAX:
            return None
        rejilla.append([hechas.get(j, Celda("")) for j in range(largo)])
    return rejilla or None


def tabla_desde_html(html: str) -> list[list[Celda]] | None:
    """Las celdas de una tabla en HTML, con `colspan` y `rowspan` expandidos.

    `None` si no tiene celdas o pasa de los topes: esa tabla no tiene estructura.
    """
    try:
        filas = celdas_de_tablas(html)
    except LecturaFallida:
        return None
    return _expandir(filas)
