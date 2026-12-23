"""Publicación atómica (EBI-141): `licitaciones.version_cambios` y la clave foránea de `vinculos.requisito_id`.

Antes del primer DDL comprueba que no haya vínculos sin requisito: MariaDB no revierte el DDL y la clave foránea
fallaría con la migración a medias. No borra datos. Con `--sql` no hay base que consultar.

El índice se crea antes que la clave foránea (que lo usa) y al bajar se borra después (MariaDB, error 1553).

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

HUERFANOS = "FROM vinculos AS v LEFT JOIN requisitos AS r ON r.id = v.requisito_id WHERE r.id IS NULL"


def _exigir_sin_huerfanos() -> None:
    if op.get_context().as_sql:
        return
    huerfanos = op.get_bind().execute(sa.text(f"SELECT COUNT(*) {HUERFANOS}")).scalar_one()
    if huerfanos:
        raise RuntimeError(
            f"Hay {huerfanos} vinculos cuyo requisito no existe y la clave foranea no se puede crear. No se ha "
            f"cambiado nada. Localizalos con: SELECT v.* {HUERFANOS}; resuelvelos y repite la migracion."
        )


def upgrade() -> None:
    _exigir_sin_huerfanos()
    op.add_column("licitaciones", sa.Column("version_cambios", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_vinculos_requisito", "vinculos", ["requisito_id"])
    op.create_foreign_key(
        "fk_vinculos_requisito", "vinculos", "requisitos", ["requisito_id"], ["id"], ondelete="RESTRICT"
    )


def downgrade() -> None:
    op.drop_constraint("fk_vinculos_requisito", "vinculos", type_="foreignkey")
    op.drop_index("ix_vinculos_requisito", "vinculos")
    op.drop_column("licitaciones", "version_cambios")
