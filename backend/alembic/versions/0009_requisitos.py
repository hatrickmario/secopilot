"""Requisitos extraídos de los documentos y resumen de cada extracción (S1-06, FR-07 y FR-08).

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TEXTO_LARGO = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")


def upgrade() -> None:
    op.create_table(
        "extracciones",
        sa.Column(
            "documento_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("ambito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("requisitos_descartados", sa.Integer, nullable=False),
    )
    op.create_index("ix_extracciones_ambito", "extracciones", ["ambito_id"])
    op.create_table(
        "requisitos",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("ambito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column(
            "documento_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("texto_literal", TEXTO_LARGO, nullable=False),
        sa.Column("pagina", sa.Integer, nullable=False),
        sa.Column("bloque_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(30), nullable=False),
        sa.Column("categoria", sa.String(30), nullable=False),
        sa.Column("estado_revision", sa.String(30), nullable=True),
        sa.Column("huella", sa.String(64), nullable=False),
        # También sirve de índice de la clave foránea `documento_id`.
        sa.UniqueConstraint("documento_id", "huella", name="uq_requisitos_documento_huella"),
    )
    op.create_index("ix_requisitos_ambito", "requisitos", ["ambito_id"])
    op.create_index("ix_requisitos_propietario", "requisitos", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    # Sin `drop_index` de la unicidad: la necesita la clave foránea (MariaDB 1553). Borrar la tabla la borra.
    op.drop_index("ix_requisitos_propietario", table_name="requisitos")
    op.drop_index("ix_requisitos_ambito", table_name="requisitos")
    op.drop_table("requisitos")
    op.drop_index("ix_extracciones_ambito", table_name="extracciones")
    op.drop_table("extracciones")
