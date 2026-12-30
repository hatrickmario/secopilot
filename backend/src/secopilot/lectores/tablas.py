"""La estructura de una tabla, igual para el texto nativo de un PDF y para el HTML del OCR (FR-05, S2-plan §4.6).

`normalizar_tabla` quita las filas y columnas vacías, reconoce el encabezado y deja un registro por fila. Lo que no se
recupera no se adivina: devuelve `None`.

Una línea (fila o columna) de un borde es encabezado si todas sus celdas son `th`; si todas sus celdas con texto van en
negrita, ninguna es un número y la contigua no va así; o, sin esas marcas, si todas tienen un texto que no es un número y
la contigua tiene alguno. Un año (`2025`) cuenta como texto en la fila de arriba, y al medir por números en cualquier
borde, salvo que la celda contigua sea otro año.

Ante la duda no hay encabezado: un par `encabezado: valor` inventado es peor que una fila sin pares.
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
# Filas en las que puede venir partido un encabezado que se repite en la página siguiente.
_FILAS_REPETIDAS_MAX = 3

_SIGNOS_DE_NUMERO = re.compile(r"[\s$%()<>=+±≤≥-]+")
_NUMERO = re.compile(r"\d[\d.,/-]*")
_ANIO = re.compile(r"(?:19|20)\d\d")

Orientacion = Literal["arriba", "abajo", "izquierda", "derecha", "sin_encabezado"]


@dataclass(frozen=True)
class Celda:
    """`negrita` lo da la fuente del PDF; `es_th`, una celda `<th>` del HTML del OCR.

    `abarca` son las columnas que ocupa una celda combinada: el mismo objeto va en todas sus posiciones.
    """

    texto: str
    negrita: bool = False
    es_th: bool = False
    abarca: int = 1


@dataclass(frozen=True)
class TablaNormalizada:
    """Un registro por fila. Los índices dicen de dónde sale cada cosa en las celdas de entrada.

    `registros` es la fila (o la columna, si se transpuso) de cada registro; `lineas_encabezado`, las del encabezado,
    vacías si se heredó de la página anterior; `campos`, las columnas (o las filas) que se conservan. `titulo` es el
    de la celda que abarca toda la tabla, apartado de los rótulos, y `linea_titulo`, su fila.
    """

    encabezados: list[str]
    filas: list[list[str]]
    orientacion: Orientacion
    registros: list[int] = field(default_factory=list)
    lineas_encabezado: list[int] = field(default_factory=list)
    campos: list[int] = field(default_factory=list)
    titulo: str = ""
    linea_titulo: int | None = None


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


def _por_marcas(lineas: Lineas, unir: bool, anio_vale: bool) -> int:
    """Cuántas líneas seguidas desde el borde llevan la marca, si después queda alguna sin ella."""
    marcas: tuple[Callable[[int], bool], ...] = (
        lambda n: _con_th(lineas[n]),
        lambda n: _en_negrita(lineas, n, anio_vale),
    )
    for marca in marcas:
        k = 0
        while k < len(lineas) and marca(k):
            k += 1
        if 0 < k < len(lineas):
            return k if unir else 1
    return 0


def es_rotulo(texto: str) -> bool:
    """Si es un texto que no es un número."""
    return bool(texto) and not _es_numero(texto)


def _rotula(celda: Celda, vecina: Celda) -> bool:
    """Si la celda puede ser un rótulo de encabezado, mirando la que tiene al lado."""
    if not celda.texto:
        return False
    if _ANIO.fullmatch(celda.texto):
        return not _ANIO.fullmatch(vecina.texto)
    return not _es_numero(celda.texto)


def _en_negrita(lineas: Lineas, n: int, anio_vale: bool) -> bool:
    """Si todo el texto de la línea `n` va en negrita y nada de él es un número (con `anio_vale`, un año no lo es)."""
    con_texto = [(j, c) for j, c in enumerate(lineas[n]) if c.texto]
    return bool(con_texto) and all(
        c.negrita and (not _es_numero(c.texto) or (anio_vale and _es_anio_suelto(lineas, n, j))) for j, c in con_texto
    )


def _es_anio_suelto(lineas: Lineas, n: int, j: int) -> bool:
    """Si la celda `j` de la línea `n` es un año y la contigua de la línea siguiente no es otro."""
    vecina = lineas[n + 1][j].texto if n + 1 < len(lineas) else ""
    return bool(_ANIO.fullmatch(lineas[n][j].texto)) and not _ANIO.fullmatch(vecina)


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
    return _por_marcas(_lineas(rejilla, orientacion), unir=True, anio_vale=orientacion == "arriba")


def _primera_de_rotulos(rejilla: Lineas) -> bool:
    return len(rejilla) > 1 and all(_rotula(c, v) for c, v in zip(rejilla[0], rejilla[1], strict=True))


def _con_numeros_en_columna(filas: Lineas) -> bool:
    """Si hay dos filas de datos o más y alguna columna lleva un número en todas."""
    return len(filas) > 1 and any(all(_es_numero(c.texto) for c in columna) for columna in zip(*filas, strict=True))


def _de_cualquiera(rejilla: Lineas, orientacion: Orientacion) -> int | None:
    """Cuántas líneas de encabezado hay en ese borde, por marcas o por números.

    `None` si abajo hay una fila de rótulos sin datos que la sostengan: es una duda y la tabla no tiene encabezado.
    """
    lineas = _lineas(rejilla, orientacion)
    if k := _de_marcas(rejilla, orientacion):
        # Abajo, una fila de cierre en negrita no gana a una primera fila que también puede ser el encabezado.
        cierre = orientacion == "abajo" and not _con_th(lineas[0]) and _primera_de_rotulos(rejilla)
        return 0 if cierre else k
    if orientacion == "arriba":
        return _por_numeros(lineas, unir=True)
    if orientacion == "abajo":
        k = _por_numeros(lineas, unir=True)
        return None if k and not _con_numeros_en_columna(lineas[k:]) else k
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


def _repetido(rejilla: Lineas, heredado: Sequence[str]) -> int:
    """Cuántas filas de arriba repiten el encabezado que se hereda; 0 si no lo repiten."""
    for k in range(1, min(len(rejilla), _FILAS_REPETIDAS_MAX) + 1):
        if [_unir([c.texto for c in columna]) for columna in zip(*rejilla[:k], strict=True)] == list(heredado):
            return k
    return 0


def _encabezado(rejilla: Lineas, heredado: Sequence[str] | None) -> tuple[Orientacion, int]:
    """Dónde está el encabezado y cuántas líneas ocupa; con 0, o se hereda (`arriba`) o no hay.

    Con un encabezado `heredado`, solo lo desplaza una primera fila marcada o que lo repita.
    """
    if heredado is not None:
        return "arriba", _de_marcas(rejilla, "arriba") or _repetido(rejilla, heredado)
    for orientacion in _BORDES_DE_INICIO:  # las marcas donde empieza la lectura mandan sobre los números
        if k := _de_marcas(rejilla, orientacion):
            # Una primera columna solo en negrita no gana a unos rótulos arriba reconocibles por los números.
            columna_th = _con_th(_lineas(rejilla, "izquierda")[0])
            if orientacion == "arriba" or columna_th or not _por_numeros(rejilla, unir=True):
                return orientacion, k
    for orientacion in _BORDES_DE_FILA:
        lineas = _de_cualquiera(rejilla, orientacion)
        if lineas is None:
            return "sin_encabezado", 0
        if lineas:
            return orientacion, lineas
    for orientacion in _BORDES_DE_COLUMNA:
        if lineas := _de_cualquiera(rejilla, orientacion):
            return orientacion, lineas
    return "sin_encabezado", 0


def _heredado(previo: Sequence[str] | None, ancho: int, columnas: Sequence[int]) -> list[str] | None:
    """Los rótulos de `previo` para las columnas que se conservan de una tabla de `ancho` columnas, o `None`."""
    if previo is None:
        return None
    if len(previo) == ancho:
        return [previo[j] for j in columnas]
    return list(previo) if len(previo) == len(columnas) else None


def _unir(partes: Sequence[str]) -> str:
    """Las partes de un encabezado, sin vacías ni repetidas seguidas (celdas combinadas)."""
    unidas: list[str] = []
    for parte in partes:
        if parte and (not unidas or unidas[-1] != parte):
            unidas.append(parte)
    return " ".join(unidas)


def _es_titulo(fila: list[Celda], columnas: Sequence[int]) -> bool:
    """Si una sola celda combinada ocupa todas las `columnas`."""
    celda = fila[columnas[0]]
    return bool(celda.texto) and all(fila[j] is celda for j in columnas)


def _sin_marca_arriba(rejilla: Lineas, orientacion: Orientacion, heredado: Sequence[str] | None) -> bool:
    return orientacion == "arriba" and heredado is None and not _de_marcas(rejilla, "arriba")


def _es_fila_suelta(fila: list[Celda]) -> bool:
    """Si es una sección o un trozo de fila y no un encabezado.

    Tiene un solo texto, o celdas vacías y algún número. Un encabezado puede dejar vacía una esquina.
    """
    con_texto = {id(c): c for c in fila if c.texto}.values()
    vacias = any(not c.texto for c in fila)
    return len(fila) > 1 and (len(con_texto) < 2 or (vacias and not all(es_rotulo(c.texto) for c in con_texto)))


def _leer_rejilla(
    completas: Lineas, utiles: list[int], previo: Sequence[str] | None, continua: bool
) -> tuple[list[int], Lineas, list[str] | None, Orientacion, int]:
    """Las columnas con texto, la rejilla de esas filas y columnas, lo que hereda y dónde está su encabezado."""
    ancho = len(completas[0])
    columnas = [j for j in range(ancho) if any(completas[i][j].texto for i in utiles)]
    rejilla = [[completas[i][j] for j in columnas] for i in utiles]
    heredado = _heredado(previo, ancho, columnas)
    orientacion, k = _encabezado(rejilla, heredado)
    # La primera fila de una continuación puede ser el final de otra: sin marca no es un encabezado.
    if continua and _sin_marca_arriba(rejilla, orientacion, heredado):
        orientacion, k = "sin_encabezado", 0
    # En una continuación, una fila así marcada no sustituye al encabezado heredado, salvo que lo repita.
    if continua and heredado is not None and k and _es_fila_suelta(rejilla[0]) and not _repetido(rejilla, heredado):
        k = 0
    return columnas, rejilla, heredado, orientacion, k


def normalizar_tabla(
    celdas: Sequence[Sequence[Celda]], *, encabezado_previo: Sequence[str] | None = None, continua: bool = False
) -> TablaNormalizada | None:
    """La tabla con un registro por fila, o `None` si su estructura no se recupera.

    Con `encabezado_previo` (el de la última tabla de la página anterior) y las mismas columnas, contando o sin contar
    las vacías, la tabla lo hereda salvo que su primera fila vaya marcada como encabezado o lo repita. Con `continua`,
    la tabla sigue a otra: sin marca, su primera fila no es un encabezado.

    Una primera fila de una sola celda que abarca toda la tabla, seguida de dos rótulos o más, es su título.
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
    if not utiles:
        return TablaNormalizada([], [], "sin_encabezado")
    linea_titulo = None
    if len(utiles) > 1:
        resto = utiles[1:]
        leida = _leer_rejilla(completas, resto, encabezado_previo, continua)
        columnas, rejilla, _, orientacion, k = leida
        rotulos = {id(c) for c in rejilla[0] if c.texto}
        if orientacion == "arriba" and k and len(rotulos) > 1 and _es_titulo(completas[utiles[0]], columnas):
            linea_titulo, utiles = utiles[0], resto
    if linea_titulo is None:
        leida = _leer_rejilla(completas, utiles, encabezado_previo, continua)
    columnas, rejilla, heredado, orientacion, k = leida
    titulo = "" if linea_titulo is None else completas[linea_titulo][columnas[0]].texto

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
        encabezados = heredado if heredado is not None and orientacion == "arriba" else []
    filas = [[c.texto for c in lineas[i]] for i in cuerpo]
    if (sum(map(len, encabezados)) + 2 * len(encabezados)) * len(filas) > PARES_MAX:
        return None
    registros, lineas_encabezado = [origen[i] for i in cuerpo], [origen[i] for i in cabeza]
    return TablaNormalizada(
        encabezados, filas, orientacion, registros, lineas_encabezado, list(campos), titulo, linea_titulo
    )


