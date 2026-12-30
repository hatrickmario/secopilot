"""Lo que del almacén SQL de trabajos se puede comprobar sin base de datos (G1). El contrato contra MariaDB es G2."""

import inspect
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.engine import default
from sqlalchemy.exc import OperationalError

from secopilot.dominio.bloques import ResultadoLectura, ResumenLectura
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.trabajos import (
    Ambito,
    Cierre,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    crear_trabajo,
)
from secopilot.persistencia import trabajos as modulo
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
    def __init__(self, sesion: Any) -> None:
        self.sesion = sesion

    def begin(self) -> Any:
        sesion = self.sesion
        return type("_Contexto", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})()

    __call__ = begin


class _SesionQueDevuelve:
    """Sesión que guarda las consultas y devuelve siempre `valor` como resultado escalar."""

    def __init__(self, valor: Any) -> None:
        self.consultas: list[Any] = []
        self._valor = valor

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(consulta)
        valor = self._valor
        return type("_Resultado", (), {"scalar_one": lambda self: valor, "scalars": lambda self: iter(())})()


def _sql(consulta: Any) -> str:
    return str(consulta.compile(dialect=MariaDBDialect()))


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


def test_encolar_inserta_o_deja_igual_la_fila_con_esa_huella_y_la_relee_con_bloqueo() -> None:
    """Con REPEATABLE READ, tras perder la carrera una lectura normal no vería la fila de la otra transacción."""
    identificador = uuid4()
    sesion = _SesionQueDevuelve(identificador)
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: AHORA)  # type: ignore[arg-type]
    nuevo = NuevoTrabajo(TipoPropietario.empresa, uuid4(), Ambito.repositorio, uuid4(), Etapa.lectura, uuid4())

    assert almacen.encolar(nuevo) == identificador

    inserta, relee = (_sql(c) for c in sesion.consultas)
    assert "INSERT INTO trabajos" in inserta
    assert "ON DUPLICATE KEY UPDATE id = trabajos.id" in inserta  # no cambia nada si la huella ya existe
    assert "VALUES(id)" not in inserta
    assert "WHERE trabajos.huella_trabajo =" in relee
    assert relee.endswith("FOR UPDATE")  # lectura con bloqueo: ve lo último confirmado y evita interbloqueos


def test_listar_ambito_filtra_por_tipo_y_por_propietario() -> None:
    sesion = _SesionQueDevuelve(None)
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: AHORA)  # type: ignore[arg-type]

    assert (
        almacen.listar_ambito(
            Ambito.licitacion, uuid4(), tipo_propietario=TipoPropietario.empresa, owner_id=OwnerId(uuid4())
        )
        == []
    )

    sql = _sql(sesion.consultas[0])
    for condicion in ("ambito =", "ambito_id =", "tipo_propietario =", "owner_id ="):
        assert f"trabajos.{condicion}" in sql
    assert "ORDER BY trabajos.creado_en, trabajos.id" in sql


def test_listar_version_filtra_la_version_en_la_consulta_y_no_el_owner() -> None:
    sesion = _SesionQueDevuelve(None)
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: AHORA)  # type: ignore[arg-type]

    assert almacen.listar_version(Ambito.licitacion, uuid4(), 2, tipo_propietario=TipoPropietario.administracion) == []

    sql = _sql(sesion.consultas[0])
    for condicion in ("ambito =", "ambito_id =", "version_ambito =", "tipo_propietario ="):
        assert f"trabajos.{condicion}" in sql
    assert "trabajos.owner_id =" not in sql
    assert "ORDER BY trabajos.creado_en, trabajos.id" in sql


def test_el_propietario_es_obligatorio_y_de_palabra_clave() -> None:
    parametros = inspect.signature(AlmacenTrabajosSql.listar_ambito).parameters

    for nombre in ("tipo_propietario", "owner_id"):
        assert parametros[nombre].kind is inspect.Parameter.KEYWORD_ONLY
        assert parametros[nombre].default is inspect.Parameter.empty


def test_las_horas_de_trabajos_guardan_microsegundos_en_mariadb() -> None:
    """Sin `fsp=6` MariaDB redondea a segundos: el orden de reclamo y el latido perderían precisión."""
    tabla = Base.metadata.tables["trabajos"]

    for columna in ("latido", "creado_en", "actualizado_en"):
        assert tabla.c[columna].type.compile(dialect=MariaDBDialect()) == "DATETIME(6)", columna
        assert tabla.c[columna].type.compile(dialect=default.DefaultDialect()) == "DATETIME", columna


