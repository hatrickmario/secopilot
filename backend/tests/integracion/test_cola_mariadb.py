"""La cola de trabajos contra MariaDB real: contrato, dos workers, latido vencido y encolado concurrente (G2).

Aquí no hay doble: `SELECT ... FOR UPDATE SKIP LOCKED`, `INSERT ... ON DUPLICATE KEY UPDATE` y el aislamiento
REPEATABLE READ son de InnoDB. La base es `secopilot_test_cola` (ADR-008 §3.14) y cada prueba empieza con `trabajos`
vacía.
"""

import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.puertos import AlmacenTrabajos
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import drenar, procesar_siguiente
from tests.unitarias.test_almacen_trabajos_memoria import CONTRATOS, Reloj

OWNER = OwnerId(UUID("00000000-0000-4000-8000-0000000000f0"))
AMBITO_ID = UUID("00000000-0000-4000-8000-0000000000c1")
HILOS = 8


def _nuevo(etapa: Etapa = Etapa.lectura, unidad: UUID | None = None) -> NuevoTrabajo:
    return NuevoTrabajo(TipoPropietario.administracion, OWNER, Ambito.licitacion, AMBITO_ID, etapa, unidad or uuid4())


def _todos(almacen: AlmacenTrabajos) -> list[Trabajo]:
    return almacen.listar_ambito(
        Ambito.licitacion, AMBITO_ID, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER
    )


def _contenedor(
    fabrica: sessionmaker[Session], reloj: Callable[[], datetime], etapas: set[str] | None = None
) -> Contenedor:
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, reloj),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        reloj,
        etapas,
    )


def _a_la_vez(tareas: Sequence[Callable[[], Any]]) -> list[Any]:
    """Lanza cada tarea en su hilo, todas a la vez (barrera), y devuelve sus resultados; relanza la primera excepción."""
    barrera = threading.Barrier(len(tareas))

    def correr(tarea: Callable[[], Any]) -> Any:
        barrera.wait(timeout=30)
        return tarea()

    with ThreadPoolExecutor(max_workers=len(tareas)) as pool:
        futuros = [pool.submit(correr, tarea) for tarea in tareas]
        return [futuro.result(timeout=60) for futuro in futuros]


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen_sql(
    almacen_trabajos: AlmacenTrabajosSql, reloj: Reloj, contrato: Callable[[AlmacenTrabajos, Reloj], None]
) -> None:
    contrato(almacen_trabajos, reloj)


def test_dos_workers_no_reclaman_el_mismo_trabajo(fabrica_cola: sessionmaker[Session]) -> None:
    almacen = AlmacenTrabajosSql(fabrica_cola, lambda: datetime.now(UTC))
    esperados = {almacen.encolar(_nuevo()) for _ in range(60)}

    def worker() -> list[UUID]:
        reclamados: list[UUID] = []
        while (trabajo := almacen.reclamar({Etapa.lectura})) is not None:
            reclamados.append(trabajo.id)
        return reclamados

    por_worker = _a_la_vez([worker, worker, worker])

    todos = [identificador for lista in por_worker for identificador in lista]
    assert len(todos) == len(set(todos)) == len(esperados)  # ninguno dos veces ni ninguno sin reclamar
    assert set(todos) == esperados
    assert sum(1 for lista in por_worker if lista) >= 2  # el reparto es real: SKIP LOCKED no deja a nadie esperando
    assert {t.intentos for t in _todos(almacen)} == {1}
    assert {t.estado for t in _todos(almacen)} == {EstadoTrabajo.en_curso}


def test_dos_workers_ejecutan_cada_trabajo_una_sola_vez(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola, lambda: datetime.now(UTC), {"lectura", "extraccion"})
    ejecuciones: list[tuple[Etapa, UUID]] = []
    cerrojo = threading.Lock()

    def funcion(contexto: Contexto, trabajo: Trabajo) -> None:
        time.sleep(0.005)  # deja que el otro worker reclame mientras éste procesa
        with cerrojo:
            ejecuciones.append((trabajo.etapa, trabajo.id))

    registrar_etapa(contenedor.etapas, "lectura", funcion)
    registrar_etapa(contenedor.etapas, "extraccion", funcion)
    for _ in range(30):
        cola.encolar(
            contenedor,
            tipo_propietario="administracion",
            owner_id=OWNER,
            ambito=Ambito.licitacion,
            ambito_id=AMBITO_ID,
            etapa="lectura",
            unidad_id=uuid4(),
        )

    _a_la_vez([lambda: drenar(contenedor), lambda: drenar(contenedor)])

    trabajos = _todos(contenedor.trabajos)
    assert len(trabajos) == 60  # 30 lecturas y la extracción que encadena cada una
    assert Counter(Counter(ejecuciones).values()) == {1: 60}  # ninguna ejecución repetida
    assert {t.estado for t in trabajos} == {EstadoTrabajo.hecho}
    assert {t.intentos for t in trabajos} == {1}


