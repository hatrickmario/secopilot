"""Lo que del almacén SQL de ejecuciones se comprueba sin base de datos (G1). El contrato contra MariaDB es G2."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.ejecuciones import Ejecucion, LlamadaModelo, ResumenEtapa
from secopilot.dominio.trabajos import Ambito, Etapa, TipoPropietario
from secopilot.persistencia.base import Base
from secopilot.persistencia.ejecuciones import (
    EjecucionFila,
    _etapas_a_texto,
    _etapas_desde_texto,
    a_ejecucion,
    a_fila_llamada,
    a_llamada,
)

AHORA = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001 - UTC sin zona


def test_las_etapas_ida_y_vuelta_no_cambian() -> None:
    etapas = (ResumenEtapa(Etapa.lectura, 1, 0.5, 0, 0), ResumenEtapa(Etapa.extraccion, 2, 3.0, 1, 1))

    assert _etapas_desde_texto(_etapas_a_texto(etapas)) == etapas
    assert _etapas_desde_texto(None) == ()
    assert _etapas_desde_texto("") == ()


def test_la_ejecucion_se_lee_de_su_fila() -> None:
    etapas = (ResumenEtapa(Etapa.extraccion, 2, 3.0, 1, 0),)
    fila = EjecucionFila(
        id=uuid4(),
        tipo_propietario="administracion",
        owner_id=OWNER_ADMINISTRACION,
        ambito="licitacion",
        ambito_id=uuid4(),
        version_ambito=2,
        commit="SINT-commit",
        hash_prompts="h",
        hash_umbrales=None,
        hash_precios="p",
        precios_fecha="2026-11-30",
        etapas=_etapas_a_texto(etapas),
        iniciada_en=AHORA,
        terminada_en=None,
    )

    ejecucion = a_ejecucion(fila)

    assert ejecucion == Ejecucion(
        fila.id,
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        Ambito.licitacion,
        fila.ambito_id,
        2,
        "SINT-commit",
        "h",
        None,
        "p",
        AHORA,
        None,
        etapas,
        "2026-11-30",
    )


def test_la_llamada_ida_y_vuelta_guarda_la_hora_en_utc_sin_zona() -> None:
    llamada = LlamadaModelo(
        uuid4(), uuid4(), uuid4(), "p", "v1", "m", 1, 2, 3, 4, None, 0.5, 1, AHORA.replace(tzinfo=UTC)
    )

    fila = a_fila_llamada(llamada)

    assert fila.creada_en == AHORA
    assert a_llamada(fila) == LlamadaModelo(
        llamada.id, llamada.ejecucion_id, llamada.trabajo_id, "p", "v1", "m", 1, 2, 3, 4, None, 0.5, 1, AHORA
    )


def test_el_modelo_declara_la_unicidad_y_la_clave_foranea() -> None:
    ejecuciones = Base.metadata.tables["ejecuciones"]
    llamadas = Base.metadata.tables["llamadas_modelo"]

    nombres = {c.name for c in ejecuciones.constraints}
    assert "uq_ejecuciones_ambito_version" in nombres
    assert [f.target_fullname for f in llamadas.foreign_keys] == ["ejecuciones.id"]
    assert "DATETIME(6)" in str(ejecuciones.c.iniciada_en.type.compile(dialect=MariaDBDialect()))
