"""Registro de ejecuciones y de llamadas al modelo (S1-12b, ADR-008 §3.10 y §3.12).

`ejecuciones` no guarda el resumen por etapa ni la hora de término: se derivan de `trabajos` al leer.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# Igual que `persistencia.trabajos.HORA`: MariaDB redondea `DATETIME` a segundos si no se pide precisión.
HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.create_table(
        "ejecuciones",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("ambito", sa.String(20), nullable=False),
        sa.Column("ambito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("version_ambito", sa.Integer, nullable=False),
        sa.Column("commit", sa.String(64), nullable=False),
        sa.Column("hash_prompts", sa.String(64), nullable=False),
        sa.Column("hash_umbrales", sa.String(64)),
        sa.Column("hash_precios", sa.String(64)),
        sa.Column("precios_fecha", sa.String(10)),
        sa.Column("parametros", sa.Text),
        sa.Column("iniciada_en", HORA, nullable=False),
        sa.UniqueConstraint("ambito", "ambito_id", "version_ambito", name="uq_ejecuciones_ambito_version"),
    )
    op.create_index("ix_ejecuciones_propietario", "ejecuciones", ["tipo_propietario", "owner_id"])
    op.create_table(
        "llamadas_modelo",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column("ejecucion_id", sa.Uuid(native_uuid=True), sa.ForeignKey("ejecuciones.id"), nullable=False),
        sa.Column("trabajo_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("prompt_id", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(64), nullable=False),
        sa.Column("modelo", sa.String(100), nullable=False),
        sa.Column("tokens_entrada", sa.Integer, nullable=False),
        sa.Column("tokens_salida", sa.Integer, nullable=False),
        sa.Column("tokens_cache_lectura", sa.Integer, nullable=False),
        sa.Column("tokens_cache_creacion", sa.Integer, nullable=False),
        sa.Column("coste_usd", sa.Float(53)),
        sa.Column("duracion_s", sa.Float(53), nullable=False),
        sa.Column("reintentos_http", sa.Integer, nullable=False),
        sa.Column("creada_en", HORA, nullable=False),
    )
    op.create_index("ix_llamadas_modelo_ejecucion", "llamadas_modelo", ["ejecucion_id"])


def downgrade() -> None:
    # Sin `drop_index` previo: el índice de `ejecucion_id` cubre la clave foránea (MariaDB 1553). Borrar la tabla lo borra.
    op.drop_table("llamadas_modelo")
    op.drop_index("ix_ejecuciones_propietario", table_name="ejecuciones")
    op.drop_table("ejecuciones")
