"""Revisión de los requisitos: fragmento citado, motivo y lo que decidió el agente (S1-07, FR-30).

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
    # El valor por defecto solo sirve a las filas que ya existan: la etapa `extraccion` siempre lo escribe.
    op.add_column(
        "requisitos", sa.Column("fragmento_citado", TEXTO_LARGO, nullable=False, server_default=sa.text("''"))
    )
    op.add_column("requisitos", sa.Column("motivo_revision", TEXTO_LARGO, nullable=True))
    op.add_column("requisitos", sa.Column("estado_validacion", sa.String(30), nullable=True))


def downgrade() -> None:
    op.drop_column("requisitos", "estado_validacion")
    op.drop_column("requisitos", "motivo_revision")
    op.drop_column("requisitos", "fragmento_citado")
