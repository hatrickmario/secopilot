"""G2: ejecuciones y llamadas al modelo contra MariaDB real (change `registro-ejecuciones`).

Repite el contrato del almacén (`tests/unitarias/test_almacen_ejecuciones_memoria.py`) con `AlmacenEjecucionesSql` y
comprueba lo que solo InnoDB garantiza: la unicidad por ámbito y versión con aperturas concurrentes, la clave foránea
de las llamadas, que llamadas concurrentes no se interbloquean (1213) y que dos workers que cierran los dos últimos
trabajos dejan la ejecución terminada. Las pruebas del contrato van en `secopilot_test`, dentro de la transacción
externa de `fabrica` (se revierte al terminar); las concurrentes confirman de verdad en `secopilot_test_cola`.
"""

import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.ejecuciones import LlamadaModelo
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.base import crear_fabrica
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import consultar_ejecucion
from secopilot.servicios.puertos import AlmacenEjecuciones
from secopilot.trabajos import cola
from tests.unitarias.test_almacen_ejecuciones_memoria import CONTRATOS, _llamada, _nueva


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen(fabrica: sessionmaker[Session], contrato: Callable[[AlmacenEjecuciones], None]) -> None:
    contrato(AlmacenEjecucionesSql(fabrica))


def test_una_llamada_sin_ejecucion_se_rechaza(fabrica: sessionmaker[Session]) -> None:
    almacen = AlmacenEjecucionesSql(fabrica)
    huerfana = LlamadaModelo(
        uuid4(), uuid4(), uuid4(), "p", "v1", "m", 1, 1, 0, 0, None, 0.1, 0, datetime(2026, 12, 15, tzinfo=UTC)
    )

    with pytest.raises(IntegrityError):
        almacen.registrar_llamada(huerfana)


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


def _a_la_vez(tareas: Sequence[Callable[[], Any]]) -> list[Any]:
    """Lanza cada tarea en su hilo, todas a la vez (barrera), y devuelve sus resultados; relanza la primera excepción."""
    barrera = threading.Barrier(len(tareas))

    def correr(tarea: Callable[[], Any]) -> Any:
        barrera.wait(timeout=30)
        return tarea()

    with ThreadPoolExecutor(max_workers=len(tareas)) as pool:
        futuros = [pool.submit(correr, tarea) for tarea in tareas]
        return [futuro.result(timeout=60) for futuro in futuros]


@pytest.fixture
def fabrica_confirmada(fabrica_cola: sessionmaker[Session]) -> Iterator[sessionmaker[Session]]:
    """`secopilot_test_cola` sin ejecuciones ni llamadas, antes y después: aquí las transacciones confirman."""

    def limpiar() -> None:
        with fabrica_cola.begin() as sesion:
            sesion.execute(text("DELETE FROM llamadas_modelo"))
            sesion.execute(text("DELETE FROM ejecuciones"))

    limpiar()
    yield fabrica_cola
    limpiar()


def test_llamadas_concurrentes_a_la_misma_ejecucion_no_se_interbloquean(
    fabrica_confirmada: sessionmaker[Session],
) -> None:
    """El INSERT del hijo toma S sobre el padre (FK): ya no hay un UPDATE del padre después que cause 1213."""
    almacen = AlmacenEjecucionesSql(fabrica_confirmada)
    ejecucion_id = almacen.abrir(_nueva(ambito_id=uuid4(), precios_fecha="2026-11-30"))

    def registrar() -> None:
        for _ in range(5):
            almacen.registrar_llamada(_llamada(ejecucion_id))

    _a_la_vez([registrar for _ in range(8)])

    llamadas = almacen.listar_llamadas(
        ejecucion_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert len(llamadas) == 40
    leida = almacen.obtener(
        ejecucion_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert leida is not None
    assert leida.precios_fecha == "2026-11-30"


def _contenedor_sql(fabrica: sessionmaker[Session]) -> Contenedor:
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, lambda: datetime.now(UTC)),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        ejecuciones=AlmacenEjecucionesSql(fabrica),
    )


def test_dos_workers_que_cierran_los_dos_ultimos_trabajos_dejan_la_ejecucion_terminada(
    fabrica_confirmada: sessionmaker[Session],
) -> None:
    """Etapas y término se calculan al leer: no hay un resumen que el segundo cierre pueda dejar viejo."""
    contenedor = _contenedor_sql(fabrica_confirmada)
    for _ in range(10):
        licitacion_id = uuid4()
        for _ in range(2):
            cola.encolar(
                contenedor,
                tipo_propietario="administracion",
                owner_id=OWNER_ADMINISTRACION,
                ambito=Ambito.licitacion,
                ambito_id=licitacion_id,
                etapa="extraccion",
                unidad_id=uuid4(),
            )
        reclamados = [cola.reclamar(contenedor, {Etapa.extraccion}) for _ in range(2)]
        assert None not in reclamados

        _a_la_vez(
            [
                (lambda t=t: cola.cerrar(contenedor, t, EstadoTrabajo.hecho))  # type: ignore[misc]
                for t in reclamados
            ]
        )

        ejecucion = contenedor.ejecuciones.ultima(
            Ambito.licitacion,
            licitacion_id,
            tipo_propietario=TipoPropietario.administracion,
            owner_id=OWNER_ADMINISTRACION,
        )
        assert ejecucion is not None
        registro = consultar_ejecucion(contenedor, licitacion_id, ejecucion.id)
        assert registro is not None
        assert registro.fin is not None
        assert registro.etapas[0].elementos == 2


def test_listar_version_filtra_por_version_en_mariadb(fabrica_confirmada: sessionmaker[Session]) -> None:
    contenedor = _contenedor_sql(fabrica_confirmada)
    licitacion_id: UUID = uuid4()
    for version in (1, 2, 2):
        contenedor.trabajos.encolar(
            NuevoTrabajo(
                TipoPropietario.administracion,
                OWNER_ADMINISTRACION,
                Ambito.licitacion,
                licitacion_id,
                Etapa.lectura,
                uuid4(),
                version_ambito=version,
            )
        )

    versiones = [
        len(
            contenedor.trabajos.listar_version(
                Ambito.licitacion, licitacion_id, v, tipo_propietario=TipoPropietario.administracion
            )
        )
        for v in (1, 2, 3)
    ]

    assert versiones == [1, 2, 0]
