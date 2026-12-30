"""Reintentar un trabajo fallido de una licitación (FR-30, ADR-008 §3.5 y §3.7)."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import DocumentoRetirado
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import exigir_borrador
from secopilot.servicios.precedencia import esta_retirado


class TrabajoInexistente(LookupError):
    """La licitación no tiene ese trabajo."""


class TrabajoNoFallido(Exception):
    """El trabajo no está `fallido`."""


def _documento_del_trabajo(contenedor: Contenedor, trabajo: Trabajo, owner_id: OwnerId) -> UUID:
    """La unidad del trabajo o, en una `validacion`, el documento de su requisito."""
    if trabajo.etapa is not Etapa.validacion:
        return trabajo.unidad_id
    requisito = contenedor.requisitos.obtener(trabajo.unidad_id, ambito_id=trabajo.ambito_id, owner_id=owner_id)
    return requisito.documento_id if requisito is not None else trabajo.unidad_id


def reintentar_trabajo(contenedor: Contenedor, licitacion_id: UUID, trabajo_id: UUID, *, owner_id: OwnerId) -> Trabajo:
    """Vuelve a poner en cola un trabajo `fallido`, reutilizando su fila: `pendiente`, sin intentos ni causa.

    `LicitacionInexistente`, `LicitacionPublicada`, `TrabajoInexistente`, `DocumentoRetirado` o `TrabajoNoFallido`.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    trabajos = contenedor.trabajos.listar_ambito(
        Ambito.licitacion, licitacion_id, tipo_propietario=TipoPropietario.administracion, owner_id=owner_id
    )
    trabajo = next((t for t in trabajos if t.id == trabajo_id), None)
    if trabajo is None:
        raise TrabajoInexistente(trabajo_id)
    documento_id = _documento_del_trabajo(contenedor, trabajo, owner_id)
    if esta_retirado(contenedor, licitacion_id, documento_id, owner_id=owner_id):
        raise DocumentoRetirado(documento_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    anterior = documento is not None and trabajo.revision_unidad < documento.revision
    if anterior or trabajo.estado is not EstadoTrabajo.fallido:  # el de una revisión anterior ya no se reintenta
        raise TrabajoNoFallido(trabajo_id)
    reabierto = escribir_en_borrador(
        contenedor,
        licitacion_id,
        owner_id=owner_id,
        orden="anotar_antes",
        escribir=lambda: contenedor.trabajos.reabrir(
            trabajo_id, ambito_id=licitacion_id, documento_id=documento_id, owner_id=owner_id
        ),
        deshacer=lambda _: None,  # `anotar_antes` nunca deshace
    )
    if reabierto is None:  # otra petición lo reintentó entre la consulta y la escritura
        raise TrabajoNoFallido(trabajo_id)
    return reabierto
