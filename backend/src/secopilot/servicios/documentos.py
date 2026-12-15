"""Adjuntar, listar y recuperar los documentos de una licitación (FR-02).

La subida no abre el contenido: solo mira la firma, calcula la huella y guarda el original tal cual. La lectura es del
trabajo `lectura`, que queda `pendiente` en la cola (la etapa la registra S1-05).
"""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    VENTANA_FIRMA,
    Causa,
    Documento,
    DocumentoExistente,
    causa_de_rechazo,
    clave_objeto,
    nombre_base,
)
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import abrir_ejecucion

MB = 1024 * 1024
TROZO = 1024 * 1024


class LicitacionInexistente(Exception):
    """La licitación no existe, o no es de quien la pide."""


@dataclass(frozen=True)
class ArchivoSubido:
    """Un archivo de la petición: el nombre que trae el cliente y su contenido, que se puede releer."""

    nombre: str
    contenido: BinaryIO


@dataclass(frozen=True)
class DocumentoConEstado:
    documento: Documento
    estado: EstadoDocumento


@dataclass(frozen=True)
class RechazoArchivo:
    nombre: str
    causa: Causa


@dataclass(frozen=True)
class ResultadoAdjuntar:
    guardados: list[DocumentoConEstado]
    rechazados: list[RechazoArchivo]


def _exigir_licitacion(contenedor: Contenedor, licitacion_id: UUID, owner_id: OwnerId) -> None:
    if contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id) is None:
        raise LicitacionInexistente(licitacion_id)


def _medir(contenido: BinaryIO) -> tuple[int, bytes]:
    """El tamaño real y los primeros bytes (la ventana de la firma); deja el cursor al principio."""
    contenido.seek(0, 2)
    tamano = contenido.tell()
    contenido.seek(0)
    inicio = contenido.read(VENTANA_FIRMA)
    contenido.seek(0)
    return tamano, inicio


def _huella(contenido: BinaryIO) -> str:
    resumen = hashlib.sha256()
    while trozo := contenido.read(TROZO):
        resumen.update(trozo)
    contenido.seek(0)
    return resumen.hexdigest()


def adjuntar(
    contenedor: Contenedor, licitacion_id: UUID, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId
) -> ResultadoAdjuntar:
    """Guarda cada archivo admitido; los demás se rechazan con su causa sin afectar al resto ni a lo ya adjuntado.

    Orden por archivo: formato, tamaño y firma (sin leer más de la ventana de la firma), huella y duplicado, objeto,
    fila y trabajo `lectura`. `LicitacionInexistente` si la licitación no es de `owner_id`.
    """
    _exigir_licitacion(contenedor, licitacion_id, owner_id)
    umbrales = contenedor.umbrales
    guardados: list[DocumentoConEstado] = []
    rechazados: list[RechazoArchivo] = []
    for archivo in archivos:
        nombre = nombre_base(archivo.nombre)
        tamano, inicio = _medir(archivo.contenido)
        causa = causa_de_rechazo(
            nombre, umbrales.formatos_admitidos, inicio, tamano, umbrales.subida_max_archivo_mb * MB
        )
        if causa is None:
            huella = _huella(archivo.contenido)
            existentes = contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
            if any(x.huella_sha256 == huella for x in existentes):
                causa = Causa.duplicado
        if causa is not None:
            rechazados.append(RechazoArchivo(nombre, causa))
            continue
        documento = Documento(
            id=uuid4(),
            licitacion_id=licitacion_id,
            nombre=nombre,
            huella_sha256=huella,
            tamano_bytes=tamano,
            creado_en=en_utc(contenedor.reloj()),
        )
        if _guardar(contenedor, documento, archivo.contenido, owner_id):
            _encolar_lectura(contenedor, documento, owner_id)
            guardados.append(DocumentoConEstado(documento, EstadoDocumento.en_cola))
        else:  # otra petición adjuntó el mismo contenido entre la comprobación y la inserción
            rechazados.append(RechazoArchivo(nombre, Causa.duplicado))
    return ResultadoAdjuntar(guardados, rechazados)


def _guardar(contenedor: Contenedor, documento: Documento, contenido: BinaryIO, owner_id: OwnerId) -> bool:
    """Guarda el objeto y la fila. `False` si la huella ya estaba; no deja el objeto huérfano si algo falla."""
    clave = clave_objeto(documento.licitacion_id, documento.id)
    contenedor.objetos.guardar(clave, contenido, owner_id=owner_id)
    try:
        contenedor.documentos.crear(documento, owner_id=owner_id)
    except DocumentoExistente:
        contenedor.objetos.eliminar(clave, owner_id=owner_id)
        return False
    except Exception:
        contenedor.objetos.eliminar(clave, owner_id=owner_id)
        raise
    return True


def _encolar_lectura(contenedor: Contenedor, documento: Documento, owner_id: OwnerId) -> None:
    """Un trabajo `lectura` por documento y la ejecución de la versión de la licitación (S1-12b)."""
    licitacion = contenedor.licitaciones.obtener(documento.licitacion_id, owner_id=owner_id)
    assert licitacion is not None  # noqa: S101 - `adjuntar` ya lo comprobó
    nuevo = NuevoTrabajo(
        tipo_propietario=TipoPropietario.administracion,
        owner_id=owner_id,
        ambito=Ambito.licitacion,
        ambito_id=documento.licitacion_id,
        etapa=Etapa.lectura,
        unidad_id=documento.id,
        version_ambito=licitacion.version_extraccion,
    )
    contenedor.trabajos.encolar(nuevo)
    abrir_ejecucion(contenedor, nuevo)  # idempotente: solo el primer trabajo de la versión la abre


def listar_documentos(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> list[DocumentoConEstado]:
    """Los documentos de la licitación con su estado, derivado de sus trabajos. `LicitacionInexistente` si no existe."""
    _exigir_licitacion(contenedor, licitacion_id, owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    return [
        DocumentoConEstado(x, estado_documento(t for t in trabajos if t.unidad_id == x.id))
        for x in contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
    ]


def abrir_contenido(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId
) -> tuple[Documento, Iterator[bytes]] | None:
    """El documento y los bytes de su original, o `None` si no existe (o no es de esa licitación o propietario)."""
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    if documento is None:
        return None
    contenido = contenedor.objetos.abrir(clave_objeto(licitacion_id, documento_id), owner_id=owner_id)
    return (documento, contenido) if contenido is not None else None
