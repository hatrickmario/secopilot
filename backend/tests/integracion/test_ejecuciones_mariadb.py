"""G2: ejecuciones y llamadas al modelo contra MariaDB real (change `registro-ejecuciones`).

Repite el contrato del almacén (`tests/unitarias/test_almacen_ejecuciones_memoria.py`) con `AlmacenEjecucionesSql` y
comprueba lo que solo InnoDB garantiza: la unicidad por ámbito y versión con aperturas concurrentes y la clave foránea
de las llamadas. Base `secopilot_test`, dentro de la transacción externa de `fabrica` (se revierte al terminar).
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.ejecuciones import LlamadaModelo
from secopilot.persistencia.base import crear_fabrica
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.servicios.puertos import AlmacenEjecuciones
from tests.unitarias.test_almacen_ejecuciones_memoria import CONTRATOS, _nueva


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen(fabrica: sessionmaker[Session], contrato: Callable[[AlmacenEjecuciones], None]) -> None:
    contrato(AlmacenEjecucionesSql(fabrica))


def test_una_llamada_sin_ejecucion_se_rechaza(fabrica: sessionmaker[Session]) -> None:
    almacen = AlmacenEjecucionesSql(fabrica)
    huerfana = LlamadaModelo(
        uuid4(), uuid4(), uuid4(), "p", "v1", "m", 1, 1, 0, 0, None, 0.1, 0, datetime(2026, 12, 15, tzinfo=UTC)
    )

    with pytest.raises(IntegrityError):
        almacen.registrar_llamada(huerfana, precios_fecha=None)


def test_dos_procesos_que_abren_lo_mismo_reciben_la_misma_ejecucion(motor_cuentas: Engine) -> None:
    """Con transacciones reales: `ON DUPLICATE KEY UPDATE` espera a la otra y devuelve la misma fila."""
    almacen = AlmacenEjecucionesSql(crear_fabrica(motor_cuentas))
    nueva = _nueva(ambito_id=uuid4())
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            identificadores = {f.result() for f in [pool.submit(almacen.abrir, nueva) for _ in range(8)]}

        assert len(identificadores) == 1
    finally:
        with motor_cuentas.begin() as conexion:
            conexion.execute(text("DELETE FROM ejecuciones WHERE ambito_id = :id"), {"id": nueva.ambito_id})
