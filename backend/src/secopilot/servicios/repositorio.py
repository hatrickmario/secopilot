"""Repositorio de documentos de una empresa: cargar, listar y recuperar el original (FR-02, FR-03, FR-27).

La subida es la misma que la de una licitación (`servicios.subida`). El ámbito de la cola es `repositorio` y su id es el
de la empresa; los originales cuelgan de `empresas/{owner_id}/`.
Todo recibe el propietario: una empresa nunca ve ni descarga lo de otra (ADR-008 §3.4).
"""

from collections.abc import Iterator, Sequence
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import DocumentoEmpresa, clave_objeto_empresa
from secopilot.dominio.ejecuciones import siguiente_version
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    TipoPropietario,
    causa_indexacion_fallida,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, DocumentoConEstado, ResultadoAdjuntar, rechazados_de
from secopilot.servicios.subida import DestinoRepositorio, subir


def cargar(
    contenedor: Contenedor, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId, admite_zip: bool = True
) -> ResultadoAdjuntar:
    """Guarda cada archivo admitido en el repositorio de la empresa; los demás se rechazan con su causa.

    El flujo es el de `servicios.subida`; un rechazo por `duplicado` trae el documento que ya estaba.

    Cada llamada es una ejecución del ámbito `repositorio` de la empresa: su `version_ambito` es la de la última
    ejecución más uno, calculada una sola vez al empezar. Todos los archivos de la llamada, y las etapas que se encadenan
    tras su lectura, comparten esa versión. Dos cargas simultáneas que calculen la misma versión comparten ejecución
    (la apertura es idempotente); es un reparto de trabajos entre ejecuciones, no una pérdida de datos.
    """
    destino = DestinoRepositorio(_version_de_la_carga(contenedor, owner_id), admite_zip)
    return subir(contenedor, destino, archivos, owner_id=owner_id)


def _version_de_la_carga(contenedor: Contenedor, owner_id: OwnerId) -> int:
    ultima = contenedor.ejecuciones.ultima(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    return siguiente_version(ultima.version_ambito if ultima is not None else None)


def listar_documentos(contenedor: Contenedor, *, owner_id: OwnerId) -> list[DocumentoConEstado]:
    """Los documentos del repositorio de la empresa con su estado, derivado de sus trabajos."""
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    lecturas = contenedor.bloques.resumenes(owner_id, owner_id=owner_id)  # el ámbito de la lectura es la empresa
    rechazos = contenedor.documentos_empresa.rechazados(owner_id=owner_id)
    documentos = contenedor.documentos_empresa.listar(owner_id=owner_id)
    avances = contenedor.ocr.progresos([d.id for d in documentos], owner_id=owner_id)
    resultado: list[DocumentoConEstado] = []
    for documento in documentos:
        propios = [t for t in trabajos if t.unidad_id == documento.id]
        estado = estado_documento(propios)
        causa = None
        if estado is EstadoDocumento.error_lectura:
            causa = next(
                (t.causa_fallo for t in propios if t.etapa is Etapa.lectura and t.estado is EstadoTrabajo.fallido), None
            )
        elif estado is EstadoDocumento.indexacion_fallida:
            causa = causa_indexacion_fallida(propios)
        resultado.append(
            DocumentoConEstado(
                documento,
                estado,
                lecturas.get(documento.id),
                causa,
                rechazados=rechazados_de(documento, estado, rechazos),
                paginas_ocr=avances.get(documento.id),
            )
        )
    return resultado


def abrir_contenido(
    contenedor: Contenedor, documento_id: UUID, *, owner_id: OwnerId
) -> tuple[DocumentoEmpresa, Iterator[bytes]] | None:
    """El documento y los bytes de su original, o `None` si no existe o es de otra empresa."""
    documento = contenedor.documentos_empresa.obtener(documento_id, owner_id=owner_id)
    if documento is None:
        return None
    contenido = contenedor.objetos.abrir(clave_objeto_empresa(owner_id, documento_id), owner_id=owner_id)
    return (documento, contenido) if contenido is not None else None
