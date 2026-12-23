"""Calidad de lectura (EBI-155): la calidad de cada página en `lecturas` y la marca en `requisitos`.

Las lecturas anteriores quedan sin calidad (nulo) y sus requisitos, sin la marca (S2-plan §4.11).

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lecturas", sa.Column("calidades", sa.JSON(), nullable=True))
    op.add_column(
        "requisitos", sa.Column("lectura_deficiente", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("requisitos", "lectura_deficiente")
    op.drop_column("lecturas", "calidades")
