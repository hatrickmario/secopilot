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
from datetime import datetime, time
from io import BytesIO
from typing import Any
from xml.etree import ElementTree

from openpyxl import load_workbook
from openpyxl.reader.excel import ExcelReader
from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter
from openpyxl.worksheet._reader import FORMULA_TAG, ROW_TAG, VALUE_TAG, WorkSheetParser

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores import comun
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
# Por libro, sumando hojas; cuentan las celdas vacías con formato. Las filas sin celdas no.
CELDAS_MAX = 2_000_000
# Elementos XML de todas las hojas: un libro con formato hasta la última fila tiene 1.048.576 por hoja.
ELEMENTOS_MAX = 10_000_000
CELDAS_POR_FILA_MAX = 16_384  # las columnas de Excel
_TROZO = 64 * 1024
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
    """El de openpyxl, sin lo que aquí multiplica la memoria y sin confundir una cadena vacía calculada.

    openpyxl toma el `<v></v>` de una cadena vacía calculada por un valor sin calcular, copia una fórmula compartida en
    cada celda que la usa y guarda los atributos de cada fila con formato.
    """

    buscadas: frozenset[tuple[int, int]] = frozenset()  # las celdas cuya fórmula se quiere
    largo = 0  # de las fórmulas de `buscadas`

    def parse_cell(self, element: Any) -> Any:
        celda = super().parse_cell(element)
        if celda["value"] is None and element.get("t") == "str" and element.find(VALUE_TAG) is not None:
            celda["value"] = ""
        return celda

    def parse_row(self, row: Any) -> Any:
        fila = super().parse_row(row)
        self.row_dimensions.clear()
        return fila

    def parse_formula(self, element: Any) -> Any:
        coordenada = element.get("r")
        posicion = coordinate_to_tuple(coordenada) if coordenada else (self.row_counter, self.col_counter)
        if posicion not in self.buscadas:
            formula = element.find(FORMULA_TAG)
            if formula.get("t") == "shared" and formula.text is None:  # copia que nadie va a leer
                return "="
            return super().parse_formula(element)  # type: ignore[no-untyped-call]
        valor = super().parse_formula(element)  # type: ignore[no-untyped-call]
        self.largo += len(_texto_de_formula(valor))
        if self.largo > comun.TEXTO_TOTAL_MAX:
            raise LecturaFallida(CAUSA_ILEGIBLE)
        return valor


def _texto_de_formula(valor: object) -> str:
    """El de una fórmula normal o compartida (`str`) o matricial (`.text`); `=` si no lo tiene."""
    texto = valor if isinstance(valor, str) else getattr(valor, "text", None)
    return str(texto or "=")


class _Recuento:
    """Cuenta los elementos de las hojas según se analizan, sin construir el árbol."""

    def __init__(self) -> None:
        self.elementos = self.celdas = 0
        self._filas: list[int | None] = []  # por elemento abierto: sus hijos si es una fila

    def start(self, etiqueta: str, atributos: dict[str, str]) -> None:
        self.elementos += 1
        if self._filas and self._filas[-1] is not None:  # openpyxl toma por celda cualquier hijo de una fila
            self.celdas += 1
            self._filas[-1] += 1
            if self._filas[-1] > CELDAS_POR_FILA_MAX:
                raise LecturaFallida(CAUSA_ILEGIBLE)
        if self.elementos > ELEMENTOS_MAX or self.celdas > CELDAS_MAX:
            raise LecturaFallida(CAUSA_ILEGIBLE)
        self._filas.append(0 if etiqueta == ROW_TAG else None)

    def end(self, etiqueta: str) -> None:
        self._filas.pop()


def _exigir_hojas(contenido: bytes) -> None:
    """Los topes de las hojas, antes de `load_workbook`, que ya recorre cada una.

    Cuántas hay, que no haya dos sobre la misma parte y cuántas celdas y elementos tienen.
    """
    lector: Any = ExcelReader(BytesIO(contenido), read_only=True, keep_links=False)
    with lector.archive:
        lector.read_manifest()
        lector.read_workbook()
        partes = [relacion.target for _, relacion in lector.parser.find_sheets()]
        if len(partes) > HOJAS_MAX or len(set(partes)) < len(partes):
            raise LecturaFallida(CAUSA_ILEGIBLE)
        recuento = _Recuento()
        for parte in partes:
            if parte not in lector.valid_files:  # openpyxl la omite
                continue
            analizador = ElementTree.XMLParser(target=recuento)  # noqa: S314 - sin DTD: `comprobar_ooxml`
            with lector.archive.open(parte) as origen:
                while trozo := origen.read(_TROZO):
                    analizador.feed(trozo)
            analizador.close()


def _celdas(libro: Any, hoja: Any, buscadas: frozenset[tuple[int, int]] = frozenset()) -> Iterator[tuple[int, Any]]:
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
        analizador.buscadas = buscadas
        for fila, celdas in analizador.parse():
            for celda in celdas:
                yield fila, celda


def _formulas(libro: Any, hoja: Any, buscadas: frozenset[tuple[int, int]]) -> dict[tuple[int, int], str]:
    """La fórmula de cada celda de `buscadas` que la tiene."""
    formulas: dict[tuple[int, int], str] = {}
    for _, celda in _celdas(libro, hoja, buscadas):
        posicion = (celda["row"], celda["column"])
        if celda["data_type"] == "f" and posicion in buscadas:
            formulas[posicion] = _texto_de_formula(celda["value"])
    return formulas


def _bloques_de_hoja(valores: Any, con_formulas: Any, indice: int) -> list[tuple[int, BloqueLeido]]:
    """`(fila, bloque)` de cada celda con valor o con una fórmula sin él, en el orden del archivo."""
    hoja = valores.worksheets[indice]
    leidas = list(_celdas(valores, hoja))
    sin_valor = frozenset((c["row"], c["column"]) for _, c in leidas if c["value"] is None)
    formulas = _formulas(con_formulas, con_formulas.worksheets[indice], sin_valor) if sin_valor else {}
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
    for indice in range(len(valores.worksheets)):
        tramo: list[BloqueLeido] = []
        filas = 0
        anterior: int | None = None
        for fila, bloque in _bloques_de_hoja(valores, con_formulas, indice):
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
