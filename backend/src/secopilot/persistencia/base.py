"""Base declarativa de los modelos, motor y fábrica de sesiones de SQLAlchemy (ADR-008 §3.2 y §3.4)."""

import importlib
import pkgutil

from sqlalchemy import DateTime, Engine, create_engine
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

import secopilot.persistencia as _paquete

# MariaDB redondea `DATETIME` a segundos si no se pide precisión: el orden de reclamo y el latido necesitan microsegundos.
HORA = DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


class Base(DeclarativeBase):
    """Base declarativa de todos los modelos de `persistencia`."""


def crear_motor(url: str) -> Engine:
    """Motor para esa URL (MariaDB con `pymysql`). No conecta hasta la primera consulta."""
    return create_engine(url, pool_pre_ping=True)


def crear_fabrica(motor: Engine) -> sessionmaker[Session]:
    """Fábrica de sesiones: los objetos siguen usables tras `commit` (`expire_on_commit=False`)."""
    return sessionmaker(motor, expire_on_commit=False)


def importar_modelos() -> None:
    """Importa cada módulo de `persistencia`, para que todos los modelos queden registrados en `Base.metadata`.

    Lo usa `alembic/env.py`: así una historia nueva no tiene que acordarse de añadir su módulo a la lista.
    """
    for modulo in pkgutil.iter_modules(_paquete.__path__):
        importlib.import_module(f"{_paquete.__name__}.{modulo.name}")
