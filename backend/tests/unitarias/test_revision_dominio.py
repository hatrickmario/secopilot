"""Regla de estado tras la validación por agente (FR-30, change `validar-requisitos`)."""

import pytest

from secopilot.dominio.requisitos import EstadoRevision
from secopilot.dominio.revision import RespuestaValidacion, estado_tras_validacion


@pytest.mark.parametrize(
    ("respuesta", "esperado"),
    [
        (RespuestaValidacion(True, "SINT lo exige"), (EstadoRevision.validado_automaticamente, "SINT lo exige")),
        (RespuestaValidacion(False, "SINT duda"), (EstadoRevision.pendiente_revision, "SINT duda")),
        (RespuestaValidacion(True, ""), (EstadoRevision.validado_automaticamente, "el agente no dio un motivo")),
        (RespuestaValidacion(False, " \n"), (EstadoRevision.pendiente_revision, "el agente no dio un motivo")),
        (None, (EstadoRevision.pendiente_revision, "validación fallida")),
    ],
)
def test_solo_un_respalda_valida(respuesta: RespuestaValidacion | None, esperado: tuple[EstadoRevision, str]) -> None:
    assert estado_tras_validacion(respuesta) == esperado
