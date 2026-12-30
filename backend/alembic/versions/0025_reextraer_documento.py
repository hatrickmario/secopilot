"""Revisión de un documento para reextraer sus requisitos (EBI-156).

La revisión entra en la huella de los trabajos solo desde la 2, así que las huellas que ya existen no cambian.
`extracciones.revision` es la de la última extracción escrita: contra ella se sabe qué propuestas siguen. Todas las
columnas llevan valor por defecto (`sembrado.py` no las nombra).

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNAS = (
    ("documentos", "revision"),
    ("trabajos", "revision_unidad"),
    ("requisitos", "revision_extraccion"),
    ("extracciones", "revision"),
)


def upgrade() -> None:
    for tabla, columna in COLUMNAS:
        op.add_column(tabla, sa.Column(columna, sa.Integer(), server_default="1", nullable=False))


def downgrade() -> None:
    for tabla, columna in reversed(COLUMNAS):
        op.drop_column(tabla, columna)
