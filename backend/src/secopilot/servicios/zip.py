"""Expandir un ZIP adjuntado o cargado en el repositorio (FR-02, ADR-008 §3.12 y §3.15; no vive en `lectores/`).

`expandir` abre el ZIP, también los anidados, y deja cada archivo admitido en un directorio temporal. Nada se escribe
con el nombre de la entrada: se usan nombres generados, así que ninguna ruta puede salir del directorio. Los límites se
cuentan sobre los bytes que de verdad se descomprimen, por trozos, y se corta en cuanto uno se pasa.

`expandir_documento` es la etapa `lectura` de un documento ZIP: sube los originales de sus archivos y devuelve un
`ResultadoExpansion`, que escribe `cerrar`.
"""

import hashlib
import logging
import struct
import tempfile
import zipfile
import zlib
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    EXTENSION_ZIP,
    VENTANA_FIRMA,
    Causa,
    Documento,
    DocumentoEmpresa,
    Formato,
    RechazadoZip,
    causa_de_rechazo,
    clave_objeto,
    clave_objeto_empresa,
    formato_de,
    nombre_con_ruta,
)
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import Ambito, TipoPropietario, Trabajo
from secopilot.dominio.zip import (
    CAUSA_ZIP_ILEGIBLE,
    HijoDeZip,
    LimitesZip,
    ResultadoExpansion,
    es_ignorada,
    limites_zip,
    nombre_de_entrada,
    normalizar_separadores,
    razon_excedida,
    ruta_insegura,
)
from secopilot.servicios.etapas import EtapaFallida

if TYPE_CHECKING:  # el contenedor registra la etapa `lectura`, que importa este módulo
    from secopilot.servicios.contenedor import Contenedor

registro = logging.getLogger(__name__)

MB = 1024 * 1024
TROZO = 64 * 1024
METODOS_ADMITIDOS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)  # los demás descomprimen sin tope de memoria
CIFRADA = 0x1
# Posiciones, en lo que da `zipfile._EndRecData`, del tamaño del directorio central y del registro que lo cierra.
_TAMANO_DIRECTORIO = 5
_POSICION_FINAL = 9
# El directorio central se lee entero al abrir: antes se cuentan sus registros (carpetas y archivos del sistema
# incluidos, que no son entradas), con este margen sobre el límite de entradas.
FACTOR_REGISTROS = 10
REGISTROS_DE_MARGEN = 100
# Lo que lanza `zipfile` con un ZIP mal formado.
_ERRORES_DE_ZIP = (
    zipfile.BadZipFile,
    zlib.error,
    struct.error,
    EOFError,
    OSError,
    ValueError,
    NotImplementedError,
)


@dataclass(frozen=True)
class ArchivoDeZip:
    """Un archivo admitido; su contenido está en `ruta_temporal`, nunca en memoria."""

    ruta_interna: str
    ruta_temporal: Path
    huella: str
    tamano_bytes: int


@dataclass(frozen=True)
class Expansion:
    archivos: list[ArchivoDeZip]
    rechazados: list[RechazadoZip]


class ZipIlegible(Exception):
    """El ZIP adjuntado no se puede abrir."""


class _LimiteDelZip(Exception):
    """Todo el ZIP pasa del límite de entradas o de descomprimido: no produce documentos."""


@dataclass(frozen=True)
class _Lectura:
    """Lo leído de una entrada; con `causa`, la lectura se cortó y lo leído no vale."""

    causa: Causa | None
    huella: str = ""
    tamano: int = 0
    inicio: bytes = b""


