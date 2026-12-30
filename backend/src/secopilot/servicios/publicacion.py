"""Publicar una licitación (FR-01): pasa a solo lectura y la ven las empresas."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import TipoContenido
from secopilot.dominio.licitaciones import Licitacion
from secopilot.dominio.publicacion import (
    CondicionPublicacion,
    ResultadoPublicar,
    clasificaciones_sin_terminar,
    condiciones_incumplidas,
)
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, de_la_ultima_revision
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionPublicada, exigir_borrador
from secopilot.servicios.precedencia import documentos_no_vigentes, lista_para_extraer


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
    # Nada de un documento que no está vigente cuenta: ni él, ni sus trabajos, ni sus requisitos.
    no_vigentes = documentos_no_vigentes(contenedor, licitacion_id, owner_id=owner_id)
    requisitos, _ = contenedor.requisitos.listar(licitacion_id, owner_id=owner_id, limite=None)
    trabajos = contenedor.trabajos.listar_version(
        Ambito.licitacion,
        licitacion_id,
        borrador.version_extraccion,
        tipo_propietario=TipoPropietario.administracion,
    )
    pendientes = contenedor.requisitos.pendientes(licitacion_id, owner_id=owner_id)
    # Un reemplazo hereda del sistema el rol y la versión, que son provisionales hasta que se clasifica: aunque lo
    # heredado lo dé por sustituido, se espera su clasificación y, si falla, sigue sin clasificar.
    esperan: set[UUID] = set()
    if Etapa.clasificacion in contenedor.etapas.activas():
        heredados = {
            d.id
            for d in documentos
            if d.reemplaza_a is not None
            and d.tipo_contenido is not TipoContenido.zip
            and d.retirado_en is None
            and (d.clasificacion.rol_usuario, d.clasificacion.vigencia_usuario) == (None, None)
        }
        todos = contenedor.trabajos.listar_ambito(
            Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
        )
        esperan = clasificaciones_sin_terminar(heredados, todos)
        no_vigentes -= {
            t.unidad_id
            for t in de_la_ultima_revision(trabajos)
            if t.unidad_id in heredados and (t.etapa, t.estado) == (Etapa.clasificacion, EstadoTrabajo.fallido)
        }
    # Tampoco los de una propuesta que la última extracción de su documento ya no hizo (EBI-156).
    excluidos = no_vigentes | {
        x.requisito.id
        for x in requisitos
        if x.requisito.documento_id in no_vigentes or not x.requisito.en_ultima_extraccion
    }
    # La extracción se pide en otra transacción que la que deja vigente al documento: si no llegó, sigue en proceso.
    listos: list[UUID] = []
    if Etapa.extraccion in contenedor.etapas.activas():
        listos = [
            d.id
            for d in documentos
            if d.tipo_contenido is not TipoContenido.zip
            and d.id not in no_vigentes
            and lista_para_extraer(d, [t for t in trabajos if t.unidad_id == d.id])
        ]
    incumplidas = condiciones_incumplidas(
        [d.id for d in documentos if d.tipo_contenido is not TipoContenido.zip and d.id not in no_vigentes],
        [t for t in trabajos if t.unidad_id not in excluidos],
        hay_pendientes=any(r.documento_id not in no_vigentes for r in pendientes),
        contenedores=[d.id for d in documentos if d.tipo_contenido is TipoContenido.zip and d.id not in no_vigentes],
        con_rol_fijado=[d.id for d in documentos if d.clasificacion.rol_usuario is not None],
        listos_para_extraer=listos,
        esperan_clasificacion=bool(esperan),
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
