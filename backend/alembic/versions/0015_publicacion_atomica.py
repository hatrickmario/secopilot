"""Publicación atómica (EBI-141): `licitaciones.version_cambios` y la clave foránea de `vinculos.requisito_id`.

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


def upgrade() -> None:
    op.add_column("licitaciones", sa.Column("version_cambios", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_vinculos_requisito", "vinculos", ["requisito_id"])
    op.create_foreign_key(
        "fk_vinculos_requisito", "vinculos", "requisitos", ["requisito_id"], ["id"], ondelete="RESTRICT"
    )


def downgrade() -> None:
    op.drop_constraint("fk_vinculos_requisito", "vinculos", type_="foreignkey")
    op.drop_index("ix_vinculos_requisito", "vinculos")
    op.drop_column("licitaciones", "version_cambios")
