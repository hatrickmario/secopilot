"""OCR en segundo plano (EBI-48): caché por página, avance por documento y tiempos en `lecturas`.

Las columnas nuevas admiten nulos: las lecturas que hay no usaron OCR. Bajar pierde la caché, el avance y los tiempos;
los bloques leídos por OCR se quedan, porque la versión anterior sabe leerlos.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

_COLUMNAS = (("ocr_segundos", sa.Double()), ("ocr_paginas", sa.Integer()), ("ocr_paralelo", sa.Integer()))


def upgrade() -> None:
    op.create_table(
        "ocr_paginas",
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("huella_sha256", sa.String(64), nullable=False),
        sa.Column("pagina", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("version_motor", sa.String(64), nullable=False),
        sa.Column("resultado", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("owner_id", "huella_sha256", "pagina", "version_motor"),
    )
    op.create_table(
        "progreso_ocr",
        sa.Column("documento_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("hechas", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["documento_id"], ["documentos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("documento_id"),
    )
    for nombre, tipo in _COLUMNAS:
        op.add_column("lecturas", sa.Column(nombre, tipo))


def downgrade() -> None:
    for nombre, _ in _COLUMNAS:
        op.drop_column("lecturas", nombre)
    op.drop_table("progreso_ocr")
    op.drop_table("ocr_paginas")
