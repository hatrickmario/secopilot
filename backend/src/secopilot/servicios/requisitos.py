"""Consulta y revisión de los requisitos de una licitación (FR-07 a FR-09, FR-20). Los escribe la etapa `extraccion`."""

from dataclasses import replace
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.requisitos import (
    ESTADOS_ACTIVOS,
    Decision,
    DecisionExistente,
    EstadoRevision,
    Requisito,
    RequisitoConDocumento,
    esta_pendiente,
    para_empresa,
)
from secopilot.servicios.borrador import escribir_en_borrador
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.licitaciones import LicitacionInexistente, exigir_borrador, obtener_licitacion
from secopilot.servicios.precedencia import documentos_no_vigentes


class RequisitoInexistente(Exception):
    """La licitación no tiene ese requisito."""


class TransicionNoValida(Exception):
    """El requisito no está pendiente de revisión: ya se validó o ya tiene una decisión."""


def _cuenta(requisito: Requisito, no_vigentes: set[UUID]) -> bool:
    """El `documento_vigente` del contrato: documento vigente y propuesta de su última extracción (EBI-156)."""
    return requisito.documento_id not in no_vigentes and requisito.en_ultima_extraccion


def _con_documento(
    contenedor: Contenedor, licitacion_id: UUID, requisitos: list[Requisito], no_vigentes: set[UUID]
) -> list[RequisitoConDocumento]:
    nombres = {d.id: d.nombre for d in contenedor.documentos.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)}
    # Un documento retirado entre las dos lecturas se lleva sus requisitos.
    return [
        RequisitoConDocumento(r, nombres[r.documento_id], _cuenta(r, no_vigentes))
        for r in requisitos
        if r.documento_id in nombres
    ]


