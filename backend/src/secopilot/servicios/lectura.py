"""Etapa `lectura` (FR-05): del original en S3 a los bloques con localizador.

La etapa no escribe nada: devuelve el `ResultadoLectura` y `cerrar` lo guarda en la transacción que comprueba el token
de reclamo, así que un trabajo reencolado por latido vencido no deja bloques (ADR-008 §3.7).
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from secopilot.dominio.bloques import CAUSA_DOCUMENTO_RETIRADO, Bloque, ResultadoLectura, ResumenLectura, TipoBloque
from secopilot.dominio.calidad import calidad_unidad
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    Documento,
    DocumentoEmpresa,
    TipoContenido,
    clave_objeto,
    clave_objeto_empresa,
)
from secopilot.dominio.trabajos import Ambito, Trabajo
from secopilot.dominio.zip import ResultadoExpansion
from secopilot.lectores.pdf import Bloque as BloqueLeido
from secopilot.lectores.pdf import LecturaFallida, leer_pdf
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.zip import expandir_documento

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor


class DocumentoSinOriginal(LookupError):
    """El documento existe pero su original ya no está en el almacenamiento de objetos."""


def _documento_y_original(contenedor: "Contenedor", trabajo: Trabajo) -> tuple[Documento | DocumentoEmpresa, bytes]:
    """El documento del trabajo y su original. `EtapaFallida` si el documento se retiró."""
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    if trabajo.ambito is Ambito.repositorio:  # el ámbito es la empresa: `ambito_id` es su `owner_id`
        documento: Documento | DocumentoEmpresa | None = contenedor.documentos_empresa.obtener(
            documento_id, owner_id=propietario
        )
        clave = clave_objeto_empresa(propietario, documento_id)
    else:
        documento = contenedor.documentos.obtener(documento_id, licitacion_id=ambito_id, owner_id=propietario)
        clave = clave_objeto(ambito_id, documento_id)
    if documento is None:  # se retiró mientras esperaba en la cola: no hay nada que reintentar
        raise EtapaFallida(CAUSA_DOCUMENTO_RETIRADO)
    trozos = contenedor.objetos.abrir(clave, owner_id=propietario)
    if trozos is None:
        raise DocumentoSinOriginal(str(documento_id))
    return documento, b"".join(trozos)


def calidad_de_pagina(bloques: Sequence[BloqueLeido]) -> float | None:
    """La calidad del texto de la página, sin sus marcas de agua (EBI-140); `None` si no le queda texto."""
    return calidad_unidad("\n".join(b.texto for b in bloques if b.tipo != TipoBloque.marca_agua))


def leer_documento(contenedor: "Contenedor", trabajo: Trabajo) -> ResultadoLectura:
    """Lee el PDF del documento del trabajo, de una licitación o del repositorio de una empresa. `EtapaFallida` si el documento se retiró o no se puede abrir; los fallos de S3 se propagan."""
    _, original = _documento_y_original(contenedor, trabajo)
    return _leer_original(trabajo, original)


def _leer_original(trabajo: Trabajo, original: bytes) -> ResultadoLectura:
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    try:
        lectura = leer_pdf(original)
    except LecturaFallida as fallo:
        raise EtapaFallida(fallo.causa) from None
    bloques = tuple(
        Bloque(
            id=uuid4(),
            documento_id=documento_id,
            pagina=b.pagina,
            orden=b.orden,
            tipo=TipoBloque(b.tipo),
            texto=b.texto,
            caja=(b.caja.x0, b.caja.y0, b.caja.x1, b.caja.y1),
        )
        for pagina in lectura.paginas
        for b in pagina.bloques
    )
    sin_texto = tuple(p.numero for p in lectura.paginas if p.requiere_ocr)
    return ResultadoLectura(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=ambito_id,
        documento_id=documento_id,
        resumen=ResumenLectura(
            len(lectura.paginas), sin_texto, calidades=tuple(calidad_de_pagina(p.bloques) for p in lectura.paginas)
        ),
        bloques=bloques,
    )


def etapa_lectura(contexto: Any, trabajo: Trabajo) -> ResultadoLectura | ResultadoExpansion:
    """La función de la etapa `lectura` que registra el `Contenedor`: `contexto.contenedor` es el de la ejecución.

    Un documento ZIP no se lee: se expande (`servicios.zip`).
    """
    contenedor = contexto.contenedor
    documento, original = _documento_y_original(contenedor, trabajo)
    if documento.tipo_contenido is TipoContenido.zip:
        return expandir_documento(contenedor, trabajo, documento, original)
    return _leer_original(trabajo, original)
