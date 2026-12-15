"""Entorno de Alembic: todos los modelos de `secopilot.persistencia` y la URL de `Config` (o la de `alembic.ini`)."""

from logging.config import fileConfig

from sqlalchemy import create_engine

from alembic import context
from secopilot.config import Config
from secopilot.persistencia.base import Base, importar_modelos

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

importar_modelos()  # cada módulo de `persistencia` registra sus tablas en `Base.metadata`
target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or Config().base_datos_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    motor = create_engine(_url())
    with motor.connect() as conexion:
        context.configure(connection=conexion, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    motor.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
