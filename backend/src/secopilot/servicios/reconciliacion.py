"""La `lectura` de un documento que quedó sin trabajo (S2-plan §4.1). La llama `trabajos.cola`, que recorre todos."""

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import DocumentoSinTrabajo, TipoPropietario
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionPublicada
from secopilot.servicios.repositorio import version_de_la_carga
from secopilot.servicios.subida import DestinoLicitacion, DestinoRepositorio, pedir_lectura


def encolar_lectura_perdida(
    contenedor: Contenedor, documento: DocumentoSinTrabajo, versiones: dict[OwnerId, int]
) -> int:
    """Encola la `lectura` y devuelve cuántas: 0 si la licitación se publicó mientras tanto.

    En el repositorio va con la versión de una carga nueva, la misma para los documentos de una empresa en esta pasada
    (`versiones`).
    """
    owner_id = OwnerId(documento.owner_id)
    if documento.tipo_propietario is TipoPropietario.empresa:
        if owner_id not in versiones:
            versiones[owner_id] = version_de_la_carga(contenedor, owner_id)
        pedir_lectura(contenedor, DestinoRepositorio(versiones[owner_id]), documento.documento_id, owner_id=owner_id)
        return 1
    return _en_borrador(contenedor, documento, owner_id)


def _en_borrador(contenedor: Contenedor, documento: DocumentoSinTrabajo, owner_id: OwnerId) -> int:
    licitacion_id = documento.ambito_id
    destino = DestinoLicitacion(licitacion_id)
    try:
        escribir_en_borrador(
            contenedor,
            licitacion_id,
            owner_id=owner_id,
            orden="escribir_antes",
            escribir=lambda: pedir_lectura(
                contenedor, destino, documento.documento_id, owner_id=owner_id, revision=documento.revision
            ),
            deshacer=lambda _: None,  # un trabajo de una publicada no escribe en ella
        )
    except LicitacionPublicada:
        return 0
    return 1
