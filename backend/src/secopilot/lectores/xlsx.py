"""Lector de XLSX con openpyxl (ADR-005, FR-05): un bloque por celda con contenido, con su hoja y coordenada.

Cada hoja es una unidad, partida en tramos de 200 filas con contenido. Se leen también las hojas ocultas; las de gráfico
no tienen celdas. Una celda combinada solo tiene valor en su esquina. Una fórmula de texto cuyo valor calculado es la
cadena vacía no tiene contenido y se omite.

Las hojas se recorren con el analizador de openpyxl y no con `iter_rows`, que rellena huecos hasta la dimensión que
declara el archivo (una hoja falsa `A1:XFD1048576` serían miles de millones de celdas). El libro se abre dos veces: con
`data_only` para el valor calculado y sin él para la fórmula de las celdas que no lo tienen.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, time
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from openpyxl.reader.excel import ExcelReader
from openpyxl.utils.cell import get_column_letter
from openpyxl.worksheet._reader import VALUE_TAG, WorkSheetParser

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.comun import (
    LONGITUD_LOCALIZADOR,
    BloqueLeido,
    Lectura,
    LecturaFallida,
    acotar,
    comprobar_ooxml,
    unidades,
)

CAUSA_ILEGIBLE = "lectura:xlsx_ilegible"
FILAS_POR_UNIDAD = 200
# Por libro, sumando hojas y las dos pasadas: cuentan las celdas vacías con formato y, como una, cada fila sin celdas.
CELDAS_MAX = 2_000_000
HOJAS_MAX = 200


def localizador_de_celda(hoja: str, coordenada: str) -> str:
    """`Hoja1!B3`; una hoja con espacios o signos va entre comillas simples, con las suyas dobladas, como en Excel."""
    nombre = hoja if re.fullmatch(r"\w+", hoja) else "'{}'".format(hoja.replace("'", "''"))
    sobra = len(nombre) + len(coordenada) + 1 - LONGITUD_LOCALIZADOR
    if sobra > 0:  # Excel limita el nombre a 31: solo pasa con un archivo hecho a mano
        nombre = nombre[:-sobra]
    return f"{nombre}!{coordenada}"


def _como_texto(valor: object) -> str:
    """Sin formato regional: fechas en ISO 8601 y los enteros sin decimales."""
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, float):
        return str(int(valor)) if valor.is_integer() else repr(valor)
    if isinstance(valor, datetime):
        return valor.date().isoformat() if valor.time() == time() else valor.isoformat()
    if isinstance(valor, time):
        return valor.isoformat()
    return str(valor)


class _Analizador(WorkSheetParser):
    """El de openpyxl, que confunde el `<v></v>` de una cadena vacía calculada con un valor sin calcular."""

    def parse_cell(self, element: Any) -> Any:
        celda = super().parse_cell(element)
        if celda["value"] is None and element.get("t") == "str" and element.find(VALUE_TAG) is not None:
            celda["value"] = ""
        return celda


@dataclass
class _Gasto:
    """Las celdas leídas del libro."""

    celdas: int = 0

    def sumar(self, celdas: int) -> None:
        self.celdas += celdas
        if self.celdas > CELDAS_MAX:
            raise LecturaFallida(CAUSA_ILEGIBLE)


def _exigir_hojas(contenido: bytes) -> None:
    """El tope de hojas y que no haya dos sobre la misma parte, antes de `load_workbook`, que ya recorre cada una."""
    lector: Any = ExcelReader(BytesIO(contenido), read_only=True, keep_links=False)
    with lector.archive:
        lector.read_manifest()
        lector.read_workbook()
        partes = [relacion.target for _, relacion in lector.parser.find_sheets()]
    if len(partes) > HOJAS_MAX or len(set(partes)) < len(partes):
        raise LecturaFallida(CAUSA_ILEGIBLE)


def _celdas(libro: Any, hoja: Any, gasto: _Gasto) -> Iterator[tuple[int, dict[str, Any]]]:
    """`(fila, celda)` de las celdas que el archivo escribe, sin rellenar huecos."""
    with hoja._get_source() as origen:
        analizador: Any = _Analizador(
            origen,
            hoja._shared_strings,
            data_only=libro.data_only,
            epoch=libro.epoch,
            date_formats=libro._date_formats,
            timedelta_formats=libro._timedelta_formats,
        )
        for fila, celdas in analizador.parse():
            gasto.sumar(max(len(celdas), 1))
            for celda in celdas:
                yield fila, celda


def _formulas(libro: Any, hoja: Any, buscadas: set[tuple[int, int]], gasto: _Gasto) -> dict[tuple[int, int], str]:
    """La fórmula de cada celda de `buscadas` que la tiene."""
    formulas: dict[tuple[int, int], str] = {}
    for _, celda in _celdas(libro, hoja, gasto):
        posicion = (celda["row"], celda["column"])
        if celda["data_type"] == "f" and posicion in buscadas:
            valor = celda["value"]
            texto = valor if isinstance(valor, str) else getattr(valor, "text", None)
            formulas[posicion] = str(texto or "=")
    return formulas


def _bloques_de_hoja(valores: Any, con_formulas: Any, indice: int, gasto: _Gasto) -> list[tuple[int, BloqueLeido]]:
    """`(fila, bloque)` de cada celda con valor o con una fórmula sin él, en el orden del archivo."""
    hoja = valores.worksheets[indice]
    leidas = list(_celdas(valores, hoja, gasto))
    sin_valor = {(c["row"], c["column"]) for _, c in leidas if c["value"] is None}
    formulas = _formulas(con_formulas, con_formulas.worksheets[indice], sin_valor, gasto) if sin_valor else {}
    bloques: list[tuple[int, BloqueLeido]] = []
    for fila, celda in leidas:
        valor, posicion = celda["value"], (celda["row"], celda["column"])
        if valor is None:
            texto, tipo = formulas.get(posicion, ""), TipoBloque.formula_sin_valor
        else:
            texto, tipo = _como_texto(valor), TipoBloque.celda
        if texto.strip():
            coordenada = f"{get_column_letter(celda['column'])}{celda['row']}"
            bloques.append((fila, BloqueLeido(texto, tipo, localizador_de_celda(hoja.title, coordenada))))
    return bloques


def _tramos(valores: Any, con_formulas: Any) -> Iterator[list[BloqueLeido]]:
    gasto = _Gasto()
    for indice in range(len(valores.worksheets)):
        tramo: list[BloqueLeido] = []
        filas = 0
        anterior: int | None = None
        for fila, bloque in _bloques_de_hoja(valores, con_formulas, indice, gasto):
            if fila != anterior:
                anterior = fila
                filas += 1
                if filas > FILAS_POR_UNIDAD:
                    yield tramo
                    tramo, filas = [], 1
            tramo.append(bloque)
        yield tramo


def leer_xlsx(contenido: bytes) -> Lectura:
    """Las celdas de cada hoja. `LecturaFallida` si no es un XLSX legible o pasa de los topes."""
    try:
        comprobar_ooxml(contenido, CAUSA_ILEGIBLE)
        _exigir_hojas(contenido)
        valores = load_workbook(BytesIO(contenido), read_only=True, data_only=True, keep_links=False)
        con_formulas = load_workbook(BytesIO(contenido), read_only=True, keep_links=False)
        tramos: list[list[BloqueLeido]] = []
        total: list[BloqueLeido] = []
        for tramo in _tramos(valores, con_formulas):
            tramos.append(tramo)
            total.extend(tramo)
            acotar(total, CAUSA_ILEGIBLE)
    except LecturaFallida:
        raise
    except Exception:  # un archivo hostil o roto hace fallar a `zipfile` u openpyxl de muchas formas
        raise LecturaFallida(CAUSA_ILEGIBLE) from None
    return unidades(tramos)
