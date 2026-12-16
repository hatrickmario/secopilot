"""Documentos adjuntos a una licitación (FR-02). Reglas puras, sin E/S.

El original se guarda tal cual; aquí solo se decide si se admite (extensión, firma y tamaño) y dónde vive en S3.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId

# La firma de cada formato se busca en los primeros `VENTANA_FIRMA` bytes (design.md de `adjuntar-pdf`).
VENTANA_FIRMA = 1024
LONGITUD_NOMBRE = 255
FIRMAS: dict[str, bytes] = {"pdf": b"%PDF-"}


class Causa(StrEnum):
    """Por qué se rechaza un archivo (valores del contrato de la API)."""

    duplicado = "duplicado"
    formato_no_admitido = "formato_no_admitido"
    firma_no_coincide = "firma_no_coincide"
    tamano_excedido = "tamano_excedido"


@dataclass(frozen=True)
class Documento:
    """Un documento adjuntado a una licitación. La hora es UTC con zona."""

    id: UUID
    licitacion_id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    creado_en: datetime


@dataclass(frozen=True)
class DocumentoEmpresa:
    """Un documento del repositorio de una empresa (FR-03). La empresa es su `owner_id`: no viaja en el documento."""

    id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    creado_en: datetime


class DocumentoExistente(Exception):
    """La licitación (o el repositorio de la empresa) ya tiene un documento con esa huella."""


class ClaveAjena(Exception):
    """La clave del objeto no cuelga del prefijo del propietario que la pide."""


def _tiene_extension(base: str) -> bool:
    return "." in base.lstrip(".")


def nombre_base(nombre: str) -> str:
    """El nombre sin carpetas (separadas por barra o barra invertida), de 255 caracteres como mucho.

    Si hay que recortar, se recorta el cuerpo y se conserva la extensión: un PDF con un nombre largo sigue siendo un PDF.
    """
    base = nombre.replace("\\", "/").rsplit("/", 1)[-1]
    if len(base) <= LONGITUD_NOMBRE:
        return base
    sufijo = "." + base.rsplit(".", 1)[-1] if _tiene_extension(base) else ""
    if len(sufijo) >= LONGITUD_NOMBRE:  # la «extensión» es casi todo el nombre: no hay cuerpo que recortar
        return base[:LONGITUD_NOMBRE]
    return base[: LONGITUD_NOMBRE - len(sufijo)] + sufijo


def extension(nombre: str) -> str:
    """La extensión en minúsculas y sin punto; vacía si no tiene (un nombre que solo empieza por punto no la tiene)."""
    base = nombre_base(nombre)
    return base.rsplit(".", 1)[-1].lower() if _tiene_extension(base) else ""


def firma_coincide(formato: str, inicio: bytes) -> bool:
    """El contenido empieza como el formato dice: la firma está en los primeros 1.024 bytes."""
    firma = FIRMAS.get(formato)
    return firma is not None and firma in inicio[:VENTANA_FIRMA]


def causa_de_rechazo(
    nombre: str, formatos_admitidos: Collection[str], inicio: bytes, tamano: int, limite_bytes: int
) -> Causa | None:
    """La primera causa por la que no se admite el archivo (formato, tamaño y firma, en ese orden), o `None`."""
    formato = extension(nombre)
    if formato not in {f.lower() for f in formatos_admitidos}:
        return Causa.formato_no_admitido
    if tamano > limite_bytes:
        return Causa.tamano_excedido
    if not firma_coincide(formato, inicio):
        return Causa.firma_no_coincide
    return None


def prefijo_objetos(owner_id: OwnerId) -> str:
    """El prefijo de S3 del propietario (ADR-008 §3.4)."""
    return "administracion/" if owner_id == OWNER_ADMINISTRACION else f"empresas/{owner_id}/"


def clave_objeto(licitacion_id: UUID, documento_id: UUID) -> str:
    """La clave del original de un documento de licitación: siempre de administración."""
    return f"{prefijo_objetos(OWNER_ADMINISTRACION)}licitaciones/{licitacion_id}/documentos/{documento_id}"


def clave_objeto_empresa(owner_id: OwnerId, documento_id: UUID) -> str:
    """La clave del original de un documento del repositorio de la empresa: cuelga de `empresas/{owner_id}/`."""
    return f"{prefijo_objetos(owner_id)}documentos/{documento_id}"


def exigir_clave_propia(clave: str, owner_id: OwnerId) -> None:
    """`ClaveAjena` si la clave no cuelga del prefijo de `owner_id`; la usan todos los almacenes de objetos."""
    if not clave.startswith(prefijo_objetos(owner_id)):
        raise ClaveAjena(clave)
