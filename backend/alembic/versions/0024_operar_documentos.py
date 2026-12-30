"""Linaje, reemplazo y retirada de documentos (EBI-84).

El linaje de lo que ya existe es su propio id, así que las huellas de los requisitos no cambian. Todas las columnas
admiten nulos (`sembrado.py` no las nombra): un `linaje_id` nulo vale como el `id`.

Revision ID: 0024
Revises: 0023
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documentos", sa.Column("linaje_id", sa.Uuid(native_uuid=True), nullable=True))
    op.add_column("documentos", sa.Column("reemplaza_a", sa.Uuid(native_uuid=True), nullable=True))
    op.add_column("documentos", sa.Column("reemplazado_por", sa.Uuid(native_uuid=True), nullable=True))
    op.add_column("documentos", sa.Column("retirado_en", mysql.DATETIME(fsp=6), nullable=True))
    op.execute("UPDATE documentos SET linaje_id = id")


def downgrade() -> None:
    for columna in ("retirado_en", "reemplazado_por", "reemplaza_a", "linaje_id"):
        op.drop_column("documentos", columna)
