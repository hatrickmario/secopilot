"""Adjuntar, listar y recuperar los documentos de una licitación (FR-02).

La subida no abre el contenido: solo mira la firma, calcula la huella y guarda el original tal cual. La lectura es del
trabajo `lectura`, que queda `pendiente` en la cola (la etapa la registra S1-05).
"""

import hashlib
import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID, uuid4

from secopilot.dominio.bloques import Bloque, ResumenLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.documentos import (
    VENTANA_FIRMA,
    Causa,
    Documento,
    DocumentoEmpresa,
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
    causa_fallo_documento,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import abrir_ejecucion
from secopilot.servicios.licitaciones import LicitacionInexistente, exigir_borrador, obtener_licitacion

registro = logging.getLogger(__name__)

MB = 1024 * 1024
TROZO = 1024 * 1024


@dataclass(frozen=True)
class ArchivoSubido:
    """Un archivo de la petición: el nombre que trae el cliente y su contenido, que se puede releer."""

    nombre: str
    contenido: BinaryIO


@dataclass(frozen=True)
class DocumentoConEstado:
    """El documento con su estado y, si ya se leyó, su resumen; `causa_fallo` solo si falló una etapa.

    `requisitos_descartados` y `paginas_sin_extraer` son `None` mientras no se han extraído sus requisitos.
    """

    documento: Documento | DocumentoEmpresa
    estado: EstadoDocumento
    lectura: ResumenLectura | None = None
    causa_fallo: str | None = None
    requisitos_descartados: int | None = None
    paginas_sin_extraer: tuple[int, ...] | None = None


@dataclass(frozen=True)
class RechazoArchivo:
    nombre: str
    causa: Causa
    existente_id: UUID | None = None  # en un `duplicado` del repositorio, el documento que ya estaba


@dataclass(frozen=True)
class ResultadoAdjuntar:
    guardados: list[DocumentoConEstado]
    rechazados: list[RechazoArchivo]


def _exigir_licitacion(contenedor: Contenedor, licitacion_id: UUID, owner_id: OwnerId) -> None:
    if contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id) is None:
        raise LicitacionInexistente(licitacion_id)


def medir_archivo(contenido: BinaryIO) -> tuple[int, bytes]:
    """El tamaño real y los primeros bytes (la ventana de la firma); deja el cursor al principio."""
    contenido.seek(0, 2)
    tamano = contenido.tell()
    contenido.seek(0)
    inicio = contenido.read(VENTANA_FIRMA)
    contenido.seek(0)
    return tamano, inicio


def huella_contenido(contenido: BinaryIO) -> str:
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
    fila y trabajo `lectura`. Si el encolado falla se borran la fila y el objeto y sale el error original. Un duplicado
    al que le falta el trabajo `lectura` lo recupera. `LicitacionInexistente` si la licitación no es de `owner_id` y `LicitacionPublicada` si ya no es un
    borrador.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    umbrales = contenedor.umbrales
    guardados: list[DocumentoConEstado] = []
    rechazados: list[RechazoArchivo] = []
    for archivo in archivos:
        nombre = nombre_base(archivo.nombre)
        tamano, inicio = medir_archivo(archivo.contenido)
        causa = causa_de_rechazo(
            nombre, umbrales.formatos_admitidos, inicio, tamano, umbrales.subida_max_archivo_mb * MB
        )
        if causa is None:
            huella = huella_contenido(archivo.contenido)
            if _reparar_duplicado(contenedor, licitacion_id, huella, owner_id):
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
        if not _guardar(contenedor, documento, archivo.contenido, owner_id):
            # otra petición adjuntó el mismo contenido entre la comprobación y la inserción
            _reparar_duplicado(contenedor, licitacion_id, huella, owner_id)
            rechazados.append(RechazoArchivo(nombre, Causa.duplicado))
            continue
        try:
            _encolar_lectura(contenedor, documento, owner_id)
        except Exception:
            # Sin trabajo, el documento quedaría «En cola» para siempre y reintentar daría `duplicado`.
            _compensar(contenedor, documento, owner_id)
            raise
        guardados.append(DocumentoConEstado(documento, EstadoDocumento.en_cola))
    return ResultadoAdjuntar(guardados, rechazados)


def limpiar(descripcion: str, accion: Callable[[], None]) -> None:
    """Ejecuta una compensación: si falla, lo registra y sigue, para que salga el error que la provocó."""
    try:
        accion()
    except Exception:
        registro.exception("No se pudo %s al compensar una subida fallida", descripcion)