def test_cerrar_escribe_la_lectura_en_la_sesion_que_hace_el_update_con_el_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _SesionUpdate(_Sesion):
        def execute(self, consulta: Any) -> Any:
            self.consultas.append(consulta)
            return type("_R", (), {"rowcount": 1, "first": lambda self: (uuid4(),)})()  # el documento existe

    recibidas: list[Any] = []
    monkeypatch.setattr(modulo, "escribir_resultado", lambda sesion, resultado: recibidas.append(sesion))
    sesion = _SesionUpdate()
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: datetime.now(UTC))  # type: ignore[arg-type]
    resultado = ResultadoLectura(
        TipoPropietario.administracion, OwnerId(uuid4()), uuid4(), uuid4(), ResumenLectura(1, ()), ()
    )

    assert almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.hecho, None, (), resultado) is Cierre.escrito

    assert recibidas == [sesion]  # la misma sesión (y transacción) que el UPDATE con el token
    assert "FOR UPDATE" in _sql(sesion.consultas[0])  # primero comprueba el documento (y lo bloquea)
    assert "UPDATE trabajos" in _sql(sesion.consultas[1])


def test_cerrar_con_una_indexacion_de_un_documento_retirado_falla_sin_escribir_la_lectura(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _SesionSinDocumento(_Sesion):
        def execute(self, consulta: Any) -> Any:
            self.consultas.append(consulta)
            return type("_R", (), {"rowcount": 1, "first": lambda self: None})()  # el documento ya no está

        def get_one(self, *_: Any) -> Any:  # `cerrar` mira la etapa del trabajo que falla
            return type("_F", (), {"etapa": Etapa.indexacion.value})()

    escritas: list[Any] = []
    monkeypatch.setattr(modulo, "escribir_resultado", lambda sesion, resultado: escritas.append(resultado))
    sesion = _SesionSinDocumento()
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: datetime.now(UTC))  # type: ignore[arg-type]
    resultado = ResultadoIndexacion(TipoPropietario.empresa, OwnerId(uuid4()), uuid4(), uuid4(), 3)
    siguiente = NuevoTrabajo(
        tipo_propietario=TipoPropietario.empresa,
        owner_id=resultado.owner_id,
        ambito=Ambito.repositorio,
        ambito_id=resultado.owner_id,
        etapa=Etapa.indexacion,
        unidad_id=resultado.documento_id,
    )

    assert almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.hecho, None, (siguiente,), resultado) is Cierre.escrito

    assert escritas == []  # sin UPDATE de `lecturas`
    actualizaciones = [c for c in sesion.consultas if _sql(c).startswith("UPDATE")]
    assert [_sql(c).split()[1] for c in actualizaciones] == ["trabajos"]  # y sin encolar la etapa siguiente
    parametros = actualizaciones[0].compile(dialect=MariaDBDialect()).params
    assert parametros["causa_fallo"] == "indexacion:documento_retirado"
    assert parametros["estado"] == EstadoTrabajo.fallido.value


def _interbloqueo(codigo: int = 1213) -> OperationalError:
    """Lo que lanza SQLAlchemy con un error de MariaDB: pymysql pone el código en `args[0]` (1213: interbloqueo)."""
    return OperationalError("SELECT ...", {}, Exception(codigo, "Deadlock found when trying to get lock"))


class _FabricaQueFalla:
    """Fábrica cuyas primeras `fallos` transacciones abortan con `error` al salir del bloque, como hace el COMMIT."""

    def __init__(self, sesion: Any, fallos: int, error: Exception) -> None:
        self.sesion = sesion
        self.fallos = fallos
        self.error = error
        self.transacciones = 0

    def begin(self) -> Any:
        fabrica = self

        class _Contexto:
            def __enter__(self) -> Any:
                fabrica.transacciones += 1
                if fabrica.transacciones <= fabrica.fallos:
                    raise fabrica.error
                return fabrica.sesion

            def __exit__(self, *a: object) -> None:
                return None

        return _Contexto()


