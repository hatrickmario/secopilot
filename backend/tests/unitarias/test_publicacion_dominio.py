"""Condiciones de publicación y decisiones sobre requisitos (change `publicar-licitacion`)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.publicacion import CondicionPublicacion, condiciones_incumplidas, sin_extraccion_pedida
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    Decision,
    EstadoRevision,
    Requisito,
    TipoRequisito,
    con_decision,
    esta_pendiente,
    para_empresa,
)
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
)

AHORA = datetime(2026, 12, 16, tzinfo=UTC)
DOCUMENTO = uuid4()
SIN_DOCUMENTOS = CondicionPublicacion.sin_documentos_vigentes
EN_PROCESO = CondicionPublicacion.documentos_en_proceso
PENDIENTES = CondicionPublicacion.requisitos_pendientes


def _trabajo(estado: EstadoTrabajo, etapa: Etapa = Etapa.lectura, unidad_id: UUID = DOCUMENTO) -> Trabajo:
    nuevo = NuevoTrabajo(
        TipoPropietario.administracion, OWNER_ADMINISTRACION, Ambito.licitacion, uuid4(), etapa, unidad_id
    )
    return replace(crear_trabajo(nuevo, uuid4(), AHORA), estado=estado)


@pytest.mark.parametrize(
    ("documentos", "trabajos", "hay_pendientes", "esperadas"),
    [
        ([DOCUMENTO], [_trabajo(EstadoTrabajo.hecho)], False, []),
        ([DOCUMENTO], [_trabajo(EstadoTrabajo.fallido)], False, []),  # un documento ilegible no bloquea
        ([DOCUMENTO], [_trabajo(EstadoTrabajo.en_curso)], False, [EN_PROCESO]),
        ([DOCUMENTO], [], False, [EN_PROCESO]),  # le falta el trabajo `lectura`
        (
            [DOCUMENTO],
            [_trabajo(EstadoTrabajo.hecho), _trabajo(EstadoTrabajo.pendiente, Etapa.validacion, uuid4())],
            False,
            [EN_PROCESO],
        ),
        ([], [], False, [SIN_DOCUMENTOS]),
        ([DOCUMENTO], [_trabajo(EstadoTrabajo.hecho)], True, [PENDIENTES]),
        ([], [_trabajo(EstadoTrabajo.pendiente)], True, [SIN_DOCUMENTOS, EN_PROCESO, PENDIENTES]),
    ],
)
def test_condiciones_en_su_orden(
    documentos: list[UUID], trabajos: list[Trabajo], hay_pendientes: bool, esperadas: list[CondicionPublicacion]
) -> None:
    assert condiciones_incumplidas(documentos, trabajos, hay_pendientes=hay_pendientes) == esperadas


def _requisito(estado: EstadoRevision | None) -> Requisito:
    return Requisito(
        id=uuid4(),
        documento_id=DOCUMENTO,
        texto_literal="SINT",
        pagina=1,
        bloque_id=uuid4(),
        tipo=TipoRequisito.habilitante,
        categoria=CategoriaRequisito.juridica,
        huella="a" * 64,
        fragmento_citado="SINT",
        localizador="p. 1",
        estado_revision=estado,
        motivo_revision="SINT duda",
    )


def test_la_decision_manda_sobre_la_validacion_y_la_empresa_no_ve_lo_interno() -> None:
    requisito = _requisito(EstadoRevision.pendiente_revision)
    cuenta = uuid4()
    decision = Decision(uuid4(), requisito.huella, EstadoRevision.descartado, "SINT no aplica", cuenta, AHORA)

    assert con_decision(requisito, None) is requisito
    decidido = con_decision(requisito, decision)

    assert (decidido.estado_revision, decidido.decidido_por, decidido.decidido_en, decidido.motivo_descarte) == (
        EstadoRevision.descartado,
        cuenta,
        AHORA,
        "SINT no aplica",
    )
    visible = para_empresa(decidido)
    assert (visible.motivo_revision, visible.decidido_por, visible.motivo_descarte) == (None, None, None)


@pytest.mark.parametrize("estado", [None, *EstadoRevision])
def test_esta_pendiente_lo_no_validado_y_lo_pendiente_de_revision(estado: EstadoRevision | None) -> None:
    assert esta_pendiente(_requisito(estado)) is (estado in (None, EstadoRevision.pendiente_revision))


@pytest.mark.parametrize("estado", list(EstadoTrabajo))
def test_una_extraccion_en_cualquier_estado_cuenta_como_pedida(estado: EstadoTrabajo) -> None:
    assert sin_extraccion_pedida([DOCUMENTO], [_trabajo(estado, Etapa.extraccion)]) == set()


def test_un_listo_para_extraer_sin_extraccion_sigue_en_proceso() -> None:
    otro = uuid4()
    trabajos = [_trabajo(EstadoTrabajo.hecho), _trabajo(EstadoTrabajo.hecho, Etapa.extraccion, otro)]

    assert sin_extraccion_pedida([DOCUMENTO, otro], trabajos) == {DOCUMENTO}
    assert condiciones_incumplidas([DOCUMENTO], trabajos, hay_pendientes=False, listos_para_extraer=[DOCUMENTO]) == [
        EN_PROCESO
    ]
