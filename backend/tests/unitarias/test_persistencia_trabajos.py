"""Lo que del almacén SQL de trabajos se puede comprobar sin base de datos (G1). El contrato contra MariaDB es G2."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, crear_trabajo
from secopilot.persistencia.base import Base, crear_motor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql, a_fila_trabajo, a_trabajo

AHORA = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001


class _Sesion:
    """Sesión que guarda el último `select` que se le ejecuta y no devuelve filas."""

    def __init__(self) -> None:
        self.consultas: list[Any] = []

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(consulta)
        return type("_Resultado", (), {"scalars": lambda self: type("_S", (), {"first": lambda self: None})()})()


class _Fabrica:
    def __init__(self, sesion: _Sesion) -> None:
        self.sesion = sesion

    def begin(self) -> Any:
        sesion = self.sesion
        return type("_Contexto", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})()


def test_el_trabajo_ida_y_vuelta_no_cambia() -> None:
    nuevo = NuevoTrabajo(
        TipoPropietario.empresa, uuid4(), Ambito.repositorio, uuid4(), Etapa.indexacion, uuid4(), "v2", 3
    )
    trabajo = crear_trabajo(nuevo, uuid4(), AHORA)

    fila = a_fila_trabajo(trabajo)

    assert (fila.estado, fila.etapa, fila.ambito) == ("pendiente", "indexacion", "repositorio")
    assert a_trabajo(fila) == trabajo
    fila.estado = EstadoTrabajo.hecho.value
    assert a_trabajo(fila).estado is EstadoTrabajo.hecho


def test_la_tabla_trabajos_tiene_huella_unica_e_indices() -> None:
    tabla = Base.metadata.tables["trabajos"]

    assert tabla.c.huella_trabajo.unique is True
    assert {i.name for i in tabla.indexes} == {
        "ix_trabajos_estado_creado_en",
        "ix_trabajos_ambito",
        "ix_trabajos_propietario",
    }


def test_reclamar_bloquea_las_filas_saltando_las_ya_bloqueadas() -> None:
    sesion = _Sesion()
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: datetime.now(UTC))  # type: ignore[arg-type]

    assert almacen.reclamar({Etapa.lectura}) is None

    sql = str(sesion.consultas[0].compile(dialect=MariaDBDialect()))
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert "ORDER BY trabajos.creado_en, trabajos.id" in sql
    assert "LIMIT" in sql


def test_reclamar_sin_etapas_no_consulta() -> None:
    sesion = _Sesion()

    assert AlmacenTrabajosSql(_Fabrica(sesion), lambda: AHORA).reclamar([]) is None  # type: ignore[arg-type]
    assert sesion.consultas == []


def test_crear_motor_usa_el_dialecto_de_mariadb_sin_conectar() -> None:
    assert crear_motor("mariadb+pymysql://u:p@127.0.0.1:3306/x").dialect.name == "mariadb"
