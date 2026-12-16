"""Fragmentos que dejó la indexación de cada documento leído (S1-09b, FR-11).

La columna es de `lecturas` (una fila por documento): nula hasta que `indexacion` cierra; volver a leer el documento la
deja otra vez nula.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lecturas", sa.Column("fragmentos", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("lecturas", "fragmentos")
