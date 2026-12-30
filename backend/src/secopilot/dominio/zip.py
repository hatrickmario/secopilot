"""Reglas de la expansión de un ZIP (FR-02, ADR-008 §3.12) y su resultado. Puro, sin E/S.

Un ZIP puede ser hostil: aquí se decide qué rutas no se admiten, qué entradas se ignoran y cuándo se pasa un límite.
"""

import re
import stat
from collections.abc import Collection
from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.bloques import CAUSA_DOCUMENTO_RETIRADO
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import Documento, DocumentoEmpresa, RechazadoZip, TipoContenido
from secopilot.dominio.trabajos import TipoPropietario

CAUSA_ZIP_ILEGIBLE = "lectura:zip_ilegible"
BYTES_POR_GB = 1024**3
# Archivos que dejan Windows y macOS: no son documentos ni rechazos.
_DEL_SISTEMA = frozenset({"desktop.ini", "thumbs.db", ".ds_store"})
_UNIDAD_DE_WINDOWS = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class LimitesZip:
    """Los límites de `prompts/umbrales.yaml`: entradas y descomprimido son de todo el árbol; la razón, por entrada."""

    entradas_max: int
    anidamiento_max: int  # niveles de ZIP, contando el adjuntado como el 1
    descomprimido_max_bytes: int
    razon_compresion_max: int


def limites_zip(*, entradas_max: int, anidamiento_max: int, descomprimido_max_gb: int, razon_max: int) -> LimitesZip:
    return LimitesZip(entradas_max, anidamiento_max, descomprimido_max_gb * BYTES_POR_GB, razon_max)


def normalizar_separadores(ruta: str) -> str:
    """Algunos ZIP de Windows separan las carpetas con barra invertida."""
    return ruta.replace("\\", "/")


def es_ignorada(ruta: str) -> bool:
    """Un archivo del sistema (`desktop.ini`, `Thumbs.db`, `.DS_Store`) o cualquiera bajo `__MACOSX/`."""
    partes = normalizar_separadores(ruta).split("/")
    return "__MACOSX" in partes[:-1] or partes[-1].lower() in _DEL_SISTEMA


def ruta_insegura(ruta: str, modo_unix: int) -> bool:
    """Ruta vacía, absoluta, con `..` o con unidad de Windows, o una entrada que es un enlace simbólico."""
    normalizada = normalizar_separadores(ruta)
    if stat.S_ISLNK(modo_unix) or not nombre_de_entrada(normalizada):
        return True
    if normalizada.startswith("/") or _UNIDAD_DE_WINDOWS.match(normalizada):
        return True
    return ".." in normalizada.split("/")


def nombre_de_entrada(ruta: str) -> str:
    """La ruta sin segmentos vacíos ni `.`; vacía si no nombra nada."""
    return "/".join(p for p in normalizar_separadores(ruta).split("/") if p not in ("", "."))


def razon_excedida(descomprimidos: int, comprimidos: int, razon_max: int) -> bool:
    """Lo leído de una entrada ya pasa de `razon_max` veces lo que ocupa comprimida."""
    return descomprimidos > razon_max * max(comprimidos, 1)


@dataclass(frozen=True)
class HijoDeZip:
    """Un documento que sale de un ZIP, con la clave de su original ya subido."""

    documento: Documento | DocumentoEmpresa
    clave: str


@dataclass(frozen=True)
class ResultadoExpansion:
    """Lo que deja la etapa `lectura` de un ZIP; lo escribe `AlmacenTrabajos.cerrar`.

    `documento_id` es el del ZIP y `ambito_id`, el de su trabajo (la licitación o la empresa). `recuperados` son hijos
    retirados de un ZIP anterior que este trae iguales: se actualiza su fila, ya como queda (ver `hijos_recuperables`).
    """

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    hijos: tuple[HijoDeZip, ...]
    rechazados: tuple[RechazadoZip, ...]
    causa_retirado: ClassVar[str] = CAUSA_DOCUMENTO_RETIRADO
    recuperados: tuple[Documento, ...] = ()


def hijos_recuperables(zip_nuevo: Documento, documentos: Collection[Documento]) -> dict[str, Documento]:
    """Por huella, lo que `zip_nuevo` puede recuperar de su cadena de reemplazos.

    De cada ZIP de la cadena, los hijos que retiró su reemplazo (mismo `retirado_en` que él); de cada archivo suelto de
    la cadena, él mismo si sigue reemplazado por el siguiente. Lo retirado a mano no vuelve.
    """
    por_id = {d.id: d for d in documentos}
    recuperables: dict[str, Documento] = {}
    vistos = {zip_nuevo.id}
    siguiente = zip_nuevo
    while siguiente.reemplaza_a is not None and siguiente.reemplaza_a not in vistos:
        anterior = por_id[siguiente.reemplaza_a]
        vistos.add(anterior.id)
        if anterior.tipo_contenido is TipoContenido.zip:
            propios = [
                d for d in documentos if d.origen_zip_id == anterior.id and d.retirado_en == anterior.retirado_en
            ]
        else:
            propios = [anterior] if anterior.reemplazado_por == siguiente.id else []
        recuperables.update({d.huella_sha256: d for d in propios if d.retirado_en is not None})
        siguiente = anterior
    return recuperables
