"""Cuentas y sesiones (S1-02, ADR-008 §3.8).

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cuentas",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        # `utf8mb4_bin`: el usuario distingue mayúsculas y se compara byte a byte.
        sa.Column("usuario", sa.String(100, collation="utf8mb4_bin"), nullable=False, unique=True),
        sa.Column("clave_hash", sa.String(255), nullable=False),
        sa.Column("perfil", sa.String(20), nullable=False),
        sa.Column("empresa_id", sa.Uuid(native_uuid=True), unique=True),
        sa.Column("activa", sa.Boolean, nullable=False),
        sa.CheckConstraint(
            "(perfil = 'empresa' AND empresa_id IS NOT NULL) OR (perfil = 'administracion' AND empresa_id IS NULL)",
            name="ck_cuentas_perfil_empresa",
        ),
    )
    op.create_table(
        "sesiones",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("cuenta_id", sa.Uuid(native_uuid=True), sa.ForeignKey("cuentas.id"), nullable=False),
        sa.Column("creada_en", sa.DateTime, nullable=False),
        sa.Column("ultimo_uso_en", sa.DateTime, nullable=False),
        sa.Column("expira_en", sa.DateTime, nullable=False),
        sa.Column("cerrada_en", sa.DateTime),
    )
    op.create_index("ix_sesiones_cuenta_id", "sesiones", ["cuenta_id"])


def downgrade() -> None:
    op.drop_index("ix_sesiones_cuenta_id", table_name="sesiones")
    op.drop_table("sesiones")
    op.drop_table("cuentas")
