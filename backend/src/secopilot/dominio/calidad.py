"""Calidad de lectura de una unidad de texto (FR-05), la misma para texto nativo y OCR. Reglas puras, sin E/S.

La calidad es la fracción de palabras legibles sobre las que cuentan. Las reglas son las del `design.md` del change
`calidad-lectura`. El umbral lo pone quien llama: vive en `prompts/umbrales.yaml`.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence

_GLIFO_SIN_TEXTO = re.compile(r"\(cid:\d+\)|\ufffd")  # cada uno es una palabra propia
_SIGNOS_DE_LOS_LADOS = ".,;:()[]{}\"'«»¿?¡!"
_NEUTROS = frozenset("-\u2013\u2014•·/|:;,.()%$#°ºª≥≤<>=+±*_")
_VOCALES = frozenset("aeiouáéíóúü")
_DE_UNA_LETRA = frozenset("aeouy")
# Las ligaduras de algunas fuentes (`ﬁ`, `ﬂ`) son las mismas letras. No se usa NFKC: cambiaría `º` por `o`.
_LIGADURAS = str.maketrans({c: unicodedata.normalize("NFKC", c) for c in "\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06"})

_LETRA = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
_ALFABETICA = re.compile(rf"[{_LETRA}]+")
# Ninguna de estas expresiones retrocede más de una vez: el separador nunca está en la clase que le precede.
_NUMERO = re.compile(r"\$?[+-]?\d[\d.,]*%?")
_FECHA_O_RANGO = re.compile(r"\d[\d.,]*(?:[-/]\d[\d.,]*)+")
_IDENTIFICADOR = re.compile(rf"[{_LETRA}\d]+(?:[.\-/_][{_LETRA}\d]+)*")
_ABREVIATURA = re.compile(rf"(?:[{_LETRA}]\.)+[{_LETRA}]?")
_ABREVIATURAS_DE_NUMERO = frozenset({"Nº", "No", "N°"})


def _es_alfabetica_legible(palabra: str) -> bool:
    minusculas = palabra.lower()
    if len(palabra) == 1:
        return minusculas in _DE_UNA_LETRA
    return bool(_VOCALES.intersection(minusculas)) or minusculas.endswith("y")


def _es_legible(palabra: str) -> bool:
    if palabra in _ABREVIATURAS_DE_NUMERO:
        return True
    if _ALFABETICA.fullmatch(palabra):
        return _es_alfabetica_legible(palabra)
    if _NUMERO.fullmatch(palabra) or _FECHA_O_RANGO.fullmatch(palabra) or _ABREVIATURA.fullmatch(palabra):
        return True
    return (
        _IDENTIFICADOR.fullmatch(palabra) is not None
        and any(c.isdigit() for c in palabra)
        and any(c.isalpha() for c in palabra)
    )


def _clasificar(palabra: str) -> bool | None:
    """Si la palabra es legible; `None` si es neutra y no cuenta."""
    if "(cid:" in palabra or "\ufffd" in palabra or any(unicodedata.category(c) == "Cc" for c in palabra):
        return False
    nucleo = palabra.strip(_SIGNOS_DE_LOS_LADOS)
    if all(c in _NEUTROS for c in nucleo):  # también la que queda vacía
        return None
    return _es_legible(nucleo)


def calidad_unidad(texto: str, *, tabla_sin_estructura: bool = False) -> float | None:
    """La calidad de 0 a 1 de una página o unidad, o `None` si no tiene ninguna palabra (la unidad requiere OCR).

    Un texto solo de signos vale 1. Con `tabla_sin_estructura` no pasa de la mitad.
    """
    normalizado = unicodedata.normalize("NFC", texto).translate(_LIGADURAS)
    palabras = _GLIFO_SIN_TEXTO.sub(lambda glifo: f" {glifo[0]} ", normalizado).split()
    if not palabras:
        return None
    contadas = [legible for legible in map(_clasificar, palabras) if legible is not None]
    calidad = round(sum(contadas) / len(contadas), 3) if contadas else 1.0
    return min(calidad, 0.5) if tabla_sin_estructura else calidad


def es_deficiente(calidad: float | None, umbral: float) -> bool:
    """«Lectura deficiente»: estrictamente por debajo del umbral. Sin calidad no hay marca."""
    return calidad is not None and calidad < umbral


def paginas_deficientes(calidades: Sequence[float | None], umbral: float) -> list[int]:
    """Los números de página (desde 1) con la marca; `calidades` va en el orden de las páginas."""
    return [pagina for pagina, calidad in enumerate(calidades, start=1) if es_deficiente(calidad, umbral)]


def calidad_documento(calidades: Iterable[float | None]) -> float | None:
    """La de su peor página, sin contar las que no tienen calidad; `None` si ninguna la tiene."""
    return min((c for c in calidades if c is not None), default=None)
