"""Contrato del `AlmacenTrabajos` sobre su implementación en memoria (la que usa G1; ADR-008 §3.14).

Las pruebas de `contrato_*` no saben qué implementación reciben: G2 puede repetirlas con `AlmacenTrabajosSql`.
"""

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario
from secopilot.servicios.memoria import AlmacenTrabajosMemoria
from secopilot.servicios.puertos import AlmacenTrabajos

OWNER = UUID("00000000-0000-4000-8000-0000000000f0")
OTRO_OWNER = UUID("00000000-0000-4000-8000-0000000000f1")
AMBITO_ID = UUID("00000000-0000-4000-8000-0000000000c1")
INICIO = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


class Reloj:
    def __init__(self) -> None:
        self.ahora = INICIO

    def __call__(self) -> datetime:
        return self.ahora


def _nuevo(etapa: Etapa = Etapa.lectura, unidad: UUID | None = None, owner: UUID = OWNER) -> NuevoTrabajo:
    return NuevoTrabajo(TipoPropietario.administracion, owner, Ambito.licitacion, AMBITO_ID, etapa, unidad or uuid4())


@pytest.fixture
def reloj() -> Reloj:
    return Reloj()


@pytest.fixture(params=[AlmacenTrabajosMemoria], ids=["memoria"])
def almacen(request: pytest.FixtureRequest, reloj: Reloj) -> AlmacenTrabajos:
    fabrica: Callable[[Callable[[], datetime]], AlmacenTrabajos] = request.param
    return fabrica(reloj)


def contrato_encolar_es_idempotente(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    nuevo = _nuevo()
    primero = almacen.encolar(nuevo)

    assert almacen.encolar(nuevo) == primero
    assert len(almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)) == 1
    trabajo = almacen.obtener(primero)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.intentos, trabajo.token_reclamo, trabajo.latido) == (
        EstadoTrabajo.pendiente,
        0,
        None,
        None,
    )
    assert almacen.obtener(uuid4()) is None


