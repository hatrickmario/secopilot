"""Resultados de una postulación confirmada y sus evidencias fijadas (S1-11a, FR-14 y FR-32).

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TEXTO_LARGO = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")


def upgrade() -> None:
    op.create_table(
        "resultados",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column(
            "postulacion_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("postulaciones.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_analisis", sa.Integer(), nullable=False),
        sa.Column("requisito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("huella_requisito", sa.String(64), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=True),
        sa.Column("origen", sa.String(20), nullable=True),
        sa.Column("motivo", sa.String(255), nullable=True),
        sa.Column("explicacion", TEXTO_LARGO, nullable=True),
        sa.Column("cita_evidencia", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("confianza", sa.Double(), nullable=True),
        sa.Column("subcondiciones", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "postulacion_id", "version_analisis", "requisito_id", name="uq_resultados_postulacion_version_requisito"
        ),
    )
    op.create_index("ix_resultados_propietario", "resultados", ["tipo_propietario", "owner_id"])
    op.create_table(
        "vinculos_fijados",
        sa.Column(
            "resultado_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("resultados.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("documento_id", sa.Uuid(native_uuid=True), sa.ForeignKey("documentos.id"), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.create_index("ix_vinculos_fijados_propietario", "vinculos_fijados", ["tipo_propietario", "owner_id"])
    op.create_index("ix_vinculos_fijados_documento", "vinculos_fijados", ["documento_id"])


def downgrade() -> None:
    # Borrar cada tabla borra sus índices: sueltos, los que sirven a una clave foránea no se pueden quitar (MariaDB 1553).
    op.drop_table("vinculos_fijados")
    op.drop_table("resultados")
