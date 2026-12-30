"""Flujo de subida común a los documentos de una licitación y al repositorio de una empresa (FR-02, FR-03).

Orden por archivo: formato, tamaño y firma (sin leer más de la ventana de la firma), huella y duplicado, objeto, fila
y trabajo `lectura`. El destino solo decide dónde va la fila y el objeto, en qué ámbito y versión se encola, qué
documento de dominio se construye y si un `duplicado` dice cuál era el que ya estaba.
"""

import hashlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import BinaryIO, ClassVar
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    EXTENSION_ZIP,
    VENTANA_FIRMA,
    Causa,
    Documento,
    DocumentoEmpresa,
    DocumentoExistente,
    Formato,
    TipoContenido,
    causa_de_rechazo,
    clasificacion_heredada,
    clave_objeto,
    clave_objeto_empresa,
    formato_de,
    nombre_base,
)
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.ia.umbrales import Umbrales
from secopilot.servicios.borrador import anotar_cambio, escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, DocumentoConEstado, RechazoArchivo, ResultadoAdjuntar
from secopilot.servicios.ejecuciones import abrir_ejecucion

registro = logging.getLogger(__name__)

MB = 1024 * 1024
TROZO = 1024 * 1024


@dataclass(frozen=True)
class DestinoLicitacion:
    """Los documentos que administración adjunta a una licitación."""

    licitacion_id: UUID
    admite_zip: ClassVar[bool] = True

    def formatos(self, umbrales: Umbrales) -> Sequence[str]:
        return umbrales.formatos_admitidos

    def clave(self, documento_id: UUID, owner_id: OwnerId) -> str:
        return clave_objeto(self.licitacion_id, documento_id)

    def documento(
        self,
        nombre: str,
        huella: str,
        tamano: int,
        creado_en: datetime,
        tipo_contenido: TipoContenido,
        formato: Formato,
    ) -> Documento:
        return Documento(
            id=uuid4(),
            licitacion_id=self.licitacion_id,
            nombre=nombre,
            huella_sha256=huella,
            tamano_bytes=tamano,
            creado_en=creado_en,
            tipo_contenido=tipo_contenido,
            formato=formato,
        )

    def escribir[T](
        self, contenedor: Contenedor, owner_id: OwnerId, escribir: Callable[[], T], deshacer: Callable[[T], None]
    ) -> T:
        """La escritura de un archivo en el borrador: si la licitación se publicó, no queda nada (EBI-141)."""
        return escribir_en_borrador(
            contenedor,
            self.licitacion_id,
            owner_id=owner_id,
            orden="escribir_antes",
            escribir=escribir,
            deshacer=deshacer,
            escribio=lambda resultado: isinstance(resultado, DocumentoGuardado),  # un rechazo no cambia nada
        )

    def anotar(self, contenedor: Contenedor, owner_id: OwnerId) -> None:
        """Anota un cambio antes de encolar; `LicitacionPublicada` si ya no es un borrador."""
        anotar_cambio(contenedor, self.licitacion_id, owner_id=owner_id)

    def crear(self, contenedor: Contenedor, documento: Documento | DocumentoEmpresa, owner_id: OwnerId) -> None:
        assert isinstance(documento, Documento)  # noqa: S101 - lo construye este destino
        contenedor.documentos.crear(documento, owner_id=owner_id)

    def eliminar(self, contenedor: Contenedor, documento_id: UUID, owner_id: OwnerId) -> None:
        contenedor.documentos.eliminar(documento_id, licitacion_id=self.licitacion_id, owner_id=owner_id)

    def buscar(self, contenedor: Contenedor, huella: str, owner_id: OwnerId) -> Documento | None:
        return contenedor.documentos.obtener_por_huella(self.licitacion_id, huella, owner_id=owner_id)

    def trabajo_lectura(self, contenedor: Contenedor, documento_id: UUID, owner_id: OwnerId) -> NuevoTrabajo:
        """En el ámbito de la licitación, con su versión de extracción (S1-12b)."""
        licitacion = contenedor.licitaciones.obtener(self.licitacion_id, owner_id=owner_id)
        assert licitacion is not None  # noqa: S101 - `adjuntar` ya lo comprobó
        return NuevoTrabajo(
            tipo_propietario=TipoPropietario.administracion,
            owner_id=owner_id,
            ambito=Ambito.licitacion,
            ambito_id=self.licitacion_id,
            etapa=Etapa.lectura,
            unidad_id=documento_id,
            version_ambito=licitacion.version_extraccion,
        )

    def id_existente(self, existente: Documento | DocumentoEmpresa) -> UUID | None:
        """El rechazo por `duplicado` de una licitación no dice qué documento ya estaba."""
        return None