def contrato_la_huella_distingue_la_version(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    unidad = uuid4()
    primero = almacen.encolar(_nuevo(unidad=unidad))
    segundo = almacen.encolar(NuevoTrabajo(**{**_nuevo(unidad=unidad).__dict__, "version_prompt": "v2"}))

    assert primero != segundo


def contrato_listar_ambito_filtra_y_ordena(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    ids = []
    for _ in range(3):  # a la misma hora: manda el orden de encolado
        ids.append(almacen.encolar(_nuevo()))
    ajeno = almacen.encolar(_nuevo(owner=OTRO_OWNER))
    reloj.ahora += timedelta(seconds=1)
    ids.append(almacen.encolar(_nuevo()))

    todos = [t.id for t in almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)]
    assert todos == [*ids[:3], ajeno, ids[3]]
    assert [t.id for t in almacen.listar_ambito(Ambito.licitacion, AMBITO_ID, owner_id=OTRO_OWNER)] == [ajeno]
    assert almacen.listar_ambito(Ambito.postulacion, AMBITO_ID) == []


def contrato_reclamar(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    primero = almacen.encolar(_nuevo(Etapa.lectura))
    segundo = almacen.encolar(_nuevo(Etapa.lectura))
    extraccion = almacen.encolar(_nuevo(Etapa.extraccion))

    assert almacen.reclamar(set()) is None
    reclamado = almacen.reclamar({Etapa.lectura})
    assert reclamado is not None
    assert reclamado.id == primero
    assert (reclamado.estado, reclamado.intentos, reclamado.latido) == (
        EstadoTrabajo.en_curso,
        1,
        INICIO.replace(tzinfo=None),
    )
    assert reclamado.token_reclamo is not None
    assert almacen.obtener(primero) == reclamado
    siguiente = almacen.reclamar({Etapa.lectura})
    assert siguiente is not None
    assert siguiente.id == segundo
    assert almacen.reclamar({Etapa.lectura}) is None
    otra = almacen.reclamar({Etapa.lectura, Etapa.extraccion})
    assert otra is not None
    assert otra.id == extraccion


def contrato_cerrar_exige_el_token(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    identificador = almacen.encolar(_nuevo())
    reclamado = almacen.reclamar({Etapa.lectura})
    assert reclamado is not None
    assert reclamado.token_reclamo is not None
    siguiente = _nuevo(Etapa.clasificacion)

    assert almacen.cerrar(identificador, uuid4(), EstadoTrabajo.hecho) is False
    assert almacen.cerrar(uuid4(), reclamado.token_reclamo, EstadoTrabajo.hecho) is False
    assert almacen.obtener(identificador) == reclamado  # no se escribió nada

    assert almacen.cerrar(identificador, reclamado.token_reclamo, EstadoTrabajo.hecho, None, [siguiente]) is True
    cerrado = almacen.obtener(identificador)
    assert cerrado is not None
    assert (cerrado.estado, cerrado.token_reclamo, cerrado.latido) == (EstadoTrabajo.hecho, None, None)
    assert len(almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)) == 2
    # El token ya no vale: un segundo cierre no escribe ni encola.
    assert (
        almacen.cerrar(identificador, reclamado.token_reclamo, EstadoTrabajo.fallido, "x", [_nuevo(Etapa.extraccion)])
        is False
    )
    assert len(almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)) == 2


def contrato_cerrar_siguiente_ya_encolada(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    unidad = uuid4()
    almacen.encolar(_nuevo(Etapa.lectura, unidad))
    existente = almacen.encolar(_nuevo(Etapa.clasificacion, unidad))
    reclamado = almacen.reclamar({Etapa.lectura})
    assert reclamado is not None
    assert reclamado.token_reclamo is not None

    assert almacen.cerrar(
        reclamado.id, reclamado.token_reclamo, EstadoTrabajo.hecho, None, [_nuevo(Etapa.clasificacion, unidad)]
    )
    assert [t.id for t in almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)].count(existente) == 1
    assert len(almacen.listar_ambito(Ambito.licitacion, AMBITO_ID)) == 2


def contrato_latir_y_reencolar(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    identificador = almacen.encolar(_nuevo())
    reclamado = almacen.reclamar({Etapa.lectura})
    assert reclamado is not None
    assert reclamado.token_reclamo is not None
    token = reclamado.token_reclamo

    assert almacen.latir(set()) == 0
    assert almacen.latir({uuid4()}) == 0
    reloj.ahora += timedelta(seconds=30)
    assert almacen.latir({token}) == 1
    reloj.ahora += timedelta(seconds=30)
    assert almacen.reencolar_vencidos(40, 2) == 0  # el latido tiene 30 s
    reloj.ahora += timedelta(seconds=11)
    assert almacen.reencolar_vencidos(40, 2) == 1
    pendiente = almacen.obtener(identificador)
    assert pendiente is not None
    assert (pendiente.estado, pendiente.token_reclamo, pendiente.latido, pendiente.intentos) == (
        EstadoTrabajo.pendiente,
        None,
        None,
        1,
    )
    assert almacen.latir({token}) == 0  # el token anterior ya no late
    assert almacen.reencolar_vencidos(40, 2) == 0  # solo se tratan los `en_curso`


def contrato_sin_intentos_el_vencido_falla(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    identificador = almacen.encolar(_nuevo())
    for _ in range(2):
        assert almacen.reclamar({Etapa.lectura}) is not None
        reloj.ahora += timedelta(seconds=41)
        assert almacen.reencolar_vencidos(40, 2) == 1

    fallido = almacen.obtener(identificador)
    assert fallido is not None
    assert (fallido.estado, fallido.causa_fallo, fallido.intentos) == (
        EstadoTrabajo.fallido,
        "infraestructura:LatidoVencido",
        2,
    )
    assert almacen.reclamar({Etapa.lectura}) is None


def contrato_las_horas_se_guardan_en_utc_sin_zona(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    reloj.ahora = datetime(2026, 12, 15, 5, 0, tzinfo=timezone(timedelta(hours=-5)))
    identificador = almacen.encolar(_nuevo())

    trabajo = almacen.obtener(identificador)
    assert trabajo is not None
    assert trabajo.creado_en == datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001


CONTRATOS = [
    contrato_encolar_es_idempotente,
    contrato_la_huella_distingue_la_version,
    contrato_listar_ambito_filtra_y_ordena,
    contrato_reclamar,
    contrato_cerrar_exige_el_token,
    contrato_cerrar_siguiente_ya_encolada,
    contrato_latir_y_reencolar,
    contrato_sin_intentos_el_vencido_falla,
    contrato_las_horas_se_guardan_en_utc_sin_zona,
]


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen(
    almacen: AlmacenTrabajos, reloj: Reloj, contrato: Callable[[AlmacenTrabajos, Reloj], None]
) -> None:
    contrato(almacen, reloj)


def test_dos_hilos_nunca_reclaman_el_mismo_trabajo(reloj: Reloj) -> None:
    almacen = AlmacenTrabajosMemoria(reloj)
    for _ in range(40):
        almacen.encolar(_nuevo())
    reclamados: list[UUID] = []

    def reclamar_todo() -> None:
        while (trabajo := almacen.reclamar({Etapa.lectura})) is not None:
            reclamados.append(trabajo.id)

    hilos = [threading.Thread(target=reclamar_todo) for _ in range(4)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert len(reclamados) == len(set(reclamados)) == 40
