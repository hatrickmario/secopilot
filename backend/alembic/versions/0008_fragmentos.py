"""Fragmentos que dejó la indexación de cada documento leído (S1-09b, FR-11).

La columna es de `lecturas` (una fila por documento): nula hasta que `indexacion` cierra; volver a leer el documento la
deja otra vez nula.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lecturas", sa.Column("fragmentos", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("lecturas", "fragmentos")
