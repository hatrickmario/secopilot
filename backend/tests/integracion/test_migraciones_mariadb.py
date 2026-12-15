"""Las migraciones contra MariaDB real: `upgrade head` → `downgrade base` → `upgrade head` y modelos al día (G2).

Base `secopilot_test_migraciones` (ADR-008 §3.14): nadie más la usa, así que se puede bajar del todo.
"""

from collections.abc import Callable

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from alembic import command
from secopilot.persistencia.base import Base, crear_motor, importar_modelos
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root


def _tablas(motor: Engine) -> set[str]:
    return set(inspect(motor).get_table_names()) - {"alembic_version"}


def test_subir_bajar_y_volver_a_subir_deja_el_esquema_de_los_modelos(recrear_base: Callable[[str], None]) -> None:
    importar_modelos()
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        assert _tablas(motor) == set(Base.metadata.tables)

        command.downgrade(config, "base")
        assert _tablas(motor) == set()

        command.upgrade(config, "head")
        assert _tablas(motor) == set(Base.metadata.tables)

        # Equivale a `alembic check`: ninguna tabla, columna, índice o restricción de los modelos sin migración. Los
        # tipos no se comparan (MariaDB devuelve `TINYINT(1)` por `Boolean`); su ida y vuelta la cubren los contratos.
        with motor.connect() as conexion:
            contexto = MigrationContext.configure(conexion, opts={"compare_type": False})
            assert compare_metadata(contexto, Base.metadata) == []

        with motor.connect() as conexion:
            precision: dict[str, int] = dict(
                conexion.execute(
                    text(
                        "SELECT COLUMN_NAME, DATETIME_PRECISION FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = :base AND TABLE_NAME = 'trabajos' "
                        "AND COLUMN_NAME IN ('latido', 'creado_en', 'actualizado_en')"
                    ),
                    {"base": BASE_MIGRACIONES},
                ).tuples()
            )
        assert precision == {"latido": 6, "creado_en": 6, "actualizado_en": 6}
    finally:
        motor.dispose()
