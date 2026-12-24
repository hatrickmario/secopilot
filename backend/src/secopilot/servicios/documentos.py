"""Adjuntar, listar y recuperar los documentos de una licitación (FR-02).

La subida no abre el contenido: solo mira la firma, calcula la huella y guarda el original tal cual. La lectura es del
trabajo `lectura`, que queda `pendiente` en la cola (la etapa la registra S1-05).
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID

from secopilot.dominio.bloques import AvanceOcr, Bloque, ResumenLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.documentos import (
    Causa,
    Documento,
    DocumentoEmpresa,
    RechazadoZip,
    TipoContenido,
    clave_objeto,
)
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    TipoPropietario,
    causa_fallo_documento,
    estado_documento,
)
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente, exigir_borrador, obtener_licitacion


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
    rechazados: tuple[RechazadoZip, ...] | None = None  # solo en un ZIP ya expandido
    paginas_ocr: AvanceOcr | None = None  # solo si la lectura tiene páginas de OCR y hay motor


def rechazados_de(
    documento: Documento | DocumentoEmpresa, estado: EstadoDocumento, rechazos: dict[UUID, list[RechazadoZip]]
) -> tuple[RechazadoZip, ...] | None:
    """Lo que rechazó un ZIP expandido (su único trabajo, `lectura`, hecho); `None` en lo demás."""
    if documento.tipo_contenido is not TipoContenido.zip or estado is not EstadoDocumento.procesado:
        return None
    return tuple(rechazos.get(documento.id, ()))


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


def adjuntar(
    contenedor: Contenedor, licitacion_id: UUID, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId
) -> ResultadoAdjuntar:
    """Guarda cada archivo admitido; los demás se rechazan con su causa sin afectar al resto ni a lo ya adjuntado.

    El flujo es el de `servicios.subida`. `LicitacionInexistente` si la licitación no es de `owner_id` y
    `LicitacionPublicada` si ya no es un borrador.
    """
    # importación local: `subida` usa los tipos de este módulo
    from secopilot.servicios.subida import DestinoLicitacion, subir

    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    return subir(contenedor, DestinoLicitacion(licitacion_id), archivos, owner_id=owner_id)


def listar_documentos(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> list[DocumentoConEstado]:
    """Los documentos de la licitación con su estado, derivado de sus trabajos. `LicitacionInexistente` si no existe."""
    _exigir_licitacion(contenedor, licitacion_id, owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    lecturas = contenedor.bloques.resumenes(licitacion_id, owner_id=owner_id)
    extracciones = contenedor.requisitos.resumenes(licitacion_id, owner_id=owner_id)
    rechazos = contenedor.documentos.rechazados(licitacion_id, owner_id=owner_id)
    documentos = contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
    avances = contenedor.ocr.progresos([d.id for d in documentos], owner_id=owner_id)
    resultado: list[DocumentoConEstado] = []
    for documento in documentos:
        propios = [t for t in trabajos if t.unidad_id == documento.id]
        extraccion = extracciones.get(documento.id)
        estado = estado_documento(propios)
        resultado.append(
            DocumentoConEstado(
                documento,
                estado,
                lecturas.get(documento.id),
                causa_fallo_documento(propios),
                extraccion.descartados if extraccion is not None else None,
                extraccion.paginas_sin_extraer if extraccion is not None else None,
                rechazados_de(documento, estado, rechazos),
                avances.get(documento.id),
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
