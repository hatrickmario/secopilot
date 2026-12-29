"""Pares encabezado y valor de las filas de tabla (EBI-135).

La columna admite nulos: los bloques ya leídos no tienen pares hasta que el documento se vuelva a leer. Bajar los
pierde; el texto literal se queda.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bloques", sa.Column("texto_extraccion", sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")))


def downgrade() -> None:
    op.drop_column("bloques", "texto_extraccion")