def test_reclamar_reintenta_la_transaccion_si_mariadb_la_aborta_por_interbloqueo() -> None:
    fabrica = _FabricaQueFalla(_Sesion(), fallos=2, error=_interbloqueo())
    esperas: list[float] = []
    almacen = AlmacenTrabajosSql(fabrica, lambda: AHORA, esperar=esperas.append)  # type: ignore[arg-type]

    assert almacen.reclamar({Etapa.lectura}) is None

    assert fabrica.transacciones == 3
    assert len(esperas) == 2
    assert all(0 < espera <= 0.5 for espera in esperas)  # esperas cortas: el worker no se queda parado


def test_reclamar_deja_subir_el_interbloqueo_si_se_repite_en_todos_los_intentos() -> None:
    fabrica = _FabricaQueFalla(_Sesion(), fallos=99, error=_interbloqueo())
    almacen = AlmacenTrabajosSql(fabrica, lambda: AHORA, esperar=lambda _: None)  # type: ignore[arg-type]

    with pytest.raises(OperationalError):
        almacen.reclamar({Etapa.lectura})

    assert fabrica.transacciones == modulo.INTENTOS_INTERBLOQUEO == 3


@pytest.mark.parametrize("error", [_interbloqueo(2013), RuntimeError("otro fallo")])
def test_reclamar_no_reintenta_otros_errores(error: Exception) -> None:
    fabrica = _FabricaQueFalla(_Sesion(), fallos=1, error=error)
    almacen = AlmacenTrabajosSql(fabrica, lambda: AHORA, esperar=lambda _: None)  # type: ignore[arg-type]

    with pytest.raises(type(error)):
        almacen.reclamar({Etapa.lectura})

    assert fabrica.transacciones == 1


class _SesionActualiza(_Sesion):
    def execute(self, consulta: Any) -> Any:
        return type("_R", (), {"rowcount": 1})()


def _en_punto_de_salvaguarda() -> OperationalError:
    """Si el 1213 salta dentro de un `SAVEPOINT`, deshacerlo falla con 1305 y el interbloqueo queda de contexto."""
    error = OperationalError("ROLLBACK TO SAVEPOINT", {}, Exception(1305, "SAVEPOINT does not exist"))
    error.__context__ = _interbloqueo()
    return error


@pytest.mark.parametrize("error", [_interbloqueo(), _en_punto_de_salvaguarda()])
def test_cerrar_repite_la_transaccion_abortada_por_interbloqueo(error: Exception) -> None:
    fabrica = _FabricaQueFalla(_SesionActualiza(), fallos=2, error=error)
    esperas: list[float] = []
    almacen = AlmacenTrabajosSql(fabrica, lambda: AHORA, esperar=esperas.append)  # type: ignore[arg-type]

    assert almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.pendiente) is Cierre.escrito

    assert (fabrica.transacciones, len(esperas)) == (3, 2)


@pytest.mark.parametrize(("codigo", "transacciones"), [(1213, 3), (1020, 3), (2013, 1)])
def test_cerrar_deja_subir_lo_que_no_se_arregla_repitiendo(codigo: int, transacciones: int) -> None:
    fabrica = _FabricaQueFalla(_SesionActualiza(), fallos=99, error=_interbloqueo(codigo))
    almacen = AlmacenTrabajosSql(fabrica, lambda: AHORA, esperar=lambda _: None)  # type: ignore[arg-type]

    with pytest.raises(OperationalError):
        almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.pendiente)

    assert fabrica.transacciones == transacciones


@pytest.mark.parametrize(("rol", "encolados"), [(None, 0), ("pliego", 1)])
def test_la_extraccion_de_una_clasificacion_fallida_solo_se_encola_con_rol_del_usuario(
    rol: str | None, encolados: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _SesionUpdate(_Sesion):
        def execute(self, consulta: Any) -> Any:
            self.consultas.append(consulta)
            return SimpleNamespace(rowcount=1, scalar_one_or_none=lambda: rol, scalars=lambda: iter(()))

        def get_one(self, *_: Any) -> Any:
            return SimpleNamespace(etapa="clasificacion")

    insertados: list[Any] = []
    monkeypatch.setattr(modulo, "insertar_trabajo", lambda sesion, nuevo, ahora: insertados.append(nuevo))
    monkeypatch.setattr(modulo.AlmacenTrabajosSql, "_licitacion_de_requisitos", lambda self, _: None)
    monkeypatch.setattr(modulo.AlmacenTrabajosSql, "_etapa_de", lambda self, _: Etapa.clasificacion)
    almacen = modulo.AlmacenTrabajosSql(_Fabrica(_SesionUpdate()), lambda: datetime(2026, 12, 29, tzinfo=UTC))  # type: ignore[arg-type]
    siguiente = NuevoTrabajo(
        TipoPropietario.administracion, uuid4(), Ambito.licitacion, uuid4(), Etapa.extraccion, uuid4()
    )

    almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.fallido, "modelo:api", [siguiente])

    assert len(insertados) == encolados