def test_un_latido_vencido_se_reencola_y_el_resultado_tardio_se_descarta(fabrica_cola: sessionmaker[Session]) -> None:
    reloj = Reloj()
    almacen = AlmacenTrabajosSql(fabrica_cola, reloj)
    identificador = almacen.encolar(_nuevo())
    lento = almacen.reclamar({Etapa.lectura})
    assert lento is not None
    assert lento.token_reclamo is not None
    reloj.ahora += timedelta(seconds=cargar_umbrales().latido_vencimiento_s + 1)

    assert almacen.reencolar_vencidos(cargar_umbrales().latido_vencimiento_s, 3) == 1
    rapido = almacen.reclamar({Etapa.lectura})

    assert rapido is not None
    assert (rapido.id, rapido.intentos) == (identificador, 2)
    assert rapido.token_reclamo not in (None, lento.token_reclamo)
    # El worker lento termina tarde: su token ya no vale y no escribe nada.
    assert (
        almacen.cerrar(identificador, lento.token_reclamo, EstadoTrabajo.hecho, None, [_nuevo(Etapa.extraccion)])
        is Cierre.perdido
    )
    assert len(_todos(almacen)) == 1
    assert almacen.cerrar(identificador, rapido.token_reclamo, EstadoTrabajo.hecho) is Cierre.escrito
    cerrado = almacen.obtener(identificador)
    assert cerrado is not None
    assert cerrado.estado is EstadoTrabajo.hecho


def test_sin_intentos_el_trabajo_de_latido_vencido_pasa_a_fallido(fabrica_cola: sessionmaker[Session]) -> None:
    reloj = Reloj()
    contenedor = _contenedor(fabrica_cola, reloj, {"lectura"})
    umbrales = contenedor.umbrales

    def sin_latido(contexto: Contexto, trabajo: Trabajo) -> None:
        # La función se cuelga más que el vencimiento: otro proceso reencola el trabajo mientras se ejecuta.
        reloj.ahora += timedelta(seconds=umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contexto.contenedor) == 1

    registrar_etapa(contenedor.etapas, "lectura", sin_latido)
    identificador = cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER,
        ambito=Ambito.licitacion,
        ambito_id=AMBITO_ID,
        etapa="lectura",
        unidad_id=uuid4(),
    )

    for _ in range(umbrales.intentos_max):
        assert procesar_siguiente(contenedor) is True

    trabajo = contenedor.trabajos.obtener(identificador)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.causa_fallo, trabajo.intentos) == (
        EstadoTrabajo.fallido,
        "infraestructura:LatidoVencido",
        umbrales.intentos_max,
    )
    assert (trabajo.token_reclamo, trabajo.latido) == (None, None)
    assert procesar_siguiente(contenedor) is False


def _ronda_de_encolado(almacen: AlmacenTrabajosSql) -> None:
    nuevo = _nuevo()

    identificadores = _a_la_vez([partial(almacen.encolar, nuevo) for _ in range(HILOS)])

    assert len(set(identificadores)) == 1


def test_encolar_lo_mismo_a_la_vez_devuelve_siempre_el_mismo_trabajo(fabrica_cola: sessionmaker[Session]) -> None:
    """Con REPEATABLE READ el perdedor de la carrera debe releer con bloqueo y ver la fila del ganador."""
    almacen = AlmacenTrabajosSql(fabrica_cola, lambda: datetime.now(UTC))

    for _ in range(25):
        _ronda_de_encolado(almacen)

    assert len(_todos(almacen)) == 25


def _ronda_de_cierre(almacen: AlmacenTrabajosSql) -> None:
    unidad = uuid4()
    almacen.encolar(_nuevo(Etapa.lectura, unidad))
    lectura = almacen.reclamar({Etapa.lectura})
    assert lectura is not None
    assert lectura.token_reclamo is not None
    siguiente = _nuevo(Etapa.clasificacion, unidad)

    cierre, primero, segundo = _a_la_vez(
        [
            partial(almacen.cerrar, lectura.id, lectura.token_reclamo, EstadoTrabajo.hecho, None, [siguiente]),
            partial(almacen.encolar, siguiente),
            partial(almacen.encolar, siguiente),
        ]
    )

    assert cierre is Cierre.escrito
    assert isinstance(primero, UUID)
    assert primero == segundo
    assert [(t.etapa, t.id) for t in _todos(almacen) if t.unidad_id == unidad][1] == (Etapa.clasificacion, primero)
    assert len([t for t in _todos(almacen) if t.unidad_id == unidad]) == 2


def test_cerrar_y_encolar_la_misma_siguiente_a_la_vez_no_duplica_ni_falla(
    fabrica_cola: sessionmaker[Session],
) -> None:
    """El encadenado de `cerrar` y un `encolar` independiente se disputan la misma huella."""
    almacen = AlmacenTrabajosSql(fabrica_cola, lambda: datetime.now(UTC))

    for _ in range(25):
        _ronda_de_cierre(almacen)
