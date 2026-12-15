"""Contrato del `AlmacenEjecuciones` sobre su implementación en memoria (la que usa G1; ADR-008 §3.14).

Las pruebas de `contrato_*` no saben qué implementación reciben: G2 las repite con `AlmacenEjecucionesSql`.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import LlamadaModelo, NuevaEjecucion, ResumenEtapa
from secopilot.dominio.trabajos import Ambito, Etapa, TipoPropietario
from secopilot.servicios.memoria import AlmacenEjecucionesMemoria
from secopilot.servicios.puertos import AlmacenEjecuciones

EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
INICIO = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _nueva(version: int = 1, ambito_id: UUID | None = None, empresa: bool = False) -> NuevaEjecucion:
    return NuevaEjecucion(
        tipo_propietario=TipoPropietario.empresa if empresa else TipoPropietario.administracion,
        owner_id=EMPRESA if empresa else OWNER_ADMINISTRACION,
        ambito=Ambito.postulacion if empresa else Ambito.licitacion,
        ambito_id=ambito_id or UUID("00000000-0000-4000-8000-0000000000c1"),
        version_ambito=version,
        commit="SINT-commit",
        hash_prompts="h" * 64,
        hash_umbrales="u" * 64,
        hash_precios=None,
        iniciada_en=INICIO,
    )


def _llamada(ejecucion_id: UUID, segundos: int = 0, coste: float | None = 0.25) -> LlamadaModelo:
    return LlamadaModelo(
        uuid4(),
        ejecucion_id,
        uuid4(),
        "SINT-prompt",
        "v1",
        "SINT-modelo",
        100,
        50,
        3,
        4,
        coste,
        0.5,
        1,
        INICIO + timedelta(seconds=segundos),
    )


def contrato_abrir_es_idempotente_por_ambito_y_version(almacen: AlmacenEjecuciones) -> None:
    primera = almacen.abrir(_nueva())

    assert almacen.abrir(_nueva()) == primera
    assert almacen.abrir(_nueva(version=2)) != primera
    assert almacen.abrir(_nueva(ambito_id=uuid4())) != primera


def contrato_la_ejecucion_vuelve_como_se_abrio(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva())

    leida = almacen.obtener(
        identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )

    assert leida is not None
    assert (leida.id, leida.commit, leida.hash_prompts, leida.hash_umbrales, leida.hash_precios) == (
        identificador,
        "SINT-commit",
        "h" * 64,
        "u" * 64,
        None,
    )
    assert (leida.ambito, leida.version_ambito, leida.terminada_en, leida.etapas, leida.precios_fecha) == (
        Ambito.licitacion,
        1,
        None,
        (),
        None,
    )
    assert leida.iniciada_en == INICIO.replace(tzinfo=None)


def contrato_las_lecturas_filtran_por_propietario(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva())
    almacen.registrar_llamada(_llamada(identificador), precios_fecha=None)

    assert almacen.obtener(identificador, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA) is None
    assert almacen.listar_llamadas(identificador, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA) == []
    assert (
        almacen.ultima(
            Ambito.licitacion, _nueva().ambito_id, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA
        )
        is None
    )
    assert (
        len(
            almacen.listar_llamadas(
                identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
            )
        )
        == 1
    )


def contrato_actualizar_el_resumen_y_reabrir(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva())
    etapas = (ResumenEtapa(Etapa.extraccion, 2, 1.5, 1, 0),)
    fin = INICIO + timedelta(seconds=9)

    almacen.actualizar_resumen(identificador, etapas, fin)

    cerrada = almacen.obtener(
        identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert cerrada is not None
    assert (cerrada.etapas, cerrada.terminada_en) == (etapas, fin.replace(tzinfo=None))
    almacen.actualizar_resumen(identificador, etapas, None)
    reabierta = almacen.obtener(
        identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert reabierta is not None
    assert reabierta.terminada_en is None


def contrato_la_ultima_es_la_de_mayor_version(almacen: AlmacenEjecuciones) -> None:
    ambito_id = uuid4()
    assert (
        almacen.ultima(
            Ambito.licitacion, ambito_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
        )
        is None
    )
    almacen.abrir(_nueva(version=1, ambito_id=ambito_id))
    segunda = almacen.abrir(_nueva(version=3, ambito_id=ambito_id))
    almacen.abrir(_nueva(version=2, ambito_id=ambito_id))

    ultima = almacen.ultima(
        Ambito.licitacion, ambito_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )

    assert ultima is not None
    assert ultima.id == segunda


def contrato_las_llamadas_se_guardan_enteras_y_en_orden(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva())
    segunda = _llamada(identificador, segundos=2)
    primera = _llamada(identificador, segundos=1, coste=None)

    almacen.registrar_llamada(segunda, precios_fecha=None)
    almacen.registrar_llamada(primera, precios_fecha=None)

    leidas = almacen.listar_llamadas(
        identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    esperadas = [primera, segunda]
    assert [x.id for x in leidas] == [x.id for x in esperadas]
    assert [(x.coste_usd, x.tokens_cache_lectura, x.tokens_cache_creacion, x.reintentos_http) for x in leidas] == [
        (None, 3, 4, 1),
        (0.25, 3, 4, 1),
    ]
    assert leidas[0].creada_en == primera.creada_en.replace(tzinfo=None)


def contrato_la_fecha_de_precios_es_la_primera_que_llega(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva())

    almacen.registrar_llamada(_llamada(identificador), precios_fecha=None)
    almacen.registrar_llamada(_llamada(identificador), precios_fecha="2026-11-30")
    almacen.registrar_llamada(_llamada(identificador), precios_fecha="2026-12-01")

    leida = almacen.obtener(
        identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert leida is not None
    assert leida.precios_fecha == "2026-11-30"


def contrato_una_ejecucion_de_empresa_se_lee_con_su_propietario(almacen: AlmacenEjecuciones) -> None:
    identificador = almacen.abrir(_nueva(empresa=True))

    assert almacen.obtener(identificador, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA) is not None
    assert (
        almacen.obtener(identificador, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION)
        is None
    )


CONTRATOS = [
    contrato_abrir_es_idempotente_por_ambito_y_version,
    contrato_la_ejecucion_vuelve_como_se_abrio,
    contrato_las_lecturas_filtran_por_propietario,
    contrato_actualizar_el_resumen_y_reabrir,
    contrato_la_ultima_es_la_de_mayor_version,
    contrato_las_llamadas_se_guardan_enteras_y_en_orden,
    contrato_la_fecha_de_precios_es_la_primera_que_llega,
    contrato_una_ejecucion_de_empresa_se_lee_con_su_propietario,
]


@pytest.fixture(params=[AlmacenEjecucionesMemoria], ids=["memoria"])
def almacen(request: pytest.FixtureRequest) -> AlmacenEjecuciones:
    fabrica: Callable[[], AlmacenEjecuciones] = request.param
    return fabrica()


@pytest.mark.parametrize("contrato", CONTRATOS, ids=lambda f: f.__name__)
def test_contrato_del_almacen(almacen: AlmacenEjecuciones, contrato: Callable[[AlmacenEjecuciones], None]) -> None:
    contrato(almacen)
