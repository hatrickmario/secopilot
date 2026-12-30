"""Reintentar un trabajo fallido de una licitación (FR-30, ADR-008 §3.5 y §3.7)."""

from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import DocumentoRetirado
from secopilot.dominio.requisitos import Requisito
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import exigir_borrador
from secopilot.servicios.precedencia import esta_retirado


class TrabajoInexistente(LookupError):
    """La licitación no tiene ese trabajo."""


class TrabajoNoFallido(Exception):
    """El trabajo no está `fallido`."""


def _requisito_del_trabajo(contenedor: Contenedor, trabajo: Trabajo, owner_id: OwnerId) -> Requisito | None:
    """El requisito de una `validacion`; `None` en las demás etapas."""
    if trabajo.etapa is not Etapa.validacion:
        return None
    return contenedor.requisitos.obtener(trabajo.unidad_id, ambito_id=trabajo.ambito_id, owner_id=owner_id)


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
    requisito = _requisito_del_trabajo(contenedor, trabajo, owner_id)
    documento_id = requisito.documento_id if requisito is not None else trabajo.unidad_id
    if esta_retirado(contenedor, licitacion_id, documento_id, owner_id=owner_id):
        raise DocumentoRetirado(documento_id)
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=owner_id)
    # El de una revisión anterior ya no se reintenta. La `validacion` se compara con la extracción que propuso su
    # requisito: la de una propuesta que sigue contando vale aunque el documento ya tenga otra revisión.
    if requisito is not None:
        actual = requisito.revision_extraccion
    else:
        actual = documento.revision if documento is not None else 1
    if trabajo.revision_unidad < actual or trabajo.estado is not EstadoTrabajo.fallido:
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
