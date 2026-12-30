"""Adjuntar, listar y recuperar los documentos de una licitación (FR-02).

La subida no abre el contenido: solo mira la firma, calcula la huella y guarda el original tal cual. La lectura es del
trabajo `lectura`, que queda `pendiente` en la cola (la etapa la registra S1-05).
"""

import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import BinaryIO
from uuid import UUID

from secopilot.dominio.bloques import AvanceOcr, Bloque, ResumenLectura
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.documentos import (
    Causa,
    CorreccionClasificacion,
    Documento,
    DocumentoEmpresa,
    DocumentoEnProceso,
    DocumentoNoReextraible,
    DocumentoRetirado,
    RechazadoZip,
    TipoContenido,
    Vigencia,
    clave_objeto,
)
from secopilot.dominio.trabajos import (
    ETAPAS_DE_DOCUMENTO,
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    causa_fallo_documento,
    estado_documento,
    trabajo_fallido_documento,
)
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import abrir_ejecucion
from secopilot.servicios.licitaciones import LicitacionInexistente, exigir_borrador, obtener_licitacion
from secopilot.servicios.precedencia import encolar_pendientes, vigencias_del_sistema

registro = logging.getLogger(__name__)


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
    vigencia_sistema: Vigencia | None = None  # la calculada; `None` en un ZIP
    trabajo_fallido_id: UUID | None = None  # el que explica el estado; `None` si está retirado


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


class DocumentoInexistente(LookupError):
    """La licitación no tiene ese documento."""


class ReemplazoRechazado(Exception):
    """El archivo que reemplaza a un documento no se admite, o ya está en la licitación (`causa` `duplicado`)."""

    def __init__(self, causa: Causa) -> None:
        super().__init__(causa)
        self.causa = causa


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
    calculadas = vigencias_del_sistema(documentos)
    resultado: list[DocumentoConEstado] = []
    for documento in documentos:
        propios = [t for t in trabajos if t.unidad_id == documento.id]
        extraccion = extracciones.get(documento.id)
        rol_fijado = documento.clasificacion.rol_usuario is not None
        estado = estado_documento(propios, rol_fijado=rol_fijado)
        fallido = None if documento.retirado_en else trabajo_fallido_documento(propios, rol_fijado=rol_fijado)
        resultado.append(
            DocumentoConEstado(
                documento,
                estado,
                lecturas.get(documento.id),
                causa_fallo_documento(propios, rol_fijado=rol_fijado),
                extraccion.descartados if extraccion is not None else None,
                extraccion.paginas_sin_extraer if extraccion is not None else None,
                rechazados_de(documento, estado, rechazos),
                avances.get(documento.id),
                calculadas.get(documento.id),
                fallido.id if fallido is not None else None,
            )
        )
    return resultado


def corregir_documento(
    contenedor: Contenedor,
    licitacion_id: UUID,
    documento_id: UUID,
    correccion: CorreccionClasificacion,
    *,
    owner_id: OwnerId,
) -> DocumentoConEstado:
    """Guarda los valores del usuario (ya validados) y devuelve el documento (FR-06).

    Después se encola la extracción de los documentos que la corrección deja vigentes y sin ella, también la del que
    falló al clasificarse si se le fija el rol. `LicitacionInexistente`, `LicitacionPublicada` o
    `DocumentoInexistente`.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    if contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id) is None:
        raise DocumentoInexistente(documento_id)
    contenedor.documentos.corregir(documento_id, correccion, licitacion_id=licitacion_id, owner_id=owner_id)
    # Después de guardar: así, el cierre de una clasificación que falle a la vez ve el rol, o aquí se ve su fallo.
    encolar_pendientes(contenedor, licitacion_id, owner_id=owner_id)
    return _con_estado(contenedor, licitacion_id, documento_id, owner_id=owner_id)


def retirar_documento(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId
) -> DocumentoConEstado:
    """Retira el documento del borrador, con los hijos de un ZIP, y lo devuelve (FR-30). No borra nada.

    Retirar uno ya retirado no cambia nada. `LicitacionInexistente`, `LicitacionPublicada` o `DocumentoInexistente`.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    if documento is None:
        raise DocumentoInexistente(documento_id)
    if documento.retirado_en is None:
        # Anota primero: retirar puede cumplir una condición de publicación (S2-plan §4.11).
        retirados = escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=owner_id,
            orden="anotar_antes",
            escribir=lambda: contenedor.documentos.retirar(
                documento_id, licitacion_id=licitacion_id, owner_id=owner_id, retirado_en=contenedor.reloj()
            ),
            deshacer=lambda _: None,  # `anotar_antes` nunca deshace
        )
        _tras_retirar(contenedor, licitacion_id, retirados, owner_id=owner_id)
    return _con_estado(contenedor, licitacion_id, documento_id, owner_id=owner_id)


