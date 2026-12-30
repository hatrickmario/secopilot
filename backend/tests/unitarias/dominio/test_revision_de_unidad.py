"""`revision_unidad` en la huella de los trabajos y en el estado de un documento (EBI-156)."""

import hashlib
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from secopilot.dominio.publicacion import clasificaciones_sin_terminar, sin_extraccion_pedida
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
    de_la_ultima_revision,
    escribe_en_borrador,
    estado_documento,
    huella_trabajo,
    trabajo_fallido_documento,
)

AHORA = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
DOCUMENTO = UUID("00000000-0000-0000-0000-000000000001")


def _nuevo(etapa: Etapa = Etapa.lectura, revision: int = 1) -> NuevoTrabajo:
    return NuevoTrabajo(
        TipoPropietario.administracion,
        UUID(int=2),
        Ambito.licitacion,
        UUID(int=3),
        etapa,
        DOCUMENTO,
        revision_unidad=revision,
    )


def _trabajo(etapa: Etapa, revision: int, estado: EstadoTrabajo) -> Trabajo:
    return replace(crear_trabajo(_nuevo(etapa, revision), uuid4(), AHORA), estado=estado)


def test_la_huella_de_la_revision_1_es_la_de_antes() -> None:
    antes = f"licitacion|{UUID(int=3)}|lectura|{DOCUMENTO}|-|1"

    assert huella_trabajo(_nuevo()) == hashlib.sha256(antes.encode()).hexdigest()
    assert huella_trabajo(_nuevo(revision=2)) == hashlib.sha256(f"{antes}|2".encode()).hexdigest()
    assert crear_trabajo(_nuevo(revision=2), uuid4(), AHORA).revision_unidad == 2


def test_el_estado_es_el_de_la_revision_mas_alta() -> None:
    fallida = _trabajo(Etapa.extraccion, 1, EstadoTrabajo.fallido)
    en_cola = _trabajo(Etapa.lectura, 2, EstadoTrabajo.pendiente)

    assert estado_documento([fallida, en_cola]) is EstadoDocumento.en_cola
    assert trabajo_fallido_documento([fallida, en_cola]) is None
    assert de_la_ultima_revision([fallida, en_cola]) == [en_cola]


def test_la_publicacion_mira_la_extraccion_y_la_clasificacion_de_la_revision_mas_alta() -> None:
    trabajos = [
        _trabajo(Etapa.clasificacion, 1, EstadoTrabajo.hecho),
        _trabajo(Etapa.extraccion, 1, EstadoTrabajo.hecho),
        _trabajo(Etapa.lectura, 2, EstadoTrabajo.hecho),
    ]

    assert sin_extraccion_pedida([DOCUMENTO], trabajos) == {DOCUMENTO}
    assert clasificaciones_sin_terminar([DOCUMENTO], trabajos) == {DOCUMENTO}


def test_solo_la_relectura_de_una_revision_posterior_escribe_en_el_borrador() -> None:
    assert not escribe_en_borrador(Etapa.lectura, 1)
    assert escribe_en_borrador(Etapa.lectura, 2)
    assert escribe_en_borrador(Etapa.extraccion, 1)