@dataclass(frozen=True)
class DestinoRepositorio:
    """El repositorio de la empresa (`owner_id`); `version` es la de la carga, calculada una vez por llamada."""

    version: int
    admite_zip: bool = True  # no lo admite la carga de evidencias: un ZIP no se puede vincular

    def formatos(self, umbrales: Umbrales) -> Sequence[str]:
        return umbrales.formatos_admitidos_repositorio

    def clave(self, documento_id: UUID, owner_id: OwnerId) -> str:
        return clave_objeto_empresa(owner_id, documento_id)

    def documento(
        self,
        nombre: str,
        huella: str,
        tamano: int,
        creado_en: datetime,
        tipo_contenido: TipoContenido,
        formato: Formato,
    ) -> DocumentoEmpresa:
        return DocumentoEmpresa(
            id=uuid4(),
            nombre=nombre,
            huella_sha256=huella,
            tamano_bytes=tamano,
            creado_en=creado_en,
            tipo_contenido=tipo_contenido,
            formato=formato,
        )

    def escribir[T](
        self, contenedor: Contenedor, owner_id: OwnerId, escribir: Callable[[], T], deshacer: Callable[[T], None]
    ) -> T:
        """El repositorio de una empresa no se publica: se escribe sin más."""
        return escribir()

    def anotar(self, contenedor: Contenedor, owner_id: OwnerId) -> None:
        """Sin publicación, no hay cambios que anotar."""

    def crear(self, contenedor: Contenedor, documento: Documento | DocumentoEmpresa, owner_id: OwnerId) -> None:
        assert isinstance(documento, DocumentoEmpresa)  # noqa: S101 - lo construye este destino
        contenedor.documentos_empresa.crear(documento, owner_id=owner_id)

    def eliminar(self, contenedor: Contenedor, documento_id: UUID, owner_id: OwnerId) -> None:
        contenedor.documentos_empresa.eliminar(documento_id, owner_id=owner_id)

    def buscar(self, contenedor: Contenedor, huella: str, owner_id: OwnerId) -> DocumentoEmpresa | None:
        return contenedor.documentos_empresa.obtener_por_huella(huella, owner_id=owner_id)

    def trabajo_lectura(self, contenedor: Contenedor, documento_id: UUID, owner_id: OwnerId) -> NuevoTrabajo:
        """En el ámbito `repositorio` de la empresa (su id es el de la empresa)."""
        return NuevoTrabajo(
            tipo_propietario=TipoPropietario.empresa,
            owner_id=owner_id,
            ambito=Ambito.repositorio,
            ambito_id=owner_id,
            etapa=Etapa.lectura,
            unidad_id=documento_id,
            version_ambito=self.version,
        )

    def id_existente(self, existente: Documento | DocumentoEmpresa) -> UUID | None:
        return existente.id


DestinoSubida = DestinoLicitacion | DestinoRepositorio


@dataclass(frozen=True)
class DocumentoGuardado:
    """Un documento con su objeto y su fila ya escritos, y la clave del objeto."""

    documento: Documento | DocumentoEmpresa
    clave: str


