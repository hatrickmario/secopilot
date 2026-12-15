"""Fixtures de G2 (ADR-008 §3.14): MariaDB real de `compose.test.yml`, esquema creado con `alembic upgrade head`.

Cada prueba corre dentro de una transacción externa que se revierte al final; la sesión se une a ella con
`join_transaction_mode="create_savepoint"`.
"""

from collections.abc import Iterator

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from tests.rutas import BACKEND

URL = "mariadb+pymysql://secopilot:secopilot_test@127.0.0.1:13306/secopilot_test"


@pytest.fixture(scope="session")
def motor() -> Iterator[Engine]:
    """Motor sobre `secopilot_test` con el esquema al día."""
    config = AlembicConfig(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", URL)
    command.upgrade(config, "head")
    motor = create_engine(URL, pool_pre_ping=True)
    yield motor
    motor.dispose()


@pytest.fixture
def fabrica(motor: Engine) -> Iterator[sessionmaker[Session]]:
    """Fábrica de sesiones unida a una transacción externa que se revierte al terminar la prueba."""
    with motor.connect() as conexion:
        externa = conexion.begin()
        yield sessionmaker(conexion, expire_on_commit=False, join_transaction_mode="create_savepoint")
        externa.rollback()
