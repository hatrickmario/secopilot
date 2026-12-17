"""Páginas que el modelo rechazó al extraer un documento (EBI-138, FR-07).

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Las extracciones anteriores eran de todo o nada: ninguna tiene páginas sin extraer.
    op.add_column("extracciones", sa.Column("paginas_sin_extraer", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("extracciones", "paginas_sin_extraer")