def subir(
    contenedor: Contenedor, destino: DestinoSubida, archivos: Sequence[ArchivoSubido], *, owner_id: OwnerId
) -> ResultadoAdjuntar:
    """Guarda cada archivo admitido; los demás se rechazan con su causa sin afectar al resto ni a lo ya subido."""
    guardados: list[DocumentoConEstado] = []
    rechazados: list[RechazoArchivo] = []
    for archivo in archivos:
        resultado = _guardar_en_destino(contenedor, destino, archivo, owner_id=owner_id)
        if isinstance(resultado, RechazoArchivo):
            rechazados.append(resultado)
            continue
        encolar_lectura(contenedor, destino, resultado, owner_id=owner_id)
        guardados.append(DocumentoConEstado(resultado.documento, EstadoDocumento.en_cola))
    return ResultadoAdjuntar(guardados, rechazados)


def _guardar_en_destino(
    contenedor: Contenedor, destino: DestinoSubida, archivo: ArchivoSubido, *, owner_id: OwnerId
) -> DocumentoGuardado | RechazoArchivo:
    """`guardar` como escritura del destino; lo que se guardó se deshace si el destino ya no admite cambios."""

    def compensar(resultado: DocumentoGuardado | RechazoArchivo) -> None:
        if isinstance(resultado, DocumentoGuardado):
            deshacer(contenedor, destino, resultado, owner_id=owner_id)

    return destino.escribir(
        contenedor, owner_id, lambda: guardar(contenedor, destino, archivo, owner_id=owner_id), compensar
    )


def guardar(
    contenedor: Contenedor, destino: DestinoSubida, archivo: ArchivoSubido, *, owner_id: OwnerId
) -> DocumentoGuardado | RechazoArchivo:
    """Valida, deduplica y escribe el objeto y la fila, sin encolar; no deja el objeto huérfano si algo falla.

    Un duplicado al que le falta el trabajo `lectura` lo recupera aquí.
    """
    documento = _admitir(contenedor, destino, archivo)
    if isinstance(documento, RechazoArchivo):
        return documento
    nombre, huella = documento.nombre, documento.huella_sha256
    existente = _reparar_duplicado(contenedor, destino, huella, owner_id)
    if existente is not None:
        return RechazoArchivo(nombre, Causa.duplicado, destino.id_existente(existente))
    clave = destino.clave(documento.id, owner_id)
    contenedor.objetos.guardar(clave, archivo.contenido, owner_id=owner_id)
    try:
        destino.crear(contenedor, documento, owner_id)
    except DocumentoExistente:
        # otra petición subió el mismo contenido entre la comprobación y la inserción
        _borrar_objeto(contenedor, clave, owner_id)
        existente = _reparar_duplicado(contenedor, destino, huella, owner_id)
        existente_id = destino.id_existente(existente) if existente is not None else None
        return RechazoArchivo(nombre, Causa.duplicado, existente_id)
    except Exception:
        _borrar_objeto(contenedor, clave, owner_id)
        raise
    return DocumentoGuardado(documento, clave)


def _admitir(
    contenedor: Contenedor, destino: DestinoSubida, archivo: ArchivoSubido
) -> Documento | DocumentoEmpresa | RechazoArchivo:
    """El documento que saldría del archivo, sin guardar nada, o por qué no se admite (formato, tamaño o firma)."""
    umbrales = contenedor.umbrales
    nombre = nombre_base(archivo.nombre)
    tamano, inicio = _medir_archivo(archivo.contenido)
    causa = causa_de_rechazo(
        nombre,
        destino.formatos(umbrales),
        inicio,
        tamano,
        umbrales.subida_max_archivo_mb * MB,
        admite_zip=destino.admite_zip,
    )
    if causa is not None:
        return RechazoArchivo(nombre, causa)
    huella = _huella_contenido(archivo.contenido)
    # con `admite_zip`, `causa_de_rechazo` solo deja pasar un `.zip` como contenedor
    contenedor_zip = destino.admite_zip and formato_de(nombre) == EXTENSION_ZIP
    tipo = TipoContenido.zip if contenedor_zip else TipoContenido.archivo
    return destino.documento(nombre, huella, tamano, en_utc(contenedor.reloj()), tipo, Formato(formato_de(nombre)))