@dataclass
class _Arbol:
    """El estado de la expansión, común al ZIP adjuntado y a los anidados."""

    limites: LimitesZip
    formatos: frozenset[str]
    existentes: Mapping[str, UUID]
    limite_archivo: int
    directorio: Path
    entradas: int = 0
    descomprimidos: int = 0
    vistos: set[str] = field(default_factory=set)
    archivos: list[ArchivoDeZip] = field(default_factory=list)
    rechazados: list[RechazadoZip] = field(default_factory=list)

    def rechazar(self, ruta: str, causa: Causa, existente_id: UUID | None = None) -> None:
        self.rechazados.append(RechazadoZip(nombre_con_ruta(ruta), causa, existente_id))

    def temporal(self) -> Path:
        return self.directorio / str(uuid4())

    def abrir(self, contenido: BinaryIO) -> zipfile.ZipFile:
        """El ZIP, tras contar sus registros; `ZipIlegible` o `_LimiteDelZip`.

        Falla cerrado: sin un recuento válido no se abre, y lo que se abre no puede pasar de lo contado.
        """
        tope = self.limites.entradas_max * FACTOR_REGISTROS + REGISTROS_DE_MARGEN
        try:
            registros = _contar_registros(contenido, tope)
            if registros > tope:
                raise _LimiteDelZip
            contenido.seek(0)
            archivo = zipfile.ZipFile(contenido)
            if len(archivo.infolist()) > registros:
                archivo.close()
                raise ZipIlegible
            return archivo
        except _ERRORES_DE_ZIP as error:
            raise ZipIlegible from error

    def recorrer(self, archivo: zipfile.ZipFile, nivel: int, prefijo: str) -> None:
        nombradas = ((info, _nombre(info)) for info in archivo.infolist())
        entradas = [
            (info, nombre)
            for info, nombre in nombradas
            # las carpetas de un ZIP de Windows acaban en barra invertida, que `is_dir` no reconoce
            if not normalizar_separadores(nombre).endswith("/") and not es_ignorada(nombre)
        ]
        self.entradas += len(entradas)
        if self.entradas > self.limites.entradas_max:
            raise _LimiteDelZip
        for info, nombre in entradas:
            self._procesar(archivo, info, nombre, nivel, prefijo)

    def _procesar(self, archivo: zipfile.ZipFile, info: zipfile.ZipInfo, nombre: str, nivel: int, prefijo: str) -> None:
        """Ruta, límites del ZIP, formato, tamaño, firma y duplicado: manda la primera comprobación que falla."""
        if ruta_insegura(nombre, info.external_attr >> 16):
            self.rechazar(prefijo + normalizar_separadores(nombre), Causa.zip_ruta_insegura)
            return
        ruta = prefijo + nombre_de_entrada(nombre)
        formato = formato_de(ruta)
        anidado = formato == EXTENSION_ZIP
        if anidado and nivel >= self.limites.anidamiento_max:
            self.rechazar(ruta, Causa.zip_limite_excedido)
            return
        if info.flag_bits & CIFRADA or info.compress_type not in METODOS_ADMITIDOS:
            self.rechazar(ruta, Causa.zip_ilegible)
            return
        destino = self.temporal() if anidado or formato in self.formatos else None
        lectura = self._leer(archivo, info, destino)
        causa = lectura.causa or causa_de_rechazo(
            ruta, self.formatos, lectura.inicio, lectura.tamano, self.limite_archivo, admite_zip=True
        )
        if causa is None and anidado:
            assert destino is not None  # noqa: S101 - un anidado siempre se escribe
            self._anidado(destino, ruta, nivel)
        elif causa is None and lectura.huella in self.existentes:
            self.rechazar(ruta, Causa.duplicado, self.existentes[lectura.huella])
        elif causa is None and lectura.huella in self.vistos:
            self.rechazar(ruta, Causa.duplicado)
        elif causa is None:
            assert destino is not None  # noqa: S101 - un formato admitido siempre se escribe
            self.vistos.add(lectura.huella)
            self.archivos.append(ArchivoDeZip(nombre_con_ruta(ruta), destino, lectura.huella, lectura.tamano))
            return  # el temporal se queda para la subida
        else:
            self.rechazar(ruta, causa)
        if destino is not None:
            destino.unlink(missing_ok=True)

    def _leer(self, archivo: zipfile.ZipFile, info: zipfile.ZipInfo, destino: Path | None) -> _Lectura:
        """Descomprime por trozos; corta al pasar la razón o el tamaño por archivo, y todo el ZIP al pasar el total."""
        resumen = hashlib.sha256()
        tamano, inicio = 0, b""
        salida = destino.open("wb") if destino is not None else None
        try:
            try:
                origen = archivo.open(info)
            except _ERRORES_DE_ZIP:
                return _Lectura(Causa.zip_ilegible)
            with origen:
                while True:
                    try:
                        trozo = origen.read(TROZO)
                    except _ERRORES_DE_ZIP:
                        return _Lectura(Causa.zip_ilegible)
                    if not trozo:
                        return _Lectura(None, resumen.hexdigest(), tamano, inicio)
                    tamano += len(trozo)
                    self.descomprimidos += len(trozo)
                    if self.descomprimidos > self.limites.descomprimido_max_bytes:
                        raise _LimiteDelZip
                    if razon_excedida(tamano, info.compress_size, self.limites.razon_compresion_max):
                        return _Lectura(Causa.zip_limite_excedido)
                    if len(inicio) < VENTANA_FIRMA:
                        inicio += trozo[: VENTANA_FIRMA - len(inicio)]
                    if tamano > self.limite_archivo:
                        # no se sigue leyendo; la causa la decide `causa_de_rechazo` (el formato va antes que el tamaño)
                        return _Lectura(None, "", tamano, inicio)
                    resumen.update(trozo)
                    if salida is not None:
                        salida.write(trozo)
        finally:
            if salida is not None:
                salida.close()

    def _anidado(self, temporal: Path, ruta: str, nivel: int) -> None:
        with temporal.open("rb") as contenido:
            try:
                interno = self.abrir(contenido)
            except ZipIlegible:
                self.rechazar(ruta, Causa.zip_ilegible)
                return
            with interno:
                self.recorrer(interno, nivel + 1, f"{ruta}/")


