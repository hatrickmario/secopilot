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
# Nombre y ruta interna de un documento que sale de un ZIP (columnas `String(1000)`).
LONGITUD_RUTA = 1000
EXTENSION_ZIP = "zip"
# Un ZIP empieza por una entrada local o, si está vacío, por el final del directorio central.
FIRMAS_ZIP = (b"PK\x03\x04", b"PK\x05\x06")
FIRMA_PDF = b"%PDF-"
FIRMA_OOXML = b"PK\x03\x04"  # DOCX y XLSX son ZIP
FIRMAS_HTML = (b"<html", b"<!doctype html")
ALIAS_DE_EXTENSION = {"htm": "html"}


class Formato(StrEnum):
    """Qué lector lee el documento (valores del contrato); `zip` es el contenedor."""

    pdf = "pdf"
    docx = "docx"
    xlsx = "xlsx"
    html = "html"
    zip = "zip"


class Causa(StrEnum):
    """Por qué se rechaza un archivo (valores del contrato de la API)."""

    duplicado = "duplicado"
    formato_no_admitido = "formato_no_admitido"
    firma_no_coincide = "firma_no_coincide"
    tamano_excedido = "tamano_excedido"
    zip_ruta_insegura = "zip_ruta_insegura"
    zip_limite_excedido = "zip_limite_excedido"
    # Una entrada de un ZIP que no se puede leer: corrupta, cifrada o con un método de compresión no admitido.
    zip_ilegible = "zip_ilegible"


class TipoContenido(StrEnum):
    """Si el documento es un archivo o un ZIP que solo contiene a otros."""

    archivo = "archivo"
    zip = "zip"


@dataclass(frozen=True)
class RechazadoZip:
    """Una entrada de un ZIP que no se convirtió en documento; `existente_id` solo en `duplicado`."""

    ruta_interna: str
    causa: Causa
    existente_id: UUID | None = None


@dataclass(frozen=True)
class Documento:
    """Un documento adjuntado a una licitación. La hora es UTC con zona."""

    id: UUID
    licitacion_id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    creado_en: datetime
    tipo_contenido: TipoContenido = TipoContenido.archivo
    origen_zip_id: UUID | None = None  # el ZIP adjuntado del que sale
    ruta_interna: str | None = None
    formato: Formato = Formato.pdf


@dataclass(frozen=True)
class DocumentoEmpresa:
    """Un documento del repositorio de una empresa (FR-03). La empresa es su `owner_id`: no viaja en el documento."""

    id: UUID
    nombre: str
    huella_sha256: str
    tamano_bytes: int
    creado_en: datetime
    tipo_contenido: TipoContenido = TipoContenido.archivo
    origen_zip_id: UUID | None = None
    ruta_interna: str | None = None
    formato: Formato = Formato.pdf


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


def nombre_con_ruta(ruta: str) -> str:
    """La ruta recortada por la izquierda a `LONGITUD_RUTA` caracteres: se conservan el final y la extensión."""
    return ruta[-LONGITUD_RUTA:]


def extension(nombre: str) -> str:
    """La extensión en minúsculas y sin punto; vacía si no tiene (un nombre que solo empieza por punto no la tiene)."""
    base = nombre_base(nombre)
    return base.rsplit(".", 1)[-1].lower() if _tiene_extension(base) else ""


def formato_de(nombre: str) -> str:
    """El formato que dice la extensión (`.htm` es `html`); vacío si no tiene."""
    sufijo = extension(nombre)
    return ALIAS_DE_EXTENSION.get(sufijo, sufijo)


def firma_coincide(formato: str, inicio: bytes) -> bool:
    """El contenido empieza como el formato dice.

    PDF y HTML, con la firma en los primeros 1.024 bytes (la de HTML, sin distinguir mayúsculas); DOCX y XLSX, en el
    byte 0.
    """
    if formato == Formato.pdf:
        return FIRMA_PDF in inicio[:VENTANA_FIRMA]
    if formato in (Formato.docx, Formato.xlsx):
        return inicio.startswith(FIRMA_OOXML)
    if formato == Formato.html:
        ventana = inicio[:VENTANA_FIRMA].lower()
        return any(firma in ventana for firma in FIRMAS_HTML)
    return False


def firma_de_zip(inicio: bytes) -> bool:
    """El contenido es un ZIP desde el byte 0."""
    return inicio.startswith(FIRMAS_ZIP)


def causa_de_rechazo(
    nombre: str,
    formatos_admitidos: Collection[str],
    inicio: bytes,
    tamano: int,
    limite_bytes: int,
    *,
    admite_zip: bool = False,
) -> Causa | None:
    """La primera causa por la que no se admite el archivo (formato, tamaño y firma, en ese orden), o `None`.

    Con `admite_zip`, un `.zip` se admite como contenedor: no está en `formatos_admitidos` y su firma va en el byte 0.
    """
    formato = formato_de(nombre)
    es_zip = admite_zip and formato == EXTENSION_ZIP
    if not es_zip and formato not in {f.lower() for f in formatos_admitidos}:
        return Causa.formato_no_admitido
    if tamano > limite_bytes:
        return Causa.tamano_excedido
    if not (firma_de_zip(inicio) if es_zip else firma_coincide(formato, inicio)):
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
