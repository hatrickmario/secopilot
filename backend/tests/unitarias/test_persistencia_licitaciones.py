"""Lo que de la tabla `licitaciones` y su repositorio se comprueba sin base de datos (G1). El contrato real es G2."""

import inspect
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.licitaciones import ZONA_BOGOTA, EstadoLicitacion, FichaSecop, Licitacion, LicitacionExistente
from secopilot.persistencia.base import Base
from secopilot.persistencia.licitaciones import LicitacionRepositorio, a_fila, a_licitacion
from secopilot.persistencia.secop import ClienteSecopReal, ClienteSecopReproductor
from secopilot.servicios.contenedor import crear_cliente_secop


def _licitacion(**cambios: Any) -> Licitacion:
    ficha = FichaSecop(
        codigo="SINT-001",
        nombre="Nombre",
        descripcion=None,
        referencia="REF",
        entidad="ENTIDAD",
        fase="Presentación de oferta",
        fecha_cierre=datetime(2027, 1, 15, 10, 0, tzinfo=ZONA_BOGOTA),
        presupuesto_oficial=Decimal(1500),
        url="https://x/SINT-001",
    )
    base = Licitacion(
        uuid4(), "SINT-001", EstadoLicitacion.borrador, ficha, datetime(2026, 12, 15, 10, 0, tzinfo=UTC), None
    )
    return Licitacion(**{**base.__dict__, **cambios})


def test_la_licitacion_ida_y_vuelta_no_cambia() -> None:
    licitacion = _licitacion(publicada_en=datetime(2026, 12, 16, 9, 0, tzinfo=UTC))

    fila = a_fila(licitacion, OWNER_ADMINISTRACION)

    assert (fila.tipo_propietario, fila.owner_id, fila.estado) == ("administracion", OWNER_ADMINISTRACION, "borrador")
    assert fila.fecha_cierre == datetime(2027, 1, 15, 15, 0)  # noqa: DTZ001 - UTC sin zona, como se guarda
    assert a_licitacion(fila) == licitacion


def test_los_datos_no_informados_vuelven_nulos() -> None:
    ficha = FichaSecop("SINT-001", None, None, None, None, None, None, None, "https://x")
    licitacion = _licitacion(ficha=ficha)

    assert a_licitacion(a_fila(licitacion, OWNER_ADMINISTRACION)) == licitacion


def test_el_presupuesto_leido_de_la_base_no_trae_ceros_a_la_derecha() -> None:
    fila = a_fila(_licitacion(), OWNER_ADMINISTRACION)
    fila.presupuesto_oficial = Decimal("1500.00")

    assert str(a_licitacion(fila).ficha.presupuesto_oficial) == "1500"


def test_una_licitacion_de_una_empresa_lleva_ese_tipo_de_propietario() -> None:
    assert a_fila(_licitacion(), OwnerId(uuid4())).tipo_propietario == "empresa"


def test_la_tabla_tiene_codigo_unico_y_el_indice_del_propietario() -> None:
    tabla = Base.metadata.tables["licitaciones"]

    assert tabla.c.codigo.unique is True
    assert {i.name for i in tabla.indexes} == {"ix_licitaciones_propietario"}
    assert tabla.c.owner_id.nullable is False
    assert tabla.c.tipo_propietario.nullable is False


class _Sesion:
    def __init__(self) -> None:
        self.consultas: list[Any] = []

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(consulta)
        return type(
            "_R",
            (),
            {"scalars": lambda self: type("_S", (), {"first": lambda self: None, "__iter__": lambda self: iter(())})()},
        )()


class _Fabrica:
    def __init__(self, sesion: _Sesion) -> None:
        self.sesion = sesion

    def __call__(self) -> Any:
        sesion = self.sesion
        return type("_C", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})()


def _sql(sesion: _Sesion) -> str:
    return str(sesion.consultas[-1].compile(dialect=MariaDBDialect())).replace("\n", " ")


def test_toda_lectura_del_repositorio_filtra_por_owner_id() -> None:
    sesion = _Sesion()
    repositorio = LicitacionRepositorio(_Fabrica(sesion))  # type: ignore[arg-type]

    assert repositorio.listar(owner_id=OWNER_ADMINISTRACION, estado=EstadoLicitacion.publicada) == []
    assert "licitaciones.owner_id = " in _sql(sesion)
    assert "licitaciones.estado = " in _sql(sesion)
    assert repositorio.listar(owner_id=OWNER_ADMINISTRACION) == []
    assert "licitaciones.estado" not in _sql(sesion).split("ORDER BY")[0].split("WHERE")[1]
    assert repositorio.obtener(uuid4(), owner_id=OWNER_ADMINISTRACION) is None
    assert "licitaciones.owner_id = " in _sql(sesion)
    assert "licitaciones.id = " in _sql(sesion)
    assert repositorio.obtener_por_codigo("SINT-001", owner_id=OWNER_ADMINISTRACION) is None
    assert "licitaciones.codigo = " in _sql(sesion)
    assert "licitaciones.owner_id = " in _sql(sesion)


def test_un_codigo_repetido_es_licitacion_existente() -> None:
    from sqlalchemy.exc import IntegrityError

    class _Rota:
        def begin(self) -> Any:
            return self

        def __enter__(self) -> Any:
            return type("_S", (), {"add": lambda self, fila: None})()

        def __exit__(self, *a: Any) -> bool:
            raise IntegrityError("INSERT", {}, Exception("duplicado"))

    with pytest.raises(LicitacionExistente):
        LicitacionRepositorio(_Rota()).crear(_licitacion(), owner_id=OWNER_ADMINISTRACION)  # type: ignore[arg-type]


def test_cada_metodo_publico_del_repositorio_exige_owner_id_de_palabra_clave() -> None:
    for nombre, metodo in inspect.getmembers(LicitacionRepositorio, inspect.isfunction):
        if nombre.startswith("_"):
            continue
        parametro = inspect.signature(metodo).parameters.get("owner_id")
        assert parametro is not None, nombre
        assert parametro.kind is inspect.Parameter.KEYWORD_ONLY, nombre
        assert parametro.default is inspect.Parameter.empty, nombre


def test_el_cliente_se_elige_con_la_configuracion(tmp_path: Any) -> None:
    reproductor = crear_cliente_secop(Config(cliente_secop="reproducir", grabaciones_secop_dir=tmp_path))
    real = crear_cliente_secop(Config(cliente_secop="real", secop_api_key_id="SINT-id", secop_api_key_secret="SINT-s"))
    sin_claves = crear_cliente_secop(Config(cliente_secop="real"))

    assert isinstance(reproductor, ClienteSecopReproductor)
    assert isinstance(real, ClienteSecopReal)
    assert isinstance(sin_claves, ClienteSecopReal)


def test_las_claves_de_secop_no_salen_en_la_representacion_de_la_configuracion() -> None:
    config = Config(secop_api_key_id="SINT-id", secop_api_key_secret="SINT-secreto")

    assert "SINT-secreto" not in repr(config)