@pytest.mark.parametrize("etapa", [Etapa.lectura, Etapa.extraccion])
def test_otra_etapa_fallida_no_encola_nada_aunque_haya_rol_del_usuario(
    etapa: Etapa, monkeypatch: pytest.MonkeyPatch
) -> None:
    insertados: list[Any] = []
    monkeypatch.setattr(modulo, "insertar_trabajo", lambda sesion, nuevo, ahora: insertados.append(nuevo))
    monkeypatch.setattr(modulo, "con_rol_del_usuario", lambda *_, **__: True)
    monkeypatch.setattr(modulo.AlmacenTrabajosSql, "_licitacion_de_requisitos", lambda self, _: None)
    monkeypatch.setattr(modulo.AlmacenTrabajosSql, "_etapa_de", lambda self, _: etapa)
    almacen = AlmacenTrabajosSql(_Fabrica(_SesionActualiza()), lambda: AHORA)  # type: ignore[arg-type]
    monkeypatch.setattr(almacen, "_al_fallar", lambda *_: None)
    monkeypatch.setattr(_SesionActualiza, "get_one", lambda *_: None, raising=False)
    siguiente = NuevoTrabajo(
        TipoPropietario.administracion, uuid4(), Ambito.licitacion, uuid4(), Etapa.extraccion, uuid4()
    )

    almacen.cerrar(uuid4(), uuid4(), EstadoTrabajo.fallido, "modelo:api", [siguiente])

    assert insertados == []


def test_la_etapa_de_un_trabajo_se_lee_en_su_propia_sesion() -> None:
    sesion = _SesionQueDevuelve(None)

    def ejecutar(consulta: Any) -> Any:
        sesion.consultas.append(consulta)
        return SimpleNamespace(scalar_one_or_none=lambda: "clasificacion")

    sesion.execute = ejecutar  # type: ignore[method-assign]
    almacen = AlmacenTrabajosSql(_Fabrica(sesion), lambda: AHORA)  # type: ignore[arg-type]

    assert almacen._etapa_de(uuid4()) is Etapa.clasificacion
    assert "trabajos.id =" in _sql(sesion.consultas[0])


@pytest.mark.parametrize(
    ("etapa", "rol", "encolados"),
    [(Etapa.clasificacion, True, 1), (Etapa.clasificacion, False, 0), (Etapa.lectura, True, 0)],
)
def test_una_clasificacion_agotada_por_latido_encola_la_extraccion_si_hay_rol(
    etapa: Etapa, rol: bool, encolados: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    nuevo = NuevoTrabajo(TipoPropietario.administracion, uuid4(), Ambito.licitacion, uuid4(), etapa, uuid4())
    fila = a_fila_trabajo(crear_trabajo(nuevo, uuid4(), AHORA))
    fila.estado, fila.intentos, fila.latido = EstadoTrabajo.en_curso.value, 2, AHORA
    siguiente = NuevoTrabajo(
        TipoPropietario.administracion, nuevo.owner_id, Ambito.licitacion, nuevo.ambito_id, Etapa.extraccion, uuid4()
    )

    class _Escalares(list[Any]):
        def all(self) -> list[Any]:
            return list(self)

    class _SesionVencidos(_Sesion):
        def execute(self, consulta: Any) -> Any:
            filas = [fila] if consulta.column_descriptions[0]["name"] == "TrabajoFila" else []
            return SimpleNamespace(scalars=lambda: _Escalares(filas))

    insertados: list[Any] = []
    monkeypatch.setattr(modulo, "insertar_trabajo", lambda sesion, nuevo, ahora: insertados.append(nuevo))
    monkeypatch.setattr(modulo, "con_rol_del_usuario", lambda *_, **__: rol)
    almacen = AlmacenTrabajosSql(_Fabrica(_SesionVencidos()), lambda: AHORA)  # type: ignore[arg-type]

    assert almacen.reencolar_vencidos(60, 2, lambda _: [siguiente]) == 1

    assert fila.estado == "fallido"
    assert len(insertados) == encolados
