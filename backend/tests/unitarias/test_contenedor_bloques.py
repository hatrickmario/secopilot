"""El contenedor en memoria lee los bloques que la cola en memoria escribe (S1-05)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.memoria import (
    AlmacenCuentasMemoria,
    AlmacenTrabajosMemoria,
    BloqueRepositorioMemoria,
    LicitacionRepositorioMemoria,
)


def _reloj() -> datetime:
    return datetime(2026, 12, 15, tzinfo=UTC)


def _armar(almacen: AlmacenTrabajosMemoria, **extra: object) -> Contenedor:
    return Contenedor(
        AlmacenCuentasMemoria(),
        almacen,
        LicitacionRepositorioMemoria(),
        ClienteSecopReproductor(Path(".")),
        cargar_umbrales(),
        **extra,  # type: ignore[arg-type]
    )


def test_en_memoria_comparte_el_repositorio_con_la_cola() -> None:
    contenedor = Contenedor.en_memoria()

    assert contenedor.bloques is contenedor.trabajos.bloques  # type: ignore[attr-defined]


def test_sin_bloques_explicitos_toma_los_de_la_cola_en_memoria() -> None:
    almacen = AlmacenTrabajosMemoria(_reloj)

    assert _armar(almacen).bloques is almacen.bloques


def test_unos_bloques_distintos_a_los_de_la_cola_en_memoria_se_rechazan() -> None:
    almacen = AlmacenTrabajosMemoria(_reloj)

    with pytest.raises(ValueError, match="bloques"):
        _armar(almacen, bloques=BloqueRepositorioMemoria())


def test_los_mismos_bloques_de_la_cola_se_aceptan() -> None:
    almacen = AlmacenTrabajosMemoria(_reloj)

    assert _armar(almacen, bloques=almacen.bloques).bloques is almacen.bloques
