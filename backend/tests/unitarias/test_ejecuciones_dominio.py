"""Reglas puras de ejecuciones: resumen por etapa, término y registro agregado (ADR-008 §3.12)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import (
    Ejecucion,
    LlamadaModelo,
    ResumenEtapa,
    componer_registro,
    ejecucion_terminada,
    propietario_de_ejecucion,
    resumir_etapas,
)
from secopilot.dominio.trabajos import (
    Ambito,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    crear_trabajo,
)

INICIO = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001 - UTC sin zona, como lo guardan los almacenes
AMBITO_ID = UUID("00000000-0000-4000-8000-0000000000c1")
EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))


def _trabajo(
    etapa: Etapa = Etapa.lectura,
    estado: EstadoTrabajo = EstadoTrabajo.hecho,
    intentos: int = 1,
    segundos: float = 0.0,
) -> Trabajo:
    nuevo = NuevoTrabajo(TipoPropietario.administracion, EMPRESA, Ambito.licitacion, AMBITO_ID, etapa, uuid4())
    trabajo = crear_trabajo(nuevo, uuid4(), INICIO)
    return replace(trabajo, estado=estado, intentos=intentos, actualizado_en=INICIO + timedelta(seconds=segundos))


def _ejecucion(terminada_en: datetime | None = None, etapas: tuple[ResumenEtapa, ...] = ()) -> Ejecucion:
    return Ejecucion(
        id=uuid4(),
        tipo_propietario=TipoPropietario.administracion,
        owner_id=OWNER_ADMINISTRACION,
        ambito=Ambito.licitacion,
        ambito_id=AMBITO_ID,
        version_ambito=1,
        commit="SINT-commit",
        hash_prompts="h",
        hash_umbrales=None,
        hash_precios=None,
        iniciada_en=INICIO,
        terminada_en=terminada_en,
        etapas=etapas,
        precios_fecha="2026-12-15",
    )


def _llamada(prompt: str = "p", version: str = "v1", modelo: str = "m", coste: float | None = 0.5) -> LlamadaModelo:
    return LlamadaModelo(
        uuid4(), uuid4(), uuid4(), prompt, version, modelo, 100, 50, 0, 0, coste, 0.1, 0, INICIO.replace(tzinfo=UTC)
    )


def test_el_propietario_de_administracion_es_siempre_el_fijo() -> None:
    assert propietario_de_ejecucion(TipoPropietario.administracion, EMPRESA) == OWNER_ADMINISTRACION
    assert propietario_de_ejecucion(TipoPropietario.empresa, EMPRESA) == EMPRESA


def test_la_ejecucion_termina_cuando_no_queda_nada_pendiente_ni_en_curso() -> None:
    assert ejecucion_terminada([_trabajo(), _trabajo(estado=EstadoTrabajo.fallido)])
    assert not ejecucion_terminada([_trabajo(), _trabajo(estado=EstadoTrabajo.pendiente)])
    assert not ejecucion_terminada([_trabajo(estado=EstadoTrabajo.en_curso)])
    assert ejecucion_terminada([])


def test_el_resumen_agrega_por_etapa_en_el_orden_global() -> None:
    trabajos = [
        _trabajo(Etapa.extraccion, segundos=4),
        _trabajo(Etapa.lectura, segundos=1),
        _trabajo(Etapa.extraccion, EstadoTrabajo.fallido, intentos=2, segundos=9),
        _trabajo(Etapa.extraccion, intentos=2, segundos=2),
    ]

    resumen = resumir_etapas(trabajos)

    assert resumen == (
        ResumenEtapa(Etapa.lectura, elementos=1, duracion_s=1.0, reintentos=0, fallidos=0),
        ResumenEtapa(Etapa.extraccion, elementos=2, duracion_s=9.0, reintentos=2, fallidos=1),
    )


def test_un_trabajo_sin_intentos_no_resta_reintentos() -> None:
    assert resumir_etapas([_trabajo(intentos=0)])[0].reintentos == 0


def test_sin_trabajos_no_hay_etapas() -> None:
    assert resumir_etapas([]) == ()


def test_el_registro_suma_tokens_y_coste_y_agrupa_modelos_y_prompts() -> None:
    fin = INICIO + timedelta(seconds=30)
    registro = componer_registro(
        _ejecucion(fin), [_llamada("a", "v1", "m2"), _llamada("b", "v2", "m1"), _llamada("a", "v3", "m1")]
    )

    assert registro.modelos == ("m1", "m2")
    assert registro.prompts == {"a": "v3", "b": "v2"}
    assert (registro.tokens_entrada, registro.tokens_salida) == (300, 150)
    assert registro.coste_usd == 1.5
    assert registro.duracion_s == 30.0
    assert (registro.inicio, registro.fin, registro.commit, registro.precios_fecha) == (
        INICIO,
        fin,
        "SINT-commit",
        "2026-12-15",
    )


def test_el_coste_es_nulo_sin_llamadas_o_si_alguna_no_tiene_precio() -> None:
    assert componer_registro(_ejecucion(), []).coste_usd is None
    assert componer_registro(_ejecucion(), [_llamada(), _llamada(coste=None)]).coste_usd is None


def test_una_ejecucion_abierta_no_tiene_fin_ni_duracion() -> None:
    registro = componer_registro(_ejecucion(), [])

    assert (registro.fin, registro.duracion_s) == (None, None)
    assert (registro.tokens_entrada, registro.modelos, registro.prompts) == (0, (), {})
