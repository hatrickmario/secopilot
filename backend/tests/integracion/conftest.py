"""Servicios de G2: MariaDB de `compose.test.yml` y las tres bases de ADR-008 §3.14 (siempre en `127.0.0.1`).

Las credenciales son las fijas de `compose.test.yml`; no leen `.env`. `root` crea y borra las bases de la cola y de las
migraciones; las cuentas usan el usuario de la aplicación sobre `secopilot_test`.
"""

from collections.abc import Callable, Iterator

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from tests.rutas import BACKEND
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

HOST = "127.0.0.1"
PUERTO = 13306
BASE_CUENTAS = "secopilot_test"
BASE_COLA = "secopilot_test_cola"
BASE_MIGRACIONES = "secopilot_test_migraciones"
BASES_CREABLES = {BASE_COLA, BASE_MIGRACIONES}


def url(base: str | None, usuario: str, clave: str) -> URL:
    """URL de MariaDB de pruebas para esa base."""
    return URL.create("mariadb+pymysql", usuario, clave, HOST, PUERTO, base)


URL_ROOT = url(None, "root", "secopilot_root_test")
URL_APLICACION = url(BASE_CUENTAS, "secopilot", "secopilot_test")


def url_de_root(base: str) -> URL:
    return url(base, "root", "secopilot_root_test")


def configuracion_alembic(destino: URL) -> AlembicConfig:
    """Configuración de Alembic que apunta a `destino` (el `env.py` lee `sqlalchemy.url`)."""
    config = AlembicConfig(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", destino.render_as_string(hide_password=False).replace("%", "%%"))
    return config


def migrar(destino: URL) -> None:
    command.upgrade(configuracion_alembic(destino), "head")


@pytest.fixture(scope="session")
def servidor() -> Iterator[Engine]:
    """Conexión de administración al servidor, sin base por defecto."""
    motor = create_engine(URL_ROOT, pool_pre_ping=True)
    yield motor
    motor.dispose()


@pytest.fixture(scope="session")
def recrear_base(servidor: Engine) -> Callable[[str], None]:
    """Devuelve una función que deja vacía y sin tablas una de las bases creables."""

    def recrear(base: str) -> None:
        assert base in BASES_CREABLES, base  # los nombres de base no se pueden enlazar: solo los de la lista fija
        with servidor.connect() as conexion:
            existe = conexion.execute(
                text("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = :base"), {"base": base}
            ).scalar_one()
            nombre = servidor.dialect.identifier_preparer.quote(base)
            if (
                existe
            ):  # `DROP DATABASE IF EXISTS` sobre una base ausente da un aviso, y pytest convierte los avisos en errores
                conexion.execute(text(f"DROP DATABASE {nombre}"))
            conexion.execute(text(f"CREATE DATABASE {nombre} CHARACTER SET utf8mb4"))

    return recrear


@pytest.fixture(scope="session")
def motor_cuentas() -> Iterator[Engine]:
    """`secopilot_test` con el esquema de `alembic upgrade head`, creado una vez por sesión."""
    migrar(URL_APLICACION)
    motor = crear_motor(URL_APLICACION.render_as_string(hide_password=False))
    yield motor
    motor.dispose()


@pytest.fixture
def almacen_cuentas(motor_cuentas: Engine) -> Iterator[AlmacenCuentasSql]:
    """Almacén de cuentas dentro de una transacción externa que se revierte al terminar la prueba."""
    with motor_cuentas.connect() as conexion:
        externa = conexion.begin()
        fabrica = sessionmaker(conexion, expire_on_commit=False, join_transaction_mode="create_savepoint")
        yield AlmacenCuentasSql(fabrica)
        externa.rollback()


@pytest.fixture(scope="session")
def motor_cola(recrear_base: Callable[[str], None]) -> Iterator[Engine]:
    """`secopilot_test_cola`: la cola con transacciones reales, que confirman de verdad."""
    recrear_base(BASE_COLA)
    destino = url_de_root(BASE_COLA)
    migrar(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    yield motor
    motor.dispose()


@pytest.fixture
def fabrica_cola(motor_cola: Engine) -> sessionmaker[Session]:
    """Fábrica de sesiones de la cola, con `trabajos` vacía."""
    with motor_cola.begin() as conexion:
        conexion.execute(text("DELETE FROM trabajos"))
    return crear_fabrica(motor_cola)


@pytest.fixture
def reloj() -> Reloj:
    """Reloj manual: la prueba lo adelanta para vencer latidos sin esperar."""
    return Reloj()


@pytest.fixture
def almacen_trabajos(fabrica_cola: sessionmaker[Session], reloj: Reloj) -> AlmacenTrabajosSql:
    return AlmacenTrabajosSql(fabrica_cola, reloj)


@pytest.fixture
def fabrica(motor_cuentas: Engine) -> Iterator[sessionmaker[Session]]:
    """Fábrica de sesiones de `secopilot_test` unida a una transacción externa que se revierte al terminar la prueba."""
    with motor_cuentas.connect() as conexion:
        externa = conexion.begin()
        yield sessionmaker(conexion, expire_on_commit=False, join_transaction_mode="create_savepoint")
        externa.rollback()
