"""Repositorio de documentos de una empresa: cargar, listar y recuperar el original (FR-02, FR-03, FR-27).

Misma subida que la de una licitación (`servicios.documentos`): formato, tamaño y firma, huella, objeto, fila y trabajo
`lectura`. El ámbito de la cola es `repositorio` y su id es el de la empresa; los originales cuelgan de `empresas/{owner_id}/`.
Todo recibe el propietario: una empresa nunca ve ni descarga lo de otra (ADR-008 §3.4).
"""

from collections.abc import Iterator, Sequence
from typing import BinaryIO
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    Causa,
    DocumentoEmpresa,
    DocumentoExistente,
    causa_de_rechazo,
    clave_objeto_empresa,
    nombre_base,
)
from secopilot.dominio.ejecuciones import siguiente_version
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    causa_indexacion_fallida,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    MB,
    ArchivoSubido,
    DocumentoConEstado,
    RechazoArchivo,
    ResultadoAdjuntar,
    huella_contenido,
    limpiar,
    medir_archivo,
)
from secopilot.servicios.ejecuciones import abrir_ejecucion


def cargar(contenedor: Contenedor, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId) -> ResultadoAdjuntar:
    """Guarda cada archivo admitido en el repositorio de la empresa; los demás se rechazan con su causa.

    Mismo orden y mismas compensaciones que `servicios.documentos.adjuntar`: si el encolado falla se borran la fila y el
    objeto y sale el error original; un duplicado al que le falta el trabajo `lectura` lo recupera.

    Cada llamada es una ejecución del ámbito `repositorio` de la empresa: su `version_ambito` es la de la última
    ejecución más uno, calculada una sola vez al empezar. Todos los archivos de la llamada, y las etapas que se encadenan
    tras su lectura, comparten esa versión. Dos cargas simultáneas que calculen la misma versión comparten ejecución
    (la apertura es idempotente); es un reparto de trabajos entre ejecuciones, no una pérdida de datos.
    """
    version = _version_de_la_carga(contenedor, owner_id)
    umbrales = contenedor.umbrales
    guardados: list[DocumentoConEstado] = []
    rechazados: list[RechazoArchivo] = []
    for archivo in archivos:
        nombre = nombre_base(archivo.nombre)
        tamano, inicio = medir_archivo(archivo.contenido)
        causa = causa_de_rechazo(
            nombre, umbrales.formatos_admitidos, inicio, tamano, umbrales.subida_max_archivo_mb * MB
        )
        existente = None
        if causa is None:
            huella = huella_contenido(archivo.contenido)
            existente = _reparar_duplicado(contenedor, huella, owner_id, version)
            if existente is not None:
                causa = Causa.duplicado
        if causa is not None:
            rechazados.append(RechazoArchivo(nombre, causa, existente.id if existente is not None else None))
            continue
        documento = DocumentoEmpresa(
            id=uuid4(),
            nombre=nombre,
            huella_sha256=huella,
            tamano_bytes=tamano,
            creado_en=en_utc(contenedor.reloj()),
        )
        if not _guardar(contenedor, documento, archivo.contenido, owner_id):
            # otra petición cargó el mismo contenido entre la comprobación y la inserción
            existente = _reparar_duplicado(contenedor, huella, owner_id, version)
            rechazados.append(RechazoArchivo(nombre, Causa.duplicado, existente.id if existente is not None else None))
            continue
        try:
            _encolar_lectura(contenedor, documento, owner_id, version)
        except Exception:
            _compensar(contenedor, documento, owner_id)
            raise
        guardados.append(DocumentoConEstado(documento, EstadoDocumento.en_cola))
    return ResultadoAdjuntar(guardados, rechazados)


def _version_de_la_carga(contenedor: Contenedor, owner_id: OwnerId) -> int:
    ultima = contenedor.ejecuciones.ultima(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    return siguiente_version(ultima.version_ambito if ultima is not None else None)


def _compensar(contenedor: Contenedor, documento: DocumentoEmpresa, owner_id: OwnerId) -> None:
    """Deshace la fila y el objeto de un documento cuyo encolado falló. Cada paso se intenta aunque el otro falle."""
    clave = clave_objeto_empresa(owner_id, documento.id)
    limpiar(
        f"borrar el documento {documento.id}",
        lambda: contenedor.documentos_empresa.eliminar(documento.id, owner_id=owner_id),
    )
    limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))


def _reparar_duplicado(contenedor: Contenedor, huella: str, owner_id: OwnerId, version: int) -> DocumentoEmpresa | None:
    """El documento del repositorio con esa huella, o `None`; si no tiene trabajo `lectura`, lo encola."""
    existente = contenedor.documentos_empresa.obtener_por_huella(huella, owner_id=owner_id)
    if existente is None:
        return None
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    if not any(t.etapa is Etapa.lectura and t.unidad_id == existente.id for t in trabajos):
        _encolar_lectura(contenedor, existente, owner_id, version)
    return existente


def _guardar(contenedor: Contenedor, documento: DocumentoEmpresa, contenido: BinaryIO, owner_id: OwnerId) -> bool:
    """Guarda el objeto y la fila. `False` si la huella ya estaba; no deja el objeto huérfano si algo falla."""
    clave = clave_objeto_empresa(owner_id, documento.id)
    contenedor.objetos.guardar(clave, contenido, owner_id=owner_id)
    try:
        contenedor.documentos_empresa.crear(documento, owner_id=owner_id)
    except DocumentoExistente:
        limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))
        return False
    except Exception:
        limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))
        raise
    return True


def _encolar_lectura(contenedor: Contenedor, documento: DocumentoEmpresa, owner_id: OwnerId, version: int) -> None:
    """Un trabajo `lectura` por documento, en el ámbito `repositorio` de la empresa (su id es el de la empresa)."""
    nuevo = NuevoTrabajo(
        tipo_propietario=TipoPropietario.empresa,
        owner_id=owner_id,
        ambito=Ambito.repositorio,
        ambito_id=owner_id,
        etapa=Etapa.lectura,
        unidad_id=documento.id,
        version_ambito=version,
    )
    abrir_ejecucion(contenedor, nuevo)  # idempotente: solo el primer trabajo de la versión la abre
    contenedor.trabajos.encolar(nuevo)  # lo último: si falla, no queda un trabajo de un documento que se va a borrar


def listar_documentos(contenedor: Contenedor, *, owner_id: OwnerId) -> list[DocumentoConEstado]:
    """Los documentos del repositorio de la empresa con su estado, derivado de sus trabajos."""
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, owner_id, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id
    )
    lecturas = contenedor.bloques.resumenes(owner_id, owner_id=owner_id)  # el ámbito de la lectura es la empresa
    resultado: list[DocumentoConEstado] = []
    for documento in contenedor.documentos_empresa.listar(owner_id=owner_id):
        propios = [t for t in trabajos if t.unidad_id == documento.id]
        estado = estado_documento(propios)
        causa = None
        if estado is EstadoDocumento.error_lectura:
            causa = next(
                (t.causa_fallo for t in propios if t.etapa is Etapa.lectura and t.estado is EstadoTrabajo.fallido), None
            )
        elif estado is EstadoDocumento.indexacion_fallida:
            causa = causa_indexacion_fallida(propios)
        resultado.append(DocumentoConEstado(documento, estado, lecturas.get(documento.id), causa))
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
