"""Qué documento sirve de evidencia y qué impide valorarlo (changes `abrir-postulacion` y `quitar-evidencia`)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.postulaciones import EvidenciasSinValorar, es_vinculable, evidencias_sin_valorar
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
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


UNA, OTRA, TERCERA = UUID(int=1), UUID(int=2), UUID(int=3)


@pytest.mark.parametrize(
    ("estados", "esperado"),
    [
        ({}, None),
        ({UNA: EstadoDocumento.procesado}, None),
        ({UNA: EstadoDocumento.en_cola}, EvidenciasSinValorar([])),
        ({UNA: EstadoDocumento.en_procesamiento, OTRA: EstadoDocumento.procesado}, EvidenciasSinValorar([])),
        ({UNA: EstadoDocumento.error_lectura}, EvidenciasSinValorar([UNA])),
        # La ilegible gana a la que está en proceso y solo se nombran las ilegibles, ordenadas por id.
        (
            {
                TERCERA: EstadoDocumento.indexacion_fallida,
                OTRA: EstadoDocumento.en_cola,
                UNA: EstadoDocumento.error_lectura,
            },
            EvidenciasSinValorar([UNA, TERCERA]),
        ),
    ],
)
def test_la_evidencia_ilegible_gana_a_la_que_esta_en_proceso(
    estados: dict[UUID, EstadoDocumento], esperado: EvidenciasSinValorar | None
) -> None:
    assert evidencias_sin_valorar(estados) == esperado