def reemplazar(
    contenedor: Contenedor, anterior: Documento, archivo: ArchivoSubido, *, owner_id: OwnerId
) -> tuple[Documento, list[UUID]] | RechazoArchivo:
    """Sube `archivo` en el lugar de `anterior`: el documento nuevo y los que quedaron retirados, o el rechazo.

    El nuevo hereda el linaje y las correcciones del usuario (salvo la vigencia; un ZIP no las tiene). Se anota el
    cambio, se guarda el objeto y, en una sola transacción, se crea el nuevo y se retira el anterior: no hay momento
    con los dos o con ninguno. Si no se puede encolar su `lectura`, se deshace entero y sale el error original.
    `LicitacionPublicada` o `DocumentoRetirado`.
    """
    licitacion_id = anterior.licitacion_id
    destino = DestinoLicitacion(licitacion_id)
    admitido = _admitir(contenedor, destino, archivo)
    if isinstance(admitido, RechazoArchivo):
        return admitido
    assert isinstance(admitido, Documento)  # noqa: S101 - lo construye este destino
    if destino.buscar(contenedor, admitido.huella_sha256, owner_id) is not None:
        return RechazoArchivo(admitido.nombre, Causa.duplicado)
    nuevo = replace(admitido, linaje_id=anterior.linaje, reemplaza_a=anterior.id)
    if nuevo.tipo_contenido is TipoContenido.archivo:
        nuevo = replace(nuevo, clasificacion=clasificacion_heredada(anterior.clasificacion))
    clave = destino.clave(nuevo.id, owner_id)

    def escribir() -> list[UUID]:
        contenedor.objetos.guardar(clave, archivo.contenido, owner_id=owner_id)
        try:
            return contenedor.documentos.reemplazar(nuevo, owner_id=owner_id, retirado_en=en_utc(contenedor.reloj()))
        except Exception:
            _borrar_objeto(contenedor, clave, owner_id)
            raise

    try:
        retirados = escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=owner_id,
            orden="anotar_antes",
            escribir=escribir,
            deshacer=lambda _: None,  # `anotar_antes` nunca deshace
        )
    except DocumentoExistente:  # otra petición subió el mismo contenido
        return RechazoArchivo(nuevo.nombre, Causa.duplicado)
    try:
        _encolar(contenedor, destino, nuevo.id, owner_id)
    except Exception:
        deshecho = _limpiar(
            f"deshacer el reemplazo del documento {anterior.id}",
            lambda: contenedor.documentos.deshacer_reemplazo(nuevo, retirados, owner_id=owner_id),
        )
        if deshecho:  # si la fila sigue, la reconciliación encola su lectura y necesita el original
            _borrar_objeto(contenedor, clave, owner_id)
        raise
    return nuevo, retirados


def encolar_lectura(
    contenedor: Contenedor, destino: DestinoSubida, guardado: DocumentoGuardado, *, owner_id: OwnerId
) -> None:
    """Abre la ejecución y encola el trabajo `lectura`; si falla, deshace lo guardado y sale el error original."""
    try:
        _encolar(contenedor, destino, guardado.documento.id, owner_id)
    except Exception:
        # Sin trabajo, el documento quedaría «En cola» para siempre y reintentar daría `duplicado`.
        deshacer(contenedor, destino, guardado, owner_id=owner_id)
        raise


