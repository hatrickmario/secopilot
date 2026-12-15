"""Licitaciones creadas desde SECOP II (S1-03, FR-01 y FR-28).

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "licitaciones",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("nombre", sa.Text),
        sa.Column("descripcion", sa.Text),
        sa.Column("referencia", sa.Text),
        sa.Column("entidad", sa.String(255)),
        sa.Column("fase", sa.String(100)),
        sa.Column("fecha_cierre", sa.DateTime),
        sa.Column("presupuesto_oficial", sa.Numeric(24, 2)),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("creada_en", sa.DateTime, nullable=False),
        sa.Column("publicada_en", sa.DateTime),
    )
    op.create_index("ix_licitaciones_propietario", "licitaciones", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    op.drop_index("ix_licitaciones_propietario", table_name="licitaciones")
    op.drop_table("licitaciones")
