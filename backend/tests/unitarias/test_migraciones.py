"""La migración 0001 sube y baja, y deja el esquema igual a los modelos (el equivalente de `alembic check`)."""

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config as AlembicConfig
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from alembic import command
from secopilot.persistencia.cuentas import Base
from tests.rutas import BACKEND


def _config(base: Path) -> AlembicConfig:
    config = AlembicConfig(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{base}")
    return config


def test_subir_bajar_y_subir(tmp_path: Path) -> None:
    config = _config(tmp_path / "m.db")
    motor = create_engine(config.get_main_option("sqlalchemy.url") or "")

    command.upgrade(config, "head")
    assert {"cuentas", "sesiones"} <= set(inspect(motor).get_table_names())
    with motor.connect() as conexion:
        assert compare_metadata(MigrationContext.configure(conexion), Base.metadata) == []

    command.downgrade(config, "base")
    assert not {"cuentas", "sesiones"} & set(inspect(motor).get_table_names())
    command.upgrade(config, "head")
    assert "cuentas" in inspect(motor).get_table_names()
