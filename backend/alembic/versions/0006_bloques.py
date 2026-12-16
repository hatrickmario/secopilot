"""Bloques de texto de los documentos leídos y resumen de cada lectura (S1-05, FR-05).

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# `TEXT` de MariaDB admite 64 KB; una fila de tabla ancha puede pasarse.
TEXTO_LARGO = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")


def upgrade() -> None:
    op.create_table(
        "lecturas",
        sa.Column(
            "documento_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("licitacion_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("paginas", sa.Integer, nullable=False),
        sa.Column("paginas_requieren_ocr", sa.JSON, nullable=False),
    )
    op.create_index("ix_lecturas_licitacion", "lecturas", ["licitacion_id"])
    op.create_table(
        "bloques",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column(
            "documento_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("licitacion_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("pagina", sa.Integer, nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("texto", TEXTO_LARGO, nullable=False),
        sa.Column("caja_x0", sa.Double, nullable=False),
        sa.Column("caja_top", sa.Double, nullable=False),
        sa.Column("caja_x1", sa.Double, nullable=False),
        sa.Column("caja_bottom", sa.Double, nullable=False),
        # También sirve de índice de la clave foránea `documento_id`.
        sa.UniqueConstraint("documento_id", "pagina", "orden", name="uq_bloques_documento_pagina_orden"),
    )
    op.create_index("ix_bloques_propietario", "bloques", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    # Sin `drop_index` de la unicidad: la necesita la clave foránea (MariaDB 1553). Borrar la tabla la borra.
    op.drop_index("ix_bloques_propietario", table_name="bloques")
    op.drop_table("bloques")
    op.drop_index("ix_lecturas_licitacion", table_name="lecturas")
    op.drop_table("lecturas")