def reextraer_documento(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId
) -> DocumentoConEstado:
    """Vuelve a leer el documento desde su original y repite su cadena de trabajos, con una revisión más (FR-30).

    `LicitacionInexistente`, `DocumentoInexistente`, `LicitacionPublicada`, `DocumentoRetirado`,
    `DocumentoNoReextraible` (un ZIP) o `DocumentoEnProceso`, en ese orden.
    """
    _exigir_licitacion(contenedor, licitacion_id, owner_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    if documento is None:
        raise DocumentoInexistente(documento_id)
    licitacion = exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    if documento.retirado_en is not None:
        raise DocumentoRetirado(documento_id)
    if documento.tipo_contenido is TipoContenido.zip:
        raise DocumentoNoReextraible(documento_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    sin_terminar = (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso)
    if any(
        t.unidad_id == documento_id and t.etapa in ETAPAS_DE_DOCUMENTO and t.estado in sin_terminar for t in trabajos
    ):
        raise DocumentoEnProceso(documento_id)
    lectura = NuevoTrabajo(
        tipo_propietario=TipoPropietario.administracion,
        owner_id=owner_id,
        ambito=Ambito.licitacion,
        ambito_id=licitacion_id,
        etapa=Etapa.lectura,
        unidad_id=documento_id,
        version_ambito=licitacion.version_extraccion,
    )
    abrir_ejecucion(contenedor, lectura)
    # Anota antes y el almacén escribe todo en una transacción que vuelve a comprobarlo, como al reintentar.
    escribir_en_borrador(
        contenedor,
        licitacion_id,
        owner_id=owner_id,
        orden="anotar_antes",
        escribir=lambda: contenedor.trabajos.reextraer(lectura),
        deshacer=lambda _: None,  # `anotar_antes` nunca deshace
    )
    return _con_estado(contenedor, licitacion_id, documento_id, owner_id=owner_id)


def reemplazar_documento(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, archivo: ArchivoSubido, *, owner_id: OwnerId
) -> DocumentoConEstado:
    """Pone `archivo` en el lugar del documento, que queda retirado, y devuelve el nuevo, `en_cola` (FR-30).

    `LicitacionInexistente`, `LicitacionPublicada`, `DocumentoInexistente`, `DocumentoRetirado` o `ReemplazoRechazado`.
    """
    # importación local: `subida` usa los tipos de este módulo
    from secopilot.servicios.subida import reemplazar

    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    anterior = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    if anterior is None:
        raise DocumentoInexistente(documento_id)
    if anterior.retirado_en is not None:
        raise DocumentoRetirado(documento_id)
    resultado = reemplazar(contenedor, anterior, archivo, owner_id=owner_id)
    if isinstance(resultado, RechazoArchivo):
        raise ReemplazoRechazado(resultado.causa)
    nuevo, retirados = resultado
    calculadas: dict[UUID, Vigencia] = {}
    try:
        calculadas = vigencias_del_sistema(contenedor.documentos.listar(licitacion_id, owner_id=owner_id))
    except Exception:  # el reemplazo ya está hecho
        registro.exception("No se pudo calcular la vigencia tras reemplazar en la licitación %s", licitacion_id)
    _tras_retirar(contenedor, licitacion_id, retirados, owner_id=owner_id)
    return DocumentoConEstado(nuevo, EstadoDocumento.en_cola, vigencia_sistema=calculadas.get(nuevo.id))


def _tras_retirar(contenedor: Contenedor, licitacion_id: UUID, retirados: Sequence[UUID], *, owner_id: OwnerId) -> None:
    """Purga la caché de OCR de lo que ya no tiene ningún documento y pide las extracciones que ahora faltan.

    La retirada ya está confirmada: un fallo aquí se registra y no sale como error. La reconciliación pide las
    extracciones que no se encolaron.
    """
    try:
        documentos = contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
        huellas = {d.huella_sha256 for d in documentos if d.id in set(retirados)}
        sobran = huellas - contenedor.documentos.huellas_en_uso(huellas, owner_id=owner_id)
        contenedor.ocr.purgar_cache(sobran, owner_id=owner_id)
    except Exception:  # una caché que sobra no deshace nada
        registro.exception("No se pudo purgar la caché de OCR de la licitación %s", licitacion_id)
    try:
        encolar_pendientes(contenedor, licitacion_id, owner_id=owner_id)
    except Exception:
        registro.exception("No se pudieron encolar las extracciones de la licitación %s", licitacion_id)


def _con_estado(
    contenedor: Contenedor, licitacion_id: UUID, documento_id: UUID, *, owner_id: OwnerId
) -> DocumentoConEstado:
    documentos = listar_documentos(contenedor, licitacion_id, owner_id=owner_id)
    encontrado = next((x for x in documentos if x.documento.id == documento_id), None)
    if encontrado is None:  # se deshizo mientras tanto
        raise DocumentoInexistente(documento_id)
    return encontrado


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
