"""Documentos adjuntos a una licitación y versión de su extracción (S1-04, FR-02).

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# Igual que `persistencia.trabajos.HORA`: MariaDB redondea `DATETIME` a segundos si no se pide precisión.
HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.add_column("licitaciones", sa.Column("version_extraccion", sa.Integer, nullable=False, server_default="1"))
    op.create_table(
        "documentos",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("licitacion_id", sa.Uuid(native_uuid=True), sa.ForeignKey("licitaciones.id"), nullable=False),
        sa.Column("nombre", sa.String(255), nullable=False),
        sa.Column("huella_sha256", sa.String(64), nullable=False),
        sa.Column("tamano_bytes", sa.BigInteger, nullable=False),
        sa.Column("creado_en", HORA, nullable=False),
        # También sirve de índice de la clave foránea `licitacion_id`.
        sa.UniqueConstraint("licitacion_id", "huella_sha256", name="uq_documentos_licitacion_huella"),
    )
    op.create_index("ix_documentos_propietario", "documentos", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    # Sin `drop_index` de la unicidad: la necesita la clave foránea (MariaDB 1553). Borrar la tabla la borra.
    op.drop_index("ix_documentos_propietario", table_name="documentos")
    op.drop_table("documentos")
    op.drop_column("licitaciones", "version_extraccion")
