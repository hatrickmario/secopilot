"""Qué documento sirve de evidencia y cuándo una lista quita alguna (change `abrir-postulacion`)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from secopilot.dominio.postulaciones import es_vinculable, quita_evidencias
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
)


def _trabajo(etapa: Etapa, estado: EstadoTrabajo) -> Trabajo:
    nuevo = NuevoTrabajo(TipoPropietario.empresa, uuid4(), Ambito.repositorio, uuid4(), etapa, uuid4())
    return replace(crear_trabajo(nuevo, uuid4(), datetime(2026, 12, 16, tzinfo=UTC)), estado=estado)


LEIDO = _trabajo(Etapa.lectura, EstadoTrabajo.hecho)


@pytest.mark.parametrize(
    ("trabajos", "esperado"),
    [
        ([LEIDO, _trabajo(Etapa.indexacion, EstadoTrabajo.hecho)], True),
        ([LEIDO], False),  # procesado, pero sin indexar
        ([LEIDO, _trabajo(Etapa.indexacion, EstadoTrabajo.pendiente)], False),
        ([LEIDO, _trabajo(Etapa.indexacion, EstadoTrabajo.fallido)], False),
        ([_trabajo(Etapa.lectura, EstadoTrabajo.en_curso), _trabajo(Etapa.indexacion, EstadoTrabajo.hecho)], False),
        ([], False),
    ],
)
def test_solo_es_vinculable_lo_procesado_e_indexado(trabajos: list[Trabajo], esperado: bool) -> None:
    assert es_vinculable(trabajos) is esperado


def test_una_lista_quita_si_le_falta_algo_ya_vinculado() -> None:
    una, otra = uuid4(), uuid4()

    assert quita_evidencias([una], [otra])
    assert not quita_evidencias([una], [otra, una])
    assert not quita_evidencias([], [])
