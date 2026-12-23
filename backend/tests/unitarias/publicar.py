"""Publicar directamente en el almacén, sin comprobar las condiciones: deja la licitación `publicada` para la prueba."""

from datetime import datetime
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.publicacion import ResultadoPublicar
from secopilot.servicios.contenedor import Contenedor


def publicar_en_almacen(contenedor: Contenedor, licitacion_id: UUID, publicada_en: datetime) -> bool:
    borrador = contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert borrador is not None
    resultado = contenedor.licitaciones.publicar(
        licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        publicada_en=publicada_en,
        version_cambios=borrador.version_cambios,
    )
    return resultado is ResultadoPublicar.publicada
