"""Corregir la ficha (EBI-81): los valores del usuario de la fecha de cierre y del presupuesto oficial.

Las columnas admiten nulo (sin corrección) y las que ya había quedan como valor de la fuente.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

_HORA = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mariadb")


def upgrade() -> None:
    op.add_column("licitaciones", sa.Column("fecha_cierre_usuario", _HORA, nullable=True))
    op.add_column("licitaciones", sa.Column("fecha_cierre_usuario_desfase_min", sa.SmallInteger(), nullable=True))
    op.add_column("licitaciones", sa.Column("presupuesto_usuario", sa.Numeric(24, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("licitaciones", "presupuesto_usuario")
    op.drop_column("licitaciones", "fecha_cierre_usuario_desfase_min")
    op.drop_column("licitaciones", "fecha_cierre_usuario")