def deshacer(contenedor: Contenedor, destino: DestinoSubida, guardado: DocumentoGuardado, *, owner_id: OwnerId) -> None:
    """Borra la fila y el objeto de lo guardado; si la fila no se puede borrar, el objeto se queda.

    Así, la fila que quede tiene su original y la reconciliación puede encolar su lectura.

    No toca la cola: solo vale mientras no hay trabajo `lectura` (antes de `encolar_lectura` o cuando esta falló).
    """
    documento_id = guardado.documento.id
    if _limpiar(f"borrar el documento {documento_id}", lambda: destino.eliminar(contenedor, documento_id, owner_id)):
        _borrar_objeto(contenedor, guardado.clave, owner_id)


def _medir_archivo(contenido: BinaryIO) -> tuple[int, bytes]:
    """El tamaño real y los primeros bytes (la ventana de la firma); deja el cursor al principio."""
    contenido.seek(0, 2)
    tamano = contenido.tell()
    contenido.seek(0)
    inicio = contenido.read(VENTANA_FIRMA)
    contenido.seek(0)
    return tamano, inicio


def _huella_contenido(contenido: BinaryIO) -> str:
    resumen = hashlib.sha256()
    while trozo := contenido.read(TROZO):
        resumen.update(trozo)
    contenido.seek(0)
    return resumen.hexdigest()


def _limpiar(descripcion: str, accion: Callable[[], None]) -> bool:
    """Ejecuta una compensación y dice si salió; si falla, lo registra y sigue, para que salga el error original."""
    try:
        accion()
    except Exception:
        registro.exception("No se pudo %s al compensar una subida fallida", descripcion)
        return False
    return True


def _borrar_objeto(contenedor: Contenedor, clave: str, owner_id: OwnerId) -> None:
    _limpiar(f"borrar el objeto {clave}", lambda: contenedor.objetos.eliminar(clave, owner_id=owner_id))


def _reparar_duplicado(
    contenedor: Contenedor, destino: DestinoSubida, huella: str, owner_id: OwnerId
) -> Documento | DocumentoEmpresa | None:
    """El documento del destino con esa huella, o `None`; si no tiene trabajo `lectura`, lo encola sin compensar.

    Cubre el documento que un fallo anterior dejó sin trabajo (`encolar` es idempotente por huella de trabajo). Ese
    encolado cambia el destino: se anota antes, para que no llegue a una licitación publicada (EBI-141).
    """
    existente = destino.buscar(contenedor, huella, owner_id)
    if existente is None:
        return None
    if isinstance(existente, Documento) and existente.retirado_en is not None:
        return existente  # retirado: no se vuelve a leer
    revision = existente.revision if isinstance(existente, Documento) else 1
    nuevo = destino.trabajo_lectura(contenedor, existente.id, owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        nuevo.ambito, nuevo.ambito_id, tipo_propietario=nuevo.tipo_propietario, owner_id=owner_id
    )
    if not any((t.etapa, t.unidad_id, t.revision_unidad) == (Etapa.lectura, existente.id, revision) for t in trabajos):
        destino.anotar(contenedor, owner_id)
        _encolar(contenedor, destino, existente.id, owner_id, revision)
    return existente


def pedir_lectura(
    contenedor: Contenedor, destino: DestinoSubida, documento_id: UUID, *, owner_id: OwnerId, revision: int = 1
) -> None:
    """La `lectura` de un documento que ya está guardado (la reconciliación). Encolarla dos veces no la duplica."""
    _encolar(contenedor, destino, documento_id, owner_id, revision)


def _encolar(
    contenedor: Contenedor, destino: DestinoSubida, documento_id: UUID, owner_id: OwnerId, revision: int = 1
) -> None:
    """Un trabajo `lectura` por documento y la ejecución de su versión."""
    nuevo = replace(destino.trabajo_lectura(contenedor, documento_id, owner_id), revision_unidad=revision)
    abrir_ejecucion(contenedor, nuevo)  # idempotente: solo el primer trabajo de la versión la abre
    contenedor.trabajos.encolar(nuevo)  # lo último: si falla, no queda un trabajo de un documento que se va a borrar
