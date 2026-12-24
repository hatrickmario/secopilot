"""Reglas puras de ejecuciones: resumen por etapa, término y registro agregado (ADR-008 §3.12)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.bloques import TiemposOcr
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import (
    Ejecucion,
    LlamadaModelo,
    ResumenEtapa,
    componer_registro,
    coste_de_llamada_fallida,
    ejecucion_terminada,
    fin_de_ejecucion,
    propietario_de_ejecucion,
    resumir_etapas,
    siguiente_version,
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


def _ejecucion(
    hash_umbrales: str | None = None, hash_precios: str | None = None, parametros: dict[str, Any] | None = None
) -> Ejecucion:
    return Ejecucion(
        id=uuid4(),
        tipo_propietario=TipoPropietario.administracion,
        owner_id=OWNER_ADMINISTRACION,
        ambito=Ambito.licitacion,
        ambito_id=AMBITO_ID,
        version_ambito=1,
        commit="SINT-commit",
        hash_prompts="h",
        hash_umbrales=hash_umbrales,
        hash_precios=hash_precios,
        iniciada_en=INICIO,
        precios_fecha="2026-12-15",
        parametros=parametros or {},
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
    trabajos = [_trabajo(segundos=30)]
    registro = componer_registro(
        _ejecucion(), [_llamada("a", "v1", "m2"), _llamada("b", "v2", "m1"), _llamada("a", "v3", "m1")], trabajos
    )

    assert registro.modelos == ("m1", "m2")
    assert registro.prompts == {"a": "v3", "b": "v2"}
    assert (registro.tokens_entrada, registro.tokens_salida) == (300, 150)
    assert registro.coste_usd == 1.5
    assert registro.duracion_s == 30.0
    assert (registro.inicio, registro.fin, registro.commit, registro.precios_fecha) == (
        INICIO,
        INICIO + timedelta(seconds=30),
        "SINT-commit",
        "2026-12-15",
    )
    assert registro.etapas == resumir_etapas(trabajos)


def test_sin_llamadas_el_coste_es_cero_y_solo_es_nulo_si_a_una_llamada_le_falta_el_precio() -> None:
    assert componer_registro(_ejecucion(), [], []).coste_usd == 0.0
    assert componer_registro(_ejecucion(), [_llamada(coste=0.0)], []).coste_usd == 0.0
    assert componer_registro(_ejecucion(), [_llamada(), _llamada(coste=None)], []).coste_usd is None


def test_una_ejecucion_sin_trabajos_o_con_alguno_en_marcha_no_tiene_fin_ni_duracion() -> None:
    for trabajos in (
        [],
        [_trabajo(), _trabajo(estado=EstadoTrabajo.pendiente)],
        [_trabajo(estado=EstadoTrabajo.en_curso)],
    ):
        registro = componer_registro(_ejecucion(), [], trabajos)

        assert (registro.fin, registro.duracion_s) == (None, None)


def test_sin_llamadas_no_hay_tokens_modelos_ni_prompts() -> None:
    registro = componer_registro(_ejecucion(), [], [])

    assert (registro.tokens_entrada, registro.tokens_salida, registro.modelos, registro.prompts) == (0, 0, (), {})


def test_el_fin_es_la_ultima_actualizacion_sea_cual_sea_el_orden_de_los_cierres() -> None:
    cerrados = [_trabajo(segundos=9), _trabajo(estado=EstadoTrabajo.fallido, segundos=3), _trabajo(segundos=5)]

    assert fin_de_ejecucion(cerrados) == INICIO + timedelta(seconds=9)
    assert fin_de_ejecucion(list(reversed(cerrados))) == INICIO + timedelta(seconds=9)
    assert fin_de_ejecucion([]) is None
    assert fin_de_ejecucion([*cerrados, _trabajo(estado=EstadoTrabajo.pendiente, segundos=99)]) is None


def test_la_duracion_nunca_es_negativa() -> None:
    assert componer_registro(_ejecucion(), [], [_trabajo(segundos=-5)]).duracion_s == 0.0


def test_los_parametros_llevan_los_hashes_presentes_y_los_umbrales_guardados() -> None:
    umbrales = {"intentos_max": 2, "modelo_timeout_s": 120}

    completo = componer_registro(_ejecucion("u" * 64, "p" * 64, {"umbrales": umbrales}), [], [])
    vacio = componer_registro(_ejecucion(), [], [])

    assert completo.parametros == {"hash_umbrales": "u" * 64, "hash_precios": "p" * 64, "umbrales": umbrales}
    assert vacio.parametros == {}


def test_un_fallo_sin_coste_ni_tokens_cuesta_cero_y_con_tokens_sin_precio_sigue_sin_coste() -> None:
    assert coste_de_llamada_fallida(None, (0, 0, 0, 0)) == 0.0
    assert coste_de_llamada_fallida(None, (0, 3, 0, 0)) is None
    assert coste_de_llamada_fallida(0.5, (7, 0, 0, 0)) == 0.5
    assert coste_de_llamada_fallida(0.0, (0, 0, 0, 0)) == 0.0


def test_la_siguiente_version_es_la_ultima_mas_uno_y_la_primera_es_uno() -> None:
    assert siguiente_version(None) == 1
    assert siguiente_version(0) == 1
    assert siguiente_version(4) == 5


def test_los_tiempos_de_ocr_son_la_media_por_pagina_y_el_maximo_en_paralelo() -> None:
    tiempos = [TiemposOcr(3.0, 2, 1), TiemposOcr(9.0, 2, 2)]

    registro = componer_registro(_ejecucion(), [], [], tiempos_ocr=tiempos)

    assert (registro.ocr_segundos_por_pagina, registro.ocr_paginas_en_paralelo) == (3.0, 2)
    sin = componer_registro(_ejecucion(), [], [])
    assert (sin.ocr_segundos_por_pagina, sin.ocr_paginas_en_paralelo) == (None, None)
