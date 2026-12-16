"""Decisiones de administración sobre los requisitos de una licitación (S1-08, FR-09 y FR-20).

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TEXTO_LARGO = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")
HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.create_table(
        "decisiones_requisito",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column(
            "licitacion_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("licitaciones.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("huella", sa.String(64), nullable=False),
        sa.Column("estado", sa.String(30), nullable=False),
        sa.Column("motivo_descarte", TEXTO_LARGO, nullable=True),
        sa.Column("decidido_por", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("decidido_en", HORA, nullable=False),
        # También sirve de índice de la clave foránea `licitacion_id`.
        sa.UniqueConstraint("licitacion_id", "huella", name="uq_decisiones_requisito_licitacion_huella"),
    )
    op.create_index("ix_decisiones_requisito_propietario", "decisiones_requisito", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    # Sin `drop_index` de la unicidad: la necesita la clave foránea (MariaDB 1553). Borrar la tabla la borra.
    op.drop_index("ix_decisiones_requisito_propietario", table_name="decisiones_requisito")
    op.drop_table("decisiones_requisito")
