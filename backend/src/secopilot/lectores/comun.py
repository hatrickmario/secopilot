"""Lo común a los lectores (S2-03): el resultado de una lectura, las unidades de extracción y los topes.

Una unidad es lo que se le pide al modelo de una vez: la página en un PDF y, en los demás formatos, un tramo de bloques
consecutivos. Un bloque no se parte nunca.

Los topes protegen al worker de un archivo hostil; pasarse de cualquiera deja el documento `…_ilegible`.
"""

import posixpath
import re
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from io import BytesIO
from xml.etree import ElementTree

from secopilot.dominio.bloques import TipoBloque
from secopilot.lectores.registros_zip import contar_registros

UNIDAD_CARACTERES = 3000
LONGITUD_LOCALIZADOR = 255
BLOQUES_MAX = 100_000
TEXTO_BLOQUE_MAX = 1_000_000  # `bloques.texto` es MEDIUMTEXT
TEXTO_TOTAL_MAX = 20_000_000
# DOCX y XLSX son ZIP: lo que de verdad se descomprime, sumando todas las entradas.
DESCOMPRIMIDO_MAX = 200 * 1024 * 1024
ENTRADAS_MAX = 5000
_TROZO = 64 * 1024
# Firmas de las partes binarias: ninguna puede empezar un XML, así que no se buscan DTD en ellas.
_BINARIOS = (
    b"\x89PNG",
    b"\xff\xd8\xff",  # JPEG
    b"GIF8",
    b"II*\x00",  # TIFF
    b"MM\x00*",
    b"BM",
    b"\x01\x00\x00\x00",  # EMF
    b"\xd7\xcd\xc6\x9a",  # WMF
    b"\xd0\xcf\x11\xe0",  # OLE
    b"PK\x03\x04",
    b"%PDF",
)
_BOMS = (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")
_EBCDIC = b"\x4c\x6f\xa7\x94"  # `<?xm`
_DECLARACION = re.compile(rb"<\?xml\s")
_CODIFICACION = re.compile(rb"""encoding\s*=\s*["']([^"']*)""")
# OOXML es UTF-8 o UTF-16; con otra codificación (UTF-7, EBCDIC) un `<!DOCTYPE` no se ve en los bytes.
_CODIFICACIONES = frozenset(
    {b"utf-8", b"utf-16", b"utf-16le", b"utf-16be", b"us-ascii", b"ascii", b"iso-8859-1", b"windows-1252"}
)
# El único DTD que pasa: el de una imagen SVG, sin subconjunto interno (no puede declarar entidades).
_LITERAL = rb"""(?:"[^"]*"|'[^']*')"""
_DTD_DE_SVG = re.compile(rb"<!DOCTYPE\s+svg(?:\s+(?:PUBLIC\s+" + _LITERAL + rb"|SYSTEM)\s+" + _LITERAL + rb")?\s*>")
# Lo que Word incrusta sin analizarlo como XML (una imagen SVG, un `altChunk` HTML) puede traer su DTD.
_TIPOS_SIN_ANALIZAR = frozenset({"image/svg+xml", "text/html", "application/xhtml+xml"})
_RELACIONES_SIN_ANALIZAR = ("/relationships/image", "/relationships/aFChunk")
# openpyxl abre estas partes por su nombre, declaren lo que declaren.
_NOMBRES_FIJOS = frozenset(
    {"[content_types].xml", "xl/workbook.xml", "xl/styles.xml", "docprops/core.xml", "docprops/custom.xml"}
)
_LIBRO = "xl/workbook.xml"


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
    texto_extraccion: str | None = None


@dataclass(frozen=True)
class Rotulo:
    """Un rótulo de encabezado y los lados de su celda, en las coordenadas de la vista en que se lee la tabla."""

    x0: float
    x1: float
    texto: str


@dataclass(frozen=True)
class Linea:
    """Una línea de texto o una fila de tabla: su caja en la página (`caja`) y en la vista derecha (`vista`)."""

    texto: str
    caja: Caja
    vista: Caja
    negrita: bool = False  # solo se mira en el texto del margen superior


@dataclass(frozen=True)
class Pendiente:
    """Una fila de rótulos sola al final de una página: pasa a encabezado si la tabla sigue en la siguiente.

    `bloques` son el texto, la caja en la página y el sitio de los que la sustituyen.
    """

    rotulos: tuple[Rotulo, ...]
    bloques: tuple[tuple[str, Caja, str], ...]


@dataclass(frozen=True)
class TablaDePagina:
    """Lo que de una tabla hace falta para saber si la de la página siguiente la continúa.

    `caja`, `verticales` y `con_texto` (las que limitan una celda con texto) van en la vista, girada `giro` grados.
    `es_texto` marca un recuadro, que no es una tabla. `alcance` es desde y hasta dónde siguen dibujadas todas sus
    verticales: más allá de `caja` hay una fila cortada por el salto de página, abierta.
    """

    numero: int
    filas: tuple[Linea, ...]
    caja: Caja
    giro: int
    verticales: tuple[float, ...]
    con_texto: tuple[float, ...]
    rotulos: tuple[Rotulo, ...] = ()
    es_texto: bool = False
    pendiente: Pendiente | None = None
    alcance: tuple[float, float] | None = None


@dataclass(frozen=True)
class Geometria:
    """Lo que una página de PDF deja a la siguiente. `lineas` es su texto de fuera de las tablas.

    `encabeza_anterior` es la tabla de la página anterior cuya fila sola resultó ser el encabezado de una de esta.
    """

    arriba: float
    abajo: float
    lineas: tuple[Linea, ...] = ()
    tablas: tuple[TablaDePagina, ...] = ()
    encabeza_anterior: TablaDePagina | None = None


@dataclass(frozen=True)
class Unidad:
    numero: int
    requiere_ocr: bool
    bloques: list[BloqueLeido]
    tabla_sin_estructura: bool = False
    encabezado_final: tuple[str, ...] | None = None  # el de su última tabla, por si sigue en la página siguiente
    geometria: Geometria | None = None  # solo en el texto nativo de un PDF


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


def _inicio_de_parte(inicio: bytes) -> bytes | None:
    """El primer trozo de una parte que puede ser XML, listo para buscarle un DTD; `None` si lo esconde."""
    texto = inicio
    for bom in _BOMS:
        texto = texto.removeprefix(bom)
    texto = texto.replace(b"\x00", b"")
    if texto.startswith(_EBCDIC):
        return None
    if _DECLARACION.match(texto):
        fin = texto.find(b"?>")
        codificacion = _CODIFICACION.search(texto, 0, max(fin, 0))
        if fin < 0 or (codificacion and codificacion[1].lower() not in _CODIFICACIONES):
            return None
    return _DTD_DE_SVG.sub(b" ", texto, count=1)


def _revisar(archivo: zipfile.ZipFile, info: zipfile.ZipInfo, total: int, causa: str) -> tuple[int, bool]:
    """Descomprime la entrada por trozos: lo descomprimido hasta ella y si trae (o esconde) un DTD."""
    with archivo.open(info) as origen:
        trozo = origen.read(_TROZO)
        ventana = None if trozo.startswith(_BINARIOS) else _inicio_de_parte(trozo)
        dtd = ventana is None and not trozo.startswith(_BINARIOS)
        while trozo:
            total += len(trozo)
            if total > DESCOMPRIMIDO_MAX:
                raise LecturaFallida(causa)
            dtd = dtd or (ventana is not None and b"<!DOCTYPE" in ventana)
            cola = b"" if ventana is None else ventana[-8:]
            trozo = origen.read(_TROZO)
            if ventana is not None:  # sin los ceros, el ASCII de un XML en UTF-16 se lee como en UTF-8
                ventana = cola + trozo.replace(b"\x00", b"")
    return total, dtd


def _elementos(archivo: zipfile.ZipFile, nombre: str) -> Iterator[tuple[str, dict[str, str]]]:
    """`(etiqueta sin espacio de nombres, atributos)` de una parte sin DTD."""
    with archivo.open(nombre) as origen:
        for _, elemento in ElementTree.iterparse(origen):  # noqa: S314 - ya se sabe sin DTD
            yield elemento.tag.rsplit("}", 1)[-1], elemento.attrib
            elemento.clear()


def _se_analiza(archivo: zipfile.ZipFile, nombres: Iterable[str]) -> bool:
    """Si alguna de esas partes puede llegar a un analizador XML de python-docx u openpyxl.

    Solo se libra la que declara únicamente tipos que no se analizan, está enlazada solo como imagen o `altChunk` (y no
    desde el libro, cuyas relaciones son las hojas) y no tiene un nombre que openpyxl abra a ciegas. Ni su extensión ni
    su nombre la libran.
    """
    sospechosas = {nombre.lower() for nombre in nombres}
    presentes = archivo.namelist()
    if "[Content_Types].xml" not in presentes or any(n in _NOMBRES_FIJOS or n.endswith(".rels") for n in sospechosas):
        return True
    propios: dict[str, set[str]] = {}
    por_extension: dict[str, set[str]] = {}
    for etiqueta, atributos in _elementos(archivo, "[Content_Types].xml"):
        tipo = atributos.get("ContentType", "")
        if etiqueta == "Override":
            propios.setdefault(atributos.get("PartName", "").lstrip("/").lower(), set()).add(tipo)
        elif etiqueta == "Default":
            por_extension.setdefault(atributos.get("Extension", "").lower(), set()).add(tipo)

    def tipos(parte: str) -> set[str]:
        return propios.get(parte) or por_extension.get(posixpath.splitext(parte)[1][1:], set())

    if any(not tipos(n) or not tipos(n) <= _TIPOS_SIN_ANALIZAR for n in sospechosas):
        return True
    enlazadas: set[str] = set()
    for nombre in presentes:
        carpeta, hoja = posixpath.split(nombre)
        if not nombre.endswith(".rels") or posixpath.basename(carpeta) != "_rels":
            continue
        base = posixpath.dirname(carpeta)
        origen = posixpath.join(base, hoja.removesuffix(".rels")).lower()
        desde_el_libro = origen == _LIBRO or any(
            t.endswith("main+xml") and "wordprocessingml" not in t for t in tipos(origen)
        )
        for etiqueta, atributos in _elementos(archivo, nombre):
            if etiqueta != "Relationship":
                continue
            destino = posixpath.normpath(posixpath.join("/", base, atributos.get("Target", ""))).lstrip("/").lower()
            if destino not in sospechosas:
                continue
            if desde_el_libro or not atributos.get("Type", "").endswith(_RELACIONES_SIN_ANALIZAR):
                return True
            enlazadas.add(destino)
    return enlazadas != sospechosas


def comprobar_ooxml(contenido: bytes, causa: str) -> None:
    """Que el ZIP de un DOCX o un XLSX se pueda entregar a su biblioteca; `LecturaFallida` si no.

    Las entradas se cuentan antes de abrir y después se descomprime cada una por trozos, contando lo que sale de
    verdad. OOXML no admite DTD: una parte con `<!DOCTYPE` que las bibliotecas puedan analizar se rechaza antes de que
    ningún analizador XML la vea (`_se_analiza`). No se miran las que empiezan con la firma de un binario. Lanza lo que
    lance `zipfile` con un ZIP roto.
    """
    registros = contar_registros(BytesIO(contenido), ENTRADAS_MAX)
    if registros > ENTRADAS_MAX:
        raise LecturaFallida(causa)
    with zipfile.ZipFile(BytesIO(contenido)) as archivo:
        entradas = archivo.infolist()
        if len(entradas) > registros:
            raise LecturaFallida(causa)
        total = 0
        con_dtd: list[str] = []
        for info in entradas:
            # Los demás métodos descomprimen sin tope de memoria.
            if info.flag_bits & 0x1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise LecturaFallida(causa)
            total, dtd = _revisar(archivo, info, total, causa)
            if dtd:
                con_dtd.append(info.filename)
        # `_se_analiza` lee los tipos y las relaciones: si alguno trae DTD, está entre `con_dtd` y se rechaza por nombre.
        if con_dtd and _se_analiza(archivo, con_dtd):
            raise LecturaFallida(causa)
