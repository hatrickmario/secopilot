"""Lo común a los lectores (S2-03): el resultado de una lectura, las unidades de extracción y los topes.

Una unidad es lo que se le pide al modelo de una vez: la página en un PDF y, en los demás formatos, un tramo de bloques
consecutivos. Un bloque no se parte nunca.

Los topes protegen al worker de un archivo hostil; pasarse de cualquiera deja el documento `…_ilegible`.
"""

import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from io import BytesIO

from secopilot.dominio.bloques import TipoBloque

UNIDAD_CARACTERES = 3000
LONGITUD_LOCALIZADOR = 255
BLOQUES_MAX = 100_000
TEXTO_BLOQUE_MAX = 1_000_000  # `bloques.texto` es MEDIUMTEXT
TEXTO_TOTAL_MAX = 20_000_000
# DOCX y XLSX son ZIP: lo que de verdad se descomprime, sumando todas las entradas.
DESCOMPRIMIDO_MAX = 200 * 1024 * 1024
ENTRADAS_MAX = 5000
_TROZO = 64 * 1024
_PARTES_XML = (".xml", ".rels", ".vml")


class LecturaFallida(Exception):
    """El documento no se puede leer; `causa` es `lectura:<formato>_ilegible` o `lectura:pdf_cifrado`."""

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


@dataclass(frozen=True)
class Caja:
    """Rectángulo en puntos PDF con el origen arriba a la izquierda."""

    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class BloqueLeido:
    """Un bloque de una unidad. Solo un PDF tiene `caja`; `seccion` es de las preguntas de la página HTML."""

    texto: str
    tipo: TipoBloque
    localizador: str
    caja: Caja | None = None
    orden: int = 0
    seccion: str | None = None


@dataclass(frozen=True)
class Unidad:
    numero: int
    requiere_ocr: bool
    bloques: list[BloqueLeido]


@dataclass(frozen=True)
class Lectura:
    unidades: list[Unidad]


def acotar(bloques: Iterable[BloqueLeido], causa: str) -> list[BloqueLeido]:
    """Los bloques, cortando en cuanto pasan de `BLOQUES_MAX` o de los topes de texto (`LecturaFallida`)."""
    aceptados: list[BloqueLeido] = []
    total = 0
    for bloque in bloques:
        total += len(bloque.texto)
        if len(aceptados) >= BLOQUES_MAX or len(bloque.texto) > TEXTO_BLOQUE_MAX or total > TEXTO_TOTAL_MAX:
            raise LecturaFallida(causa)
        aceptados.append(bloque)
    return aceptados


def por_caracteres(bloques: Sequence[BloqueLeido]) -> list[list[BloqueLeido]]:
    """Tramos consecutivos de hasta `UNIDAD_CARACTERES`; un bloque mayor va solo."""
    tramos: list[list[BloqueLeido]] = []
    largo = 0
    for bloque in bloques:
        if not tramos or largo + len(bloque.texto) > UNIDAD_CARACTERES:
            tramos.append([])
            largo = 0
        tramos[-1].append(bloque)
        largo += len(bloque.texto)
    return tramos


def unidades(tramos: Iterable[Sequence[BloqueLeido]]) -> Lectura:
    """Numera las unidades desde 1 y sus bloques desde 0. Un documento sin texto es una unidad vacía."""
    numeradas = [
        Unidad(numero, False, [replace(b, orden=orden) for orden, b in enumerate(tramo)])
        for numero, tramo in enumerate((t for t in tramos if t), start=1)
    ]
    return Lectura(numeradas or [Unidad(1, False, [])])


def comprobar_ooxml(contenido: bytes, causa: str) -> None:
    """Que el ZIP de un DOCX o un XLSX se pueda entregar a su biblioteca; `LecturaFallida` si no.

    Descomprime cada entrada por trozos y cuenta lo que sale de verdad. OOXML no admite DTD: una parte XML con
    `<!DOCTYPE` se rechaza antes de que ningún analizador XML la vea. Lanza lo que lance `zipfile` con un ZIP roto.
    """
    with zipfile.ZipFile(BytesIO(contenido)) as archivo:
        entradas = archivo.infolist()
        if len(entradas) > ENTRADAS_MAX:
            raise LecturaFallida(causa)
        total = 0
        for info in entradas:
            # Los demás métodos descomprimen sin tope de memoria.
            if info.flag_bits & 0x1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise LecturaFallida(causa)
            es_xml = info.filename.lower().endswith(_PARTES_XML)  # una imagen SVG sí puede traer su DTD
            with archivo.open(info) as origen:
                cola = b""
                while trozo := origen.read(_TROZO):
                    total += len(trozo)
                    # sin los ceros, el texto ASCII de un XML en UTF-16 se lee como en UTF-8
                    ventana = cola + trozo.replace(b"\x00", b"")
                    if total > DESCOMPRIMIDO_MAX or (es_xml and b"<!DOCTYPE" in ventana):
                        raise LecturaFallida(causa)
                    cola = ventana[-8:]
