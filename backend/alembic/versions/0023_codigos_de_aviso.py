"""Los avisos hallados al leer cada documento (EBI-79).

Admite nulos: los documentos ya leídos no tienen códigos hasta releerse.

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documentos", sa.Column("codigos_aviso", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("documentos", "codigos_aviso")