def _compensar(contenedor: Contenedor, documento: Documento, owner_id: OwnerId) -> None:
    """Deshace la fila y el objeto de un documento cuyo encolado falló. Cada paso se intenta aunque el otro falle."""
    clave = clave_objeto(documento.licitacion_id, documento.id)
    limpiar(
        f"borrar el documento {documento.id}",
        lambda: contenedor.documentos.eliminar(documento.id, licitacion_id=documento.licitacion_id, owner_id=owner_id),
    )
    limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))


def _reparar_duplicado(contenedor: Contenedor, licitacion_id: UUID, huella: str, owner_id: OwnerId) -> bool:
    """`True` si la licitación ya tiene un documento con esa huella; si no tiene trabajo `lectura`, lo encola.

    Cubre el documento que un fallo anterior dejó sin trabajo (`encolar` es idempotente por huella de trabajo).
    """
    existente = contenedor.documentos.obtener_por_huella(licitacion_id, huella, owner_id=owner_id)
    if existente is None:
        return False
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    if not any(t.etapa is Etapa.lectura and t.unidad_id == existente.id for t in trabajos):
        _encolar_lectura(contenedor, existente, owner_id)
    return True


def _guardar(contenedor: Contenedor, documento: Documento, contenido: BinaryIO, owner_id: OwnerId) -> bool:
    """Guarda el objeto y la fila. `False` si la huella ya estaba; no deja el objeto huérfano si algo falla."""
    clave = clave_objeto(documento.licitacion_id, documento.id)
    contenedor.objetos.guardar(clave, contenido, owner_id=owner_id)
    try:
        contenedor.documentos.crear(documento, owner_id=owner_id)
    except DocumentoExistente:
        limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))
        return False
    except Exception:
        limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))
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
    abrir_ejecucion(contenedor, nuevo)  # idempotente: solo el primer trabajo de la versión la abre
    contenedor.trabajos.encolar(nuevo)  # lo último: si falla, no queda un trabajo de un documento que se va a borrar


def listar_documentos(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> list[DocumentoConEstado]:
    """Los documentos de la licitación con su estado, derivado de sus trabajos. `LicitacionInexistente` si no existe."""
    _exigir_licitacion(contenedor, licitacion_id, owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    lecturas = contenedor.bloques.resumenes(licitacion_id, owner_id=owner_id)
    extracciones = contenedor.requisitos.resumenes(licitacion_id, owner_id=owner_id)
    resultado: list[DocumentoConEstado] = []
    for documento in contenedor.documentos.listar(licitacion_id, owner_id=owner_id):
        propios = [t for t in trabajos if t.unidad_id == documento.id]
        extraccion = extracciones.get(documento.id)
        resultado.append(
            DocumentoConEstado(
                documento,
                estado_documento(propios),
                lecturas.get(documento.id),
                causa_fallo_documento(propios),
                extraccion.descartados if extraccion is not None else None,
                extraccion.paginas_sin_extraer if extraccion is not None else None,
            )
        )
    return resultado


def listar_bloques(
    contenedor: Contenedor,
    perfil: Perfil,
    licitacion_id: UUID,
    documento_id: UUID,
    *,
    pagina: int | None = None,
    limite: int,
    desplazamiento: int = 0,
) -> tuple[list[Bloque], int] | None:
    """Los bloques del documento (de una página, si se pide) y su total; un documento sin leer da `([], 0)`.

    `None` si la licitación o el documento no existen, o el documento es de otra licitación. Una empresa solo ve las
    licitaciones publicadas (`CatalogoPublicado`); los documentos son siempre de administración.
    """
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        return None
    if contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION) is None:
        return None
    return contenedor.bloques.listar(
        documento_id,
        ambito_id=licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        pagina=pagina,
        limite=limite,
        desplazamiento=desplazamiento,
    )


def abrir_contenido(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId
) -> tuple[Documento, Iterator[bytes]] | None:
    """El documento y los bytes de su original, o `None` si no existe (o no es de esa licitación o propietario)."""
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    if documento is None:
        return None
    contenido = contenedor.objetos.abrir(clave_objeto(licitacion_id, documento_id), owner_id=owner_id)
    return (documento, contenido) if contenido is not None else None
