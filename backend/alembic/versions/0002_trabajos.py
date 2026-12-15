"""Cola de trabajos (S1-12a, ADR-008 §3.7).

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# MariaDB redondea `DATETIME` a segundos si no se pide precisión; el reclamo ordena por `creado_en` y el latido se
# compara al microsegundo. Igual que `persistencia.trabajos.HORA`.
HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.create_table(
        "trabajos",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("ambito", sa.String(20), nullable=False),
        sa.Column("ambito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("version_ambito", sa.Integer, nullable=False),
        sa.Column("etapa", sa.String(20), nullable=False),
        sa.Column("unidad_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("version_prompt", sa.String(64), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("intentos", sa.Integer, nullable=False),
        sa.Column("token_reclamo", sa.Uuid(native_uuid=True)),
        sa.Column("latido", HORA),
        sa.Column("huella_trabajo", sa.String(64), nullable=False, unique=True),
        sa.Column("causa_fallo", sa.String(255)),
        sa.Column("traceparent", sa.String(64)),
        sa.Column("creado_en", HORA, nullable=False),
        sa.Column("actualizado_en", HORA, nullable=False),
    )
    op.create_index("ix_trabajos_estado_creado_en", "trabajos", ["estado", "creado_en"])
    op.create_index("ix_trabajos_ambito", "trabajos", ["ambito", "ambito_id"])
    op.create_index("ix_trabajos_propietario", "trabajos", ["tipo_propietario", "owner_id"])


def downgrade() -> None:
    op.drop_index("ix_trabajos_propietario", table_name="trabajos")
    op.drop_index("ix_trabajos_ambito", table_name="trabajos")
    op.drop_index("ix_trabajos_estado_creado_en", table_name="trabajos")
    op.drop_table("trabajos")
