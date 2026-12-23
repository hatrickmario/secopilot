"""Contrato del `AlmacenTrabajos` sobre su implementación en memoria (la que usa G1; ADR-008 §3.14).

Las pruebas de `contrato_*` no saben qué implementación reciben: G2 puede repetirlas con `AlmacenTrabajosSql`.
"""

import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
from secopilot.servicios.memoria import AlmacenTrabajosMemoria
from secopilot.servicios.puertos import AlmacenTrabajos

OWNER = OwnerId(UUID("00000000-0000-4000-8000-0000000000f0"))
OTRO_OWNER = OwnerId(UUID("00000000-0000-4000-8000-0000000000f1"))
AMBITO_ID = UUID("00000000-0000-4000-8000-0000000000c1")
INICIO = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


class Reloj:
    def __init__(self) -> None:
        self.ahora = INICIO

    def __call__(self) -> datetime:
        return self.ahora


def _nuevo(etapa: Etapa = Etapa.lectura, unidad: UUID | None = None, owner: OwnerId = OWNER) -> NuevoTrabajo:
    return NuevoTrabajo(TipoPropietario.administracion, owner, Ambito.licitacion, AMBITO_ID, etapa, unidad or uuid4())


def _propios(almacen: AlmacenTrabajos, owner: OwnerId = OWNER) -> list[Trabajo]:
    """Los trabajos del ámbito de prueba de la administración que tiene ese propietario."""
    return almacen.listar_ambito(
        Ambito.licitacion, AMBITO_ID, tipo_propietario=TipoPropietario.administracion, owner_id=owner
    )


def _encolar(almacen: AlmacenTrabajos, reloj: Reloj, nuevo: NuevoTrabajo) -> UUID:
    """Encola y avanza el reloj un microsegundo: en MariaDB el orden de reclamo es el de `creado_en`, y a igual hora
    lo decide el `id` (aleatorio). Con el reloj parado, dos trabajos empatarían."""
    identificador = almacen.encolar(nuevo)
    reloj.ahora += timedelta(microseconds=1)
    return identificador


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
    assert len(_propios(almacen)) == 1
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
    ids = [_encolar(almacen, reloj, _nuevo()) for _ in range(3)]
    ajeno = _encolar(almacen, reloj, _nuevo(owner=OTRO_OWNER))
    reloj.ahora += timedelta(seconds=1)
    ids.append(_encolar(almacen, reloj, _nuevo()))

    assert [t.id for t in _propios(almacen)] == ids
    assert [t.id for t in _propios(almacen, OTRO_OWNER)] == [ajeno]
    assert [t.id for t in almacen.listar_ambito_global(Ambito.licitacion, AMBITO_ID)] == [*ids[:3], ajeno, ids[3]]
    assert almacen.listar_ambito_global(Ambito.postulacion, AMBITO_ID) == []


def contrato_listar_ambito_aisla_por_propietario_y_tipo(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    propio = almacen.encolar(_nuevo())

    def listar(tipo: TipoPropietario, owner: OwnerId, ambito: Ambito = Ambito.licitacion) -> list[Trabajo]:
        return almacen.listar_ambito(ambito, AMBITO_ID, tipo_propietario=tipo, owner_id=owner)

    assert [t.id for t in listar(TipoPropietario.administracion, OWNER)] == [propio]
    assert listar(TipoPropietario.administracion, OTRO_OWNER) == []  # otro propietario del mismo ámbito
    assert listar(TipoPropietario.empresa, OWNER) == []  # mismo `owner_id`, otro tipo de propietario
    assert listar(TipoPropietario.administracion, OWNER, Ambito.postulacion) == []  # otro ámbito


def contrato_listar_version_da_los_de_esa_version_del_tipo_sin_mirar_el_owner(
    almacen: AlmacenTrabajos, reloj: Reloj
) -> None:
    v1 = _encolar(almacen, reloj, _nuevo())
    v1_otro_owner = _encolar(almacen, reloj, _nuevo(owner=OTRO_OWNER))
    v2 = _encolar(almacen, reloj, replace(_nuevo(), version_ambito=2))
    de_empresa = replace(_nuevo(), tipo_propietario=TipoPropietario.empresa)
    _encolar(almacen, reloj, de_empresa)

    def listar(version: int, tipo: TipoPropietario = TipoPropietario.administracion) -> list[UUID]:
        return [t.id for t in almacen.listar_version(Ambito.licitacion, AMBITO_ID, version, tipo_propietario=tipo)]

    assert listar(1) == [v1, v1_otro_owner]
    assert listar(2) == [v2]
    assert listar(3) == []
    assert len(listar(1, TipoPropietario.empresa)) == 1


def contrato_reclamar(almacen: AlmacenTrabajos, reloj: Reloj) -> None:
    primero = _encolar(almacen, reloj, _nuevo(Etapa.lectura))
    segundo = _encolar(almacen, reloj, _nuevo(Etapa.lectura))
    extraccion = _encolar(almacen, reloj, _nuevo(Etapa.extraccion))
    reclamada_en = reloj.ahora.replace(tzinfo=None)

    assert almacen.reclamar(set()) is None
    reclamado = almacen.reclamar({Etapa.lectura})
    assert reclamado is not None
    assert reclamado.id == primero
    assert (reclamado.estado, reclamado.intentos, reclamado.latido) == (
        EstadoTrabajo.en_curso,
        1,
        reclamada_en,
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

    assert almacen.cerrar(identificador, uuid4(), EstadoTrabajo.hecho) is Cierre.perdido
    assert almacen.cerrar(uuid4(), reclamado.token_reclamo, EstadoTrabajo.hecho) is Cierre.perdido
    assert almacen.obtener(identificador) == reclamado  # no se escribió nada

    assert (
        almacen.cerrar(identificador, reclamado.token_reclamo, EstadoTrabajo.hecho, None, [siguiente]) is Cierre.escrito
    )
    cerrado = almacen.obtener(identificador)
    assert cerrado is not None
    assert (cerrado.estado, cerrado.token_reclamo, cerrado.latido) == (EstadoTrabajo.hecho, None, None)
    assert len(_propios(almacen)) == 2
    # El token ya no vale: un segundo cierre no escribe ni encola.
    assert (
        almacen.cerrar(identificador, reclamado.token_reclamo, EstadoTrabajo.fallido, "x", [_nuevo(Etapa.extraccion)])
        is Cierre.perdido
    )
    assert len(_propios(almacen)) == 2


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
    assert [t.id for t in _propios(almacen)].count(existente) == 1
    assert len(_propios(almacen)) == 2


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
    contrato_listar_ambito_aisla_por_propietario_y_tipo,
    contrato_listar_version_da_los_de_esa_version_del_tipo_sin_mirar_el_owner,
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


def test_a_igual_hora_el_orden_de_reclamo_es_el_de_encolado(reloj: Reloj) -> None:
    almacen = AlmacenTrabajosMemoria(reloj)
    ids = [almacen.encolar(_nuevo()) for _ in range(5)]

    assert [t.id for t in _propios(almacen)] == ids
    assert [almacen.reclamar({Etapa.lectura}) for _ in ids] == [almacen.obtener(i) for i in ids]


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