def pares(encabezados: Sequence[str], fila: Sequence[str]) -> str | None:
    """`encabezado: valor` de cada celda con texto, unidos; `None` si no queda ninguno."""
    partes = [f"{e}: {v}" if e else v for e, v in zip(encabezados, fila, strict=True) if v]
    return SEPARADOR_CELDAS.join(partes) or None


def encabezado_para_seguir(tabla: TablaNormalizada) -> tuple[str, ...] | None:
    """El encabezado que hereda una tabla que sigue en la página siguiente: solo el de columnas."""
    return tuple(tabla.encabezados) or None if tabla.orientacion in ("arriba", "abajo") else None


def bloques_de_tabla(
    tabla: TablaNormalizada, numero: int, rotulos: Sequence[Sequence[str]] | None = None
) -> list[BloqueDeTabla]:
    """El título y el `encabezado` (si la tabla los trae) y un `fila_tabla` por registro, con `sitio` en la tabla `numero`.

    `rotulos` son los de cada registro, si no todos llevan el mismo encabezado.
    """
    bloques: list[BloqueDeTabla] = []
    if tabla.titulo:
        bloques.append(BloqueDeTabla(tabla.titulo, TipoBloque.encabezado, None, f"tabla {numero}, título", None))
    if tabla.lineas_encabezado:
        texto = SEPARADOR_CELDAS.join(tabla.encabezados)
        bloques.append(BloqueDeTabla(texto, TipoBloque.encabezado, None, f"tabla {numero}, encabezado", None))
    for posicion, fila in enumerate(tabla.filas):
        propios = tabla.encabezados if rotulos is None else rotulos[posicion]
        extraccion = pares(propios, fila) if tabla.encabezados else None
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
            celda = Celda(origen.texto, es_th=origen.es_th, abarca=ancho)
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
