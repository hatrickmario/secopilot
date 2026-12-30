"""Publicar una licitación (FR-01): pasa a solo lectura y la ven las empresas."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import TipoContenido
from secopilot.dominio.licitaciones import Licitacion
from secopilot.dominio.publicacion import CondicionPublicacion, ResultadoPublicar, condiciones_incumplidas
from secopilot.dominio.trabajos import Ambito, TipoPropietario
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionPublicada, exigir_borrador


class PublicacionNoPermitida(Exception):
    """El borrador no cumple las condiciones de publicación."""

    def __init__(self, condiciones: list[CondicionPublicacion]) -> None:
        super().__init__(", ".join(condiciones))
        self.condiciones = condiciones


def publicar_licitacion(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId) -> Licitacion:
    """Publica el borrador y devuelve la licitación.

    `LicitacionInexistente`, `LicitacionPublicada` o `PublicacionNoPermitida` con todo lo que falta.
    """
    borrador = exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    documentos = contenedor.documentos.listar(licitacion_id, owner_id=owner_id)
    incumplidas = condiciones_incumplidas(
        [d.id for d in documentos if d.tipo_contenido is not TipoContenido.zip],
        contenedor.trabajos.listar_version(
            Ambito.licitacion,
            licitacion_id,
            borrador.version_extraccion,
            tipo_propietario=TipoPropietario.administracion,
        ),
        hay_pendientes=bool(contenedor.requisitos.pendientes(licitacion_id, owner_id=owner_id)),
        contenedores=[d.id for d in documentos if d.tipo_contenido is TipoContenido.zip],
        con_rol_fijado=[d.id for d in documentos if d.clasificacion.rol_usuario is not None],
    )
    if incumplidas:
        raise PublicacionNoPermitida(incumplidas)
    # `version_cambios` es la leída antes de comprobar: cualquier escritura posterior impide publicar (EBI-141).
    resultado = contenedor.licitaciones.publicar(
        licitacion_id, owner_id=owner_id, publicada_en=contenedor.reloj(), version_cambios=borrador.version_cambios
    )
    if resultado is ResultadoPublicar.cambios_concurrentes:
        raise PublicacionNoPermitida([CondicionPublicacion.cambios_concurrentes])
    if resultado is ResultadoPublicar.no_es_borrador:
        raise LicitacionPublicada(licitacion_id)  # otra petición la publicó entre la consulta y la escritura
    publicada = contenedor.licitaciones.obtener(licitacion_id, owner_id=owner_id)
    assert publicada is not None  # noqa: S101 - se acaba de publicar
    return publicada
