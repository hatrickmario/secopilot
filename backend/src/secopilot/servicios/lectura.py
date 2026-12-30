"""Etapa `lectura` (FR-05): del original en S3 a los bloques con localizador.

Los bloques no se escriben aquí (solo el avance y la caché del OCR, `servicios.ocr`): la etapa devuelve el `ResultadoLectura` y `cerrar` lo guarda en la transacción que comprueba el token
de reclamo, así que un trabajo reencolado por latido vencido no deja bloques (ADR-008 §3.7).
"""

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from secopilot.dominio.bloques import CAUSA_DOCUMENTO_RETIRADO, Bloque, ResultadoLectura, ResumenLectura, TipoBloque
from secopilot.dominio.calidad import calidad_unidad
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import (
    Documento,
    DocumentoEmpresa,
    Formato,
    TipoContenido,
    clave_objeto,
    clave_objeto_empresa,
)
from secopilot.dominio.precedencia import codigos_en_texto
from secopilot.dominio.requisitos import EtapaOmitida
from secopilot.dominio.trabajos import Ambito, Trabajo
from secopilot.dominio.zip import ResultadoExpansion
from secopilot.lectores.comun import BloqueLeido, Lectura, LecturaFallida, Unidad
from secopilot.lectores.docx import leer_docx
from secopilot.lectores.html import leer_html_proceso
from secopilot.lectores.pdf import leer_pdf
from secopilot.lectores.xlsx import leer_xlsx
from secopilot.servicios.etapas import EtapaFallida
from secopilot.servicios.ocr import leer_paginas_sin_texto
from secopilot.servicios.precedencia import cargar_reglas, esta_retirado
from secopilot.servicios.zip import expandir_documento

if TYPE_CHECKING:  # el contenedor registra esta etapa: importarlo aquí daría un ciclo
    from secopilot.servicios.contenedor import Contenedor


LECTORES: dict[Formato, Callable[[bytes], Lectura]] = {
    Formato.pdf: leer_pdf,
    Formato.docx: leer_docx,
    Formato.xlsx: leer_xlsx,
    Formato.html: leer_html_proceso,
}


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


def calidad_de_pagina(bloques: Sequence[BloqueLeido], *, tabla_sin_estructura: bool = False) -> float | None:
    """La calidad del texto de la página, sin sus marcas de agua (EBI-140); `None` si no le queda texto."""
    texto = "\n".join(b.texto for b in bloques if b.tipo != TipoBloque.marca_agua)
    return calidad_unidad(texto, tabla_sin_estructura=tabla_sin_estructura)


def leer_documento(contenedor: "Contenedor", trabajo: Trabajo) -> ResultadoLectura:
    """Lee el documento del trabajo, de una licitación o del repositorio de una empresa. `EtapaFallida` si el documento se retiró o no se puede abrir; los fallos de S3 se propagan."""
    documento, original = _documento_y_original(contenedor, trabajo)
    return _leer_original(contenedor, trabajo, documento, original)


def _leer_original(
    contenedor: "Contenedor", trabajo: Trabajo, documento: Documento | DocumentoEmpresa, original: bytes
) -> ResultadoLectura:
    formato = documento.formato
    ambito_id, documento_id, propietario = trabajo.ambito_id, trabajo.unidad_id, OwnerId(trabajo.owner_id)
    try:
        lectura = LECTORES[formato](original)
    except LecturaFallida as fallo:
        raise EtapaFallida(fallo.causa) from None
    tiempos, con_ocr = None, formato is Formato.pdf and contenedor.motor_ocr is not None
    if con_ocr:
        # Una relectura no se fía de la caché: se pide para corregir una mala lectura (EBI-156).
        lectura, tiempos = leer_paginas_sin_texto(
            contenedor,
            trabajo,
            documento.huella_sha256,
            original,
            lectura,
            forzar=trabajo.revision_unidad > 1,
        )
    bloques = tuple(
        Bloque(
            id=uuid4(),
            documento_id=documento_id,
            pagina=unidad.numero,
            orden=b.orden,
            tipo=b.tipo,
            texto=b.texto,
            caja=(b.caja.x0, b.caja.y0, b.caja.x1, b.caja.y1) if b.caja is not None else None,
            localizador=b.localizador,
            seccion=b.seccion,
            texto_extraccion=b.texto_extraccion,
        )
        for unidad in lectura.unidades
        for b in unidad.bloques
    )
    # Solo un PDF puede traer páginas sin texto que leer, y solo su calidad se mide: en los demás es 1 (S2-plan §4.3).
    # Una página que tras el OCR sigue sin palabras vale 0 (S2-plan §4.4); sin motor, no tiene calidad.
    calidades = tuple(1.0 if formato is not Formato.pdf else _calidad(u, con_ocr) for u in lectura.unidades)
    return ResultadoLectura(
        tipo_propietario=trabajo.tipo_propietario,
        owner_id=propietario,
        ambito_id=ambito_id,
        documento_id=documento_id,
        resumen=ResumenLectura(
            len(lectura.unidades), tuple(u.numero for u in lectura.unidades if u.requiere_ocr), calidades=calidades
        ),
        bloques=bloques,
        ocr=tiempos,
        codigos_aviso=_codigos_aviso(contenedor, trabajo, bloques),
        revision=trabajo.revision_unidad,
    )


def _codigos_aviso(contenedor: "Contenedor", trabajo: Trabajo, bloques: Sequence[Bloque]) -> tuple[str, ...]:
    """Los avisos cuyos términos aparecen en el documento; solo se buscan en los de una licitación."""
    if trabajo.ambito is not Ambito.licitacion:
        return ()
    texto = " ".join(b.texto for b in bloques if b.tipo is not TipoBloque.marca_agua)
    return tuple(sorted(codigos_en_texto(texto, cargar_reglas(contenedor.directorio_prompts))))


def _calidad(unidad: Unidad, con_ocr: bool) -> float | None:
    calidad = calidad_de_pagina(unidad.bloques, tabla_sin_estructura=unidad.tabla_sin_estructura)
    return 0.0 if calidad is None and unidad.requiere_ocr and con_ocr else calidad


def etapa_lectura(contexto: Any, trabajo: Trabajo) -> ResultadoLectura | ResultadoExpansion | EtapaOmitida:
    """La función de la etapa `lectura` que registra el `Contenedor`: `contexto.contenedor` es el de la ejecución.

    Un documento ZIP no se lee: se expande (`servicios.zip`). Uno retirado no se lee ni se expande.
    """
    contenedor = contexto.contenedor
    propietario = OwnerId(trabajo.owner_id)
    if trabajo.ambito is Ambito.licitacion and esta_retirado(
        contenedor, trabajo.ambito_id, trabajo.unidad_id, owner_id=propietario
    ):
        return EtapaOmitida(trabajo.tipo_propietario, propietario, trabajo.ambito_id, trabajo.unidad_id)
    documento, original = _documento_y_original(contenedor, trabajo)
    if documento.tipo_contenido is TipoContenido.zip:
        return expandir_documento(contenedor, trabajo, documento, original)
    return _leer_original(contenedor, trabajo, documento, original)
