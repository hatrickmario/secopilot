"""La migración 0002 crea `trabajos`, con su huella única, y baja sin tocar `cuentas`."""

from pathlib import Path

from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect

from alembic import command
from tests.rutas import BACKEND


def test_trabajos_sube_y_baja_con_huella_unica(tmp_path: Path) -> None:
    config = AlembicConfig(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path / 'm.db'}")
    motor = create_engine(config.get_main_option("sqlalchemy.url") or "")

    command.upgrade(config, "head")
    unicas = {tuple(u["column_names"]) for u in inspect(motor).get_unique_constraints("trabajos")}
    assert ("huella_trabajo",) in unicas

    command.downgrade(config, "0001")
    assert "trabajos" not in inspect(motor).get_table_names()
    assert "cuentas" in inspect(motor).get_table_names()