def obtener_requisito(
    contenedor: Contenedor, perfil: Perfil, licitacion_id: UUID, requisito_id: UUID
) -> RequisitoConDocumento | None:
    """El requisito de esa licitación, o `None`. `LicitacionInexistente` si el perfil no puede ver la licitación.

    Para una empresa, un requisito que no está activo, o que no cuenta (documento no vigente, o ya no está en su última
    extracción), no existe.
    """
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        raise LicitacionInexistente(licitacion_id)
    requisito = contenedor.requisitos.obtener(requisito_id, ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
    if requisito is not None and perfil is Perfil.EMPRESA:
        requisito = para_empresa(requisito) if requisito.estado_revision in ESTADOS_ACTIVOS else None
    no_vigentes = documentos_no_vigentes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    if requisito is not None and perfil is Perfil.EMPRESA and not _cuenta(requisito, no_vigentes):
        requisito = None
    requisitos = [requisito] if requisito is not None else []
    return next(iter(_con_documento(contenedor, licitacion_id, requisitos, no_vigentes)), None)


def listar_requisitos(
    contenedor: Contenedor,
    perfil: Perfil,
    licitacion_id: UUID,
    *,
    documento_id: UUID | None = None,
    estado_revision: EstadoRevision | None = None,
    solo_vigentes: bool = False,
    limite: int,
    desplazamiento: int = 0,
) -> tuple[list[RequisitoConDocumento], int] | None:
    """Los requisitos de la licitación (de un documento o en un estado de revisión, si se pide) y su total.

    `None` si la licitación no existe. Una empresa solo ve las publicadas (`CatalogoPublicado`), y de ellas los
    requisitos activos (`ESTADOS_ACTIVOS`) de documentos vigentes, sin lo interno de administración. Con `solo_vigentes`,
    administración tampoco recibe los que no cuentan: los de documentos no vigentes y los que ya no están en su última
    extracción.
    """
    if obtener_licitacion(contenedor, perfil, licitacion_id) is None:
        return None
    estados = None if estado_revision is None else {estado_revision}
    if perfil is Perfil.EMPRESA:
        estados = set(ESTADOS_ACTIVOS) & (estados if estados is not None else set(ESTADOS_ACTIVOS))
    no_vigentes = documentos_no_vigentes(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    requisitos, total = contenedor.requisitos.listar(
        licitacion_id,
        owner_id=OWNER_ADMINISTRACION,
        documento_id=documento_id,
        estados=estados,
        limite=limite,
        desplazamiento=desplazamiento,
        excluidos=no_vigentes if solo_vigentes or perfil is Perfil.EMPRESA else (),
        solo_ultima=solo_vigentes or perfil is Perfil.EMPRESA,
    )
    requisitos = [replace(x, documento_vigente=_cuenta(x.requisito, no_vigentes)) for x in requisitos]
    if perfil is Perfil.EMPRESA:
        requisitos = [replace(x, requisito=para_empresa(x.requisito)) for x in requisitos]
    return requisitos, total


def _decision(
    contenedor: Contenedor, licitacion_id: UUID, requisito: Requisito, cuenta_id: UUID, motivo_descarte: str | None
) -> Decision:
    return Decision(
        licitacion_id=licitacion_id,
        huella=requisito.huella,
        estado=EstadoRevision.confirmado if motivo_descarte is None else EstadoRevision.descartado,
        motivo_descarte=motivo_descarte,
        decidido_por=cuenta_id,
        decidido_en=en_utc(contenedor.reloj()),
    )


def _decidir(contenedor: Contenedor, licitacion_id: UUID, decisiones: list[Decision], *, owner_id: OwnerId) -> None:
    """Anota el cambio y después guarda: una decisión puede cumplir la condición de publicar (EBI-141)."""
    escribir_en_borrador(
        contenedor,
        licitacion_id,
        owner_id=owner_id,
        orden="anotar_antes",
        escribir=lambda: contenedor.requisitos.decidir(decisiones, owner_id=owner_id),
        deshacer=lambda _: contenedor.requisitos.borrar_decisiones(
            licitacion_id, [d.huella for d in decisiones], owner_id=owner_id
        ),
    )


def resolver_requisito(
    contenedor: Contenedor,
    licitacion_id: UUID,
    requisito_id: UUID,
    *,
    owner_id: OwnerId,
    cuenta_id: UUID,
    motivo_descarte: str | None = None,
) -> RequisitoConDocumento:
    """Confirma un requisito pendiente o, con `motivo_descarte`, lo descarta; la decisión queda a nombre de la cuenta.

    `LicitacionInexistente`, `LicitacionPublicada`, `RequisitoInexistente` o `TransicionNoValida` si no se puede.
    """
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    requisito = contenedor.requisitos.obtener(requisito_id, ambito_id=licitacion_id, owner_id=owner_id)
    if requisito is None:
        raise RequisitoInexistente(requisito_id)
    if not esta_pendiente(requisito):
        raise TransicionNoValida(requisito_id)
    decision = _decision(contenedor, licitacion_id, requisito, cuenta_id, motivo_descarte)
    try:
        _decidir(contenedor, licitacion_id, [decision], owner_id=owner_id)
    except DecisionExistente:  # otra petición decidió entre la consulta y la escritura
        raise TransicionNoValida(requisito_id) from None
    decidido = obtener_requisito(contenedor, Perfil.ADMINISTRACION, licitacion_id, requisito_id)
    if decidido is None:  # su documento se retiró mientras tanto
        raise RequisitoInexistente(requisito_id)
    return decidido


def confirmar_pendientes(contenedor: Contenedor, licitacion_id: UUID, *, owner_id: OwnerId, cuenta_id: UUID) -> int:
    """Confirma todos los pendientes de documentos vigentes y devuelve cuántos. `TransicionNoValida` si otra petición decidió alguno a la vez."""
    exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
    no_vigentes = documentos_no_vigentes(contenedor, licitacion_id, owner_id=owner_id)
    pendientes = [
        r
        for r in contenedor.requisitos.pendientes(licitacion_id, owner_id=owner_id)
        if r.documento_id not in no_vigentes
    ]
    if not pendientes:  # nada que escribir ni que anotar; se publicó mientras tanto: se dice
        exigir_borrador(contenedor, licitacion_id, owner_id=owner_id)
        return 0
    decisiones = [_decision(contenedor, licitacion_id, r, cuenta_id, None) for r in pendientes]
    try:
        _decidir(contenedor, licitacion_id, decisiones, owner_id=owner_id)
    except DecisionExistente:
        raise TransicionNoValida(licitacion_id) from None
    return len(decisiones)
