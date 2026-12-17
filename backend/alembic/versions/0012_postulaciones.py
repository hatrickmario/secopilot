"""Postulaciones de las empresas y sus evidencias por requisito (S1-10, FR-01, FR-27 y FR-31).

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.create_table(
        "postulaciones",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("licitacion_id", sa.Uuid(native_uuid=True), sa.ForeignKey("licitaciones.id"), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("creada_en", HORA, nullable=False),
        sa.UniqueConstraint("owner_id", "licitacion_id", name="uq_postulaciones_empresa_licitacion"),
    )
    op.create_index("ix_postulaciones_propietario", "postulaciones", ["tipo_propietario", "owner_id"])
    op.create_index("ix_postulaciones_licitacion", "postulaciones", ["licitacion_id"])
    op.create_table(
        "vinculos",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column(
            "postulacion_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("postulaciones.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("requisito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("documento_id", sa.Uuid(native_uuid=True), sa.ForeignKey("documentos.id"), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("creado_en", HORA, nullable=False),
        sa.UniqueConstraint(
            "postulacion_id", "requisito_id", "documento_id", name="uq_vinculos_postulacion_requisito_documento"
        ),
    )
    op.create_index("ix_vinculos_propietario", "vinculos", ["tipo_propietario", "owner_id"])
    op.create_index("ix_vinculos_documento", "vinculos", ["documento_id"])


def downgrade() -> None:
    # Borrar cada tabla borra sus índices: sueltos, los que sirven a una clave foránea no se pueden quitar (MariaDB 1553).
    op.drop_table("vinculos")
    op.drop_table("postulaciones")
