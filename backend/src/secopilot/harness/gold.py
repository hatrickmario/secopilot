"""Lectura del gold de `eval/guia-anotacion.md` §8 y traducción de su vocabulario al de la API."""

import json
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from secopilot.harness.emparejamiento import Elemento

TIPOS = {
    "habilitante": "habilitante",
    "ponderable": "criterio_ponderable",
    "especificacion": "especificacion_tecnica",
    "documento": "documento_obligatorio",
}
CATEGORIAS = {"juridica", "financiera", "tecnica", "experiencia", "equipo_de_trabajo", "documental"}


def nombre_canonico(nombre: str) -> str:
    """El nombre de un documento en forma NFC: macOS puede escribir las tildes como un carácter aparte."""
    return unicodedata.normalize("NFC", nombre)


class GoldInvalido(ValueError):
    """El gold tiene un valor que el harness no entiende; el mensaje no copia texto del documento."""


def traducir_tipo(valor: str) -> str:
    if valor in TIPOS:
        return TIPOS[valor]
    if valor in TIPOS.values():
        return valor
    raise GoldInvalido("tipo desconocido en el gold")


def traducir_categoria(valor: str) -> str:
    if valor == "equipo":
        return "equipo_de_trabajo"
    if valor in CATEGORIAS:
        return valor
    raise GoldInvalido("categoría desconocida en el gold")


def leer_gold(ruta: Path) -> list[Elemento]:
    """Los requisitos anotados, en el vocabulario de la API. `orden` es su posición en el archivo."""
    datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    return [
        Elemento(
            id=str(fila["id"]),
            pagina=int(fila["pagina"]),
            texto=str(fila["texto"]),
            orden=orden,
            tipo=traducir_tipo(str(fila["tipo"])),
            categoria=traducir_categoria(str(fila["categoria"])),
        )
        for orden, fila in enumerate(datos["requisitos"])
    ]


# --- Gold v1: varios documentos por proceso (modo partición, EBI-102) -------------------------------------------


@dataclass(frozen=True)
class ElementoDoc:
    """Un requisito anotado y el documento en el que está."""

    id: str
    documento: str
    pagina: int
    texto: str
    tipo: str
    categoria: str


@dataclass(frozen=True)
class Celda:
    documento: str
    pagina: int
    fila: str
    encabezado: str
    valor: str


@dataclass(frozen=True)
class Tramo:
    desde: int
    hasta: int


@dataclass(frozen=True)
class GoldV1:
    """`documentos`: los que se miden, con su tramo de páginas (`None`, el documento entero)."""

    requisitos: list[ElementoDoc]
    documentos: Mapping[str, Tramo | None]
    celdas: list[Celda]
    muestreo_especificaciones: bool

    def mide(self, documento: str, pagina: int) -> bool:
        """Si esa página de ese documento está entre lo anotado."""
        if documento not in self.documentos:
            return False
        tramo = self.documentos[documento]
        return tramo is None or tramo.desde <= pagina <= tramo.hasta


def _exigir_tipo[T](valor: object, clase: type[T], que: str) -> T:
    """`valor` si es de `clase` (un booleano no vale como entero); el mensaje solo dice dónde está el fallo."""
    if not isinstance(valor, clase) or (clase is int and isinstance(valor, bool)):
        raise GoldInvalido(f"{que}: falta o no tiene la forma esperada")
    return valor


def _texto(fila: Mapping[str, Any], campo: str, que: str) -> str:
    valor = _exigir_tipo(fila.get(campo), str, f"{que}, campo «{campo}»")
    if not valor.strip():
        raise GoldInvalido(f"{que}, campo «{campo}»: está vacío")
    return valor


def _pagina(valor: object, que: str) -> int:
    pagina = _exigir_tipo(valor, int, que)
    if pagina < 1:
        raise GoldInvalido(f"{que}: las páginas empiezan en 1")
    return pagina


def _tramo(valor: object, que: str) -> Tramo | None:
    if valor is None:
        return None
    entrada = _exigir_tipo(valor, dict, que)
    if "tramo" not in entrada:
        raise GoldInvalido(f"{que}: falta «tramo»")
    if entrada["tramo"] is None:
        return None
    limites = _exigir_tipo(entrada["tramo"], list, f"{que}, «tramo»")
    if len(limites) != 2:
        raise GoldInvalido(f"{que}: el tramo es [desde, hasta]")
    desde, hasta = (_pagina(limite, f"{que}, «tramo»") for limite in limites)
    if desde > hasta:
        raise GoldInvalido(f"{que}: el tramo es [desde, hasta]")
    return Tramo(desde, hasta)


def _filas[T](
    valor: object,
    nombre: str,
    documentos: Mapping[str, Tramo | None],
    crear: Callable[[Mapping[str, Any], str, str, int], T],
) -> list[T]:
    """Cada entrada de la lista `valor`, con su documento (uno de los anotados) y su página ya comprobados."""
    leidas: list[T] = []
    for posicion, cruda in enumerate(_exigir_tipo(valor, list, f"«{nombre}s» del gold"), start=1):
        que = f"{nombre} {posicion} del gold"
        fila = _exigir_tipo(cruda, dict, que)
        documento = nombre_canonico(_texto(fila, "documento", que))
        if documento not in documentos:
            raise GoldInvalido(f"{que}: su documento no está en «documentos»")
        leidas.append(crear(fila, que, documento, _pagina(fila.get("pagina"), f"{que}, campo «pagina»")))
    return leidas


def _requisito(fila: Mapping[str, Any], que: str, documento: str, pagina: int) -> ElementoDoc:
    return ElementoDoc(
        id=_texto(fila, "id", que),
        documento=documento,
        pagina=pagina,
        texto=_texto(fila, "texto", que),
        tipo=traducir_tipo(_texto(fila, "tipo", que)),
        categoria=traducir_categoria(_texto(fila, "categoria", que)),
    )


def _celda(fila: Mapping[str, Any], que: str, documento: str, pagina: int) -> Celda:
    return Celda(
        documento, pagina, _texto(fila, "fila", que), _texto(fila, "encabezado", que), _texto(fila, "valor", que)
    )


def leer_gold_v1(ruta: Path) -> GoldV1:
    """El gold de un proceso. `GoldInvalido` sin texto del gold ni la ruta de su carpeta."""
    try:
        crudo = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise GoldInvalido("el gold no se pudo leer como JSON en UTF-8") from None
    datos = _exigir_tipo(crudo, dict, "el gold")
    documentos = {
        nombre_canonico(nombre): _tramo(valor, f"documento {posicion} del gold")
        for posicion, (nombre, valor) in enumerate(
            _exigir_tipo(datos.get("documentos"), dict, "«documentos» del gold").items(), start=1
        )
    }
    return GoldV1(
        requisitos=_filas(datos.get("requisitos"), "requisito", documentos, _requisito),
        documentos=documentos,
        celdas=_filas(datos.get("celdas", []), "celda", documentos, _celda),
        muestreo_especificaciones=_exigir_tipo(
            datos.get("muestreo_especificaciones", False), bool, "«muestreo_especificaciones» del gold"
        ),
    )