def _nombre(info: zipfile.ZipInfo) -> str:
    """El nombre de la entrada. Sin la marca de UTF-8, `zipfile` lo lee como cp437: si sus bytes son UTF-8, se usan."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("utf-8")
    except UnicodeError:
        return info.filename


def _contar_registros(contenido: BinaryIO, tope: int) -> int:
    """Cuántos registros tiene el directorio central, contando como mucho `tope + 1` y sin cargarlo entero.

    El registro final (y el de ZIP64) los localiza el propio `zipfile`, para que no puedan discrepar de lo que abrirá.
    `BadZipFile` si no hay un directorio válido: solo da 0 si está vacío.
    """
    final = zipfile._EndRecData(contenido)  # type: ignore[attr-defined]
    if final is None:
        raise zipfile.BadZipFile("sin registro final")
    tamano = final[_TAMANO_DIRECTORIO]
    inicio = final[_POSICION_FINAL] - tamano
    if inicio < 0:
        raise zipfile.BadZipFile("el directorio central empieza antes que el archivo")
    leidos = registros = 0
    while leidos < tamano and registros <= tope:
        contenido.seek(inicio + leidos)
        cabecera = contenido.read(46)
        if len(cabecera) < 46 or not cabecera.startswith(b"PK\x01\x02"):
            raise zipfile.BadZipFile("directorio central incoherente")
        nombre, extra, comentario = struct.unpack_from("<3H", cabecera, 28)
        leidos += 46 + nombre + extra + comentario
        registros += 1
    return registros


def expandir(
    contenido: bytes,
    *,
    limites: LimitesZip,
    formatos_admitidos: Collection[str],
    huellas_existentes: Mapping[str, UUID],
    limite_archivo_bytes: int,
    directorio: Path,
) -> Expansion:
    """Los archivos admitidos de un ZIP, también de los anidados, y los rechazados con su causa; `ZipIlegible`.

    Si las entradas o el descomprimido de todo el árbol pasan del límite, no hay archivos y el único rechazado, sin
    ruta, es `zip_limite_excedido`. `huellas_existentes` va de huella a id de documento: el rechazo `duplicado` dice
    cuál era.
    """
    arbol = _Arbol(
        limites,
        frozenset(f.lower() for f in formatos_admitidos),
        huellas_existentes,
        limite_archivo_bytes,
        directorio,
    )
    try:
        with arbol.abrir(BytesIO(contenido)) as archivo:
            arbol.recorrer(archivo, 1, "")
    except _LimiteDelZip:
        return Expansion([], [RechazadoZip("", Causa.zip_limite_excedido)])
    return Expansion(arbol.archivos, arbol.rechazados)


def expandir_documento(
    contenedor: "Contenedor", trabajo: Trabajo, zip_adjunto: Documento | DocumentoEmpresa, original: bytes
) -> ResultadoExpansion:
    """Expande el ZIP del trabajo y sube los originales de sus archivos, sin transacción abierta.

    Si una subida falla, borra lo subido y el error sale: el reintento de la etapa empieza de cero. `EtapaFallida` si el
    ZIP no se puede abrir.
    """
    propietario = OwnerId(trabajo.owner_id)
    en_repositorio = trabajo.ambito is Ambito.repositorio
    destino: list[Documento] | list[DocumentoEmpresa] = (
        contenedor.documentos_empresa.listar(owner_id=propietario)
        if en_repositorio
        else contenedor.documentos.listar(trabajo.ambito_id, owner_id=propietario)
    )
    umbrales = contenedor.umbrales
    limites = limites_zip(
        entradas_max=umbrales.zip_entradas_max,
        anidamiento_max=umbrales.zip_anidamiento_max,
        descomprimido_max_gb=umbrales.zip_descomprimido_max_gb,
        razon_max=umbrales.zip_razon_compresion_max,
    )
    hijos: list[HijoDeZip] = []
    with tempfile.TemporaryDirectory() as directorio:
        try:
            expansion = expandir(
                original,
                limites=limites,
                formatos_admitidos=umbrales.formatos_admitidos_repositorio
                if en_repositorio
                else umbrales.formatos_admitidos,
                huellas_existentes={d.huella_sha256: d.id for d in destino},
                limite_archivo_bytes=umbrales.subida_max_archivo_mb * MB,
                directorio=Path(directorio),
            )
        except ZipIlegible:
            raise EtapaFallida(CAUSA_ZIP_ILEGIBLE) from None
        try:
            for archivo in expansion.archivos:
                hijo = _hijo(contenedor, trabajo, zip_adjunto, archivo)
                hijos.append(hijo)  # antes de subir: una subida a medias también se borra
                with archivo.ruta_temporal.open("rb") as contenido:
                    contenedor.objetos.guardar(hijo.clave, contenido, owner_id=propietario)
        except Exception:
            _borrar_objetos(contenedor, hijos, propietario)
            raise
    return ResultadoExpansion(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=trabajo.ambito_id,
        documento_id=zip_adjunto.id,
        hijos=tuple(hijos),
        rechazados=tuple(expansion.rechazados),
    )


def _hijo(
    contenedor: "Contenedor", trabajo: Trabajo, zip_adjunto: Documento | DocumentoEmpresa, archivo: ArchivoDeZip
) -> HijoDeZip:
    documento_id = uuid4()
    nombre = nombre_con_ruta(f"{zip_adjunto.nombre}/{archivo.ruta_interna}")
    creado_en = en_utc(contenedor.reloj())
    if trabajo.ambito is Ambito.repositorio:
        documento: Documento | DocumentoEmpresa = DocumentoEmpresa(
            id=documento_id,
            nombre=nombre,
            huella_sha256=archivo.huella,
            tamano_bytes=archivo.tamano_bytes,
            creado_en=creado_en,
            origen_zip_id=zip_adjunto.id,
            ruta_interna=archivo.ruta_interna,
            formato=Formato(formato_de(archivo.ruta_interna)),
        )
        return HijoDeZip(documento, clave_objeto_empresa(OwnerId(trabajo.owner_id), documento_id))
    documento = Documento(
        id=documento_id,
        licitacion_id=trabajo.ambito_id,
        nombre=nombre,
        huella_sha256=archivo.huella,
        tamano_bytes=archivo.tamano_bytes,
        creado_en=creado_en,
        origen_zip_id=zip_adjunto.id,
        ruta_interna=archivo.ruta_interna,
        formato=Formato(formato_de(archivo.ruta_interna)),
    )
    return HijoDeZip(documento, clave_objeto(trabajo.ambito_id, documento_id))


def _borrar_objetos(contenedor: "Contenedor", hijos: list[HijoDeZip], owner_id: OwnerId) -> None:
    for hijo in hijos:
        try:
            contenedor.objetos.eliminar(hijo.clave, owner_id=owner_id)
        except Exception:
            registro.exception("No se pudo borrar el objeto %s de un ZIP", hijo.clave)


def limpiar_expansion(contenedor: "Contenedor", resultado: ResultadoExpansion) -> None:
    """Borra los originales subidos cuyo documento no quedó escrito: publicada, retirado, duplicado o cierre fallido.

    La llama `cola.cerrar` siempre, tras el cierre. Cada ejecución usa identificadores propios, así que nunca borra lo
    de otra. Si algo falla se registra: el cierre ya está decidido.
    """
    if not resultado.hijos:
        return
    owner_id = resultado.owner_id
    try:
        destino: list[Documento] | list[DocumentoEmpresa] = (
            contenedor.documentos_empresa.listar(owner_id=owner_id)
            if resultado.tipo_propietario is TipoPropietario.empresa
            else contenedor.documentos.listar(resultado.ambito_id, owner_id=owner_id)
        )
    except Exception:  # sin saber qué quedó escrito no se borra nada
        registro.exception("No se pudo limpiar los objetos del ZIP %s", resultado.documento_id)
        return
    escritos = {d.id for d in destino}
    _borrar_objetos(contenedor, [h for h in resultado.hijos if h.documento.id not in escritos], owner_id)
