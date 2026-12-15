"""Lo que del almacén SQL de ejecuciones se comprueba sin base de datos (G1). El contrato contra MariaDB es G2."""

import json
from collections import namedtuple
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.ejecuciones import Ejecucion, EjecucionAjena, LlamadaModelo, NuevaEjecucion
from secopilot.dominio.trabajos import Ambito, TipoPropietario
from secopilot.persistencia.base import Base
from secopilot.persistencia.ejecuciones import (
    AlmacenEjecucionesSql,
    EjecucionFila,
    a_ejecucion,
    a_fila_llamada,
    a_llamada,
)

AHORA = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001 - UTC sin zona
Fila = namedtuple("Fila", "id tipo_propietario owner_id")


def _sql(consulta: Any) -> str:
    return str(consulta.compile(dialect=MariaDBDialect()))


class _Sesion:
    """Sesión que guarda las consultas y devuelve `fila` en `one()` y `ejecucion` en `scalars().first()`."""

    def __init__(self, fila: Any = None) -> None:
        self.consultas: list[Any] = []
        self._fila = fila

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(consulta)
        fila = self._fila
        return type(
            "_Resultado",
            (),
            {"one": lambda self: fila, "scalars": lambda self: type("_S", (), {"first": lambda self: None})()},
        )()


class _Fabrica:
    def __init__(self, sesion: Any) -> None:
        self.sesion = sesion

    def begin(self) -> Any:
        sesion = self.sesion
        return type("_Contexto", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})()

    __call__ = begin


def _nueva(**cambios: Any) -> NuevaEjecucion:
    base: dict[str, Any] = {
        "tipo_propietario": TipoPropietario.administracion,
        "owner_id": OWNER_ADMINISTRACION,
        "ambito": Ambito.licitacion,
        "ambito_id": uuid4(),
        "version_ambito": 1,
        "commit": "SINT-commit",
        "hash_prompts": "h",
        "hash_umbrales": "u",
        "hash_precios": "p",
        "iniciada_en": AHORA.replace(tzinfo=UTC),
        "precios_fecha": "2026-11-30",
        "parametros": {"umbrales": {"intentos_max": 2}},
    }
    return NuevaEjecucion(**(base | cambios))


def test_la_ejecucion_se_lee_de_su_fila() -> None:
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
        parametros=json.dumps({"umbrales": {"intentos_max": 2}}),
        iniciada_en=AHORA,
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
        "2026-11-30",
        {"umbrales": {"intentos_max": 2}},
    )


def test_una_fila_sin_parametros_da_un_diccionario_vacio() -> None:
    fila = EjecucionFila(
        id=uuid4(),
        tipo_propietario="empresa",
        owner_id=uuid4(),
        ambito="postulacion",
        ambito_id=uuid4(),
        version_ambito=1,
        commit="c",
        hash_prompts="h",
        iniciada_en=AHORA,
    )

    assert a_ejecucion(fila).parametros == {}


def test_la_tabla_ya_no_guarda_el_resumen_ni_la_hora_de_termino() -> None:
    """Etapas y término se derivan de `trabajos` al leer: una columna escrita al cerrar se perdía en las carreras."""
    columnas = {c.name for c in Base.metadata.tables["ejecuciones"].columns}

    assert not columnas & {"etapas", "terminada_en"}
    assert {"precios_fecha", "parametros", "iniciada_en"} <= columnas


def test_abrir_guarda_la_fecha_de_precios_y_los_parametros_y_relee_con_bloqueo() -> None:
    nueva = _nueva()
    sesion = _Sesion(Fila(uuid4(), "administracion", OWNER_ADMINISTRACION))
    almacen = AlmacenEjecucionesSql(_Fabrica(sesion))  # type: ignore[arg-type]

    almacen.abrir(nueva)

    inserta, relee = sesion.consultas
    assert "ON DUPLICATE KEY UPDATE id = ejecuciones.id" in _sql(inserta)
    valores = inserta.compile(dialect=MariaDBDialect()).params
    assert valores["precios_fecha"] == "2026-11-30"
    assert json.loads(valores["parametros"]) == {"umbrales": {"intentos_max": 2}}
    assert _sql(relee).endswith("FOR UPDATE")


def test_abrir_rechaza_la_ejecucion_que_es_de_otro_propietario() -> None:
    ajena = Fila(uuid4(), "empresa", uuid4())
    almacen = AlmacenEjecucionesSql(_Fabrica(_Sesion(ajena)))  # type: ignore[arg-type]

    with pytest.raises(EjecucionAjena):
        almacen.abrir(_nueva())


def test_buscar_solo_lee_y_filtra_por_la_clave_y_el_propietario() -> None:
    sesion = _Sesion()
    almacen = AlmacenEjecucionesSql(_Fabrica(sesion))  # type: ignore[arg-type]

    resultado = almacen.buscar(
        Ambito.licitacion, uuid4(), 3, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )

    assert resultado is None
    (consulta,) = sesion.consultas
    sql = _sql(consulta)
    assert sql.startswith("SELECT")
    assert "FOR UPDATE" not in sql
    for condicion in ("ambito =", "ambito_id =", "version_ambito =", "tipo_propietario =", "owner_id ="):
        assert f"ejecuciones.{condicion}" in sql


def _almacen_sqlite() -> tuple[AlmacenEjecucionesSql, list[str]]:
    """Motor SQLite en memoria con las tablas del modelo: solo para ver qué sentencias emite `registrar_llamada`."""
    motor = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(
        motor, tables=[Base.metadata.tables["ejecuciones"], Base.metadata.tables["llamadas_modelo"]]
    )
    sentencias: list[str] = []

    @event.listens_for(motor, "before_cursor_execute")
    def _capturar(conexion: Any, cursor: Any, sentencia: str, *resto: Any) -> None:
        sentencias.append(sentencia)

    return AlmacenEjecucionesSql(sessionmaker(motor)), sentencias


def test_registrar_una_llamada_solo_inserta_y_no_toca_la_fila_de_la_ejecucion() -> None:
    """INSERT en `llamadas_modelo` toma S sobre el padre (FK): un UPDATE después del padre daba interbloqueo (1213)."""
    almacen, sentencias = _almacen_sqlite()
    ejecucion_id = uuid4()
    with almacen._fabrica.begin() as sesion:
        sesion.execute(
            Base.metadata.tables["ejecuciones"]
            .insert()
            .values(
                id=ejecucion_id,
                tipo_propietario="administracion",
                owner_id=OWNER_ADMINISTRACION,
                ambito="licitacion",
                ambito_id=uuid4(),
                version_ambito=1,
                commit="c",
                hash_prompts="h",
                iniciada_en=AHORA,
            )
        )
    sentencias.clear()
    llamada = LlamadaModelo(uuid4(), ejecucion_id, uuid4(), "p", "v1", "m", 1, 2, 3, 4, 0.1, 0.5, 1, AHORA)

    almacen.registrar_llamada(llamada)

    emitidas = [x for x in sentencias if not x.upper().startswith(("PRAGMA", "BEGIN"))]
    assert len(emitidas) == 1
    assert emitidas[0].startswith("INSERT INTO llamadas_modelo")
    assert not any("UPDATE" in x.upper() for x in sentencias)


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
