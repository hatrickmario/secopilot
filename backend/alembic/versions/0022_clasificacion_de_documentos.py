"""Rol, versión, categorías y vigencia de un documento de licitación (EBI-78).

Todas admiten nulos: los documentos que ya existían quedan sin clasificar y no se reescriben.

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TEXTOS = ("rol_sistema", "rol_usuario", "version_sistema", "version_usuario", "vigencia_usuario")
_LISTAS = ("categorias_sistema", "categorias_usuario")


def upgrade() -> None:
    for nombre in _TEXTOS:
        op.add_column("documentos", sa.Column(nombre, sa.String(20), nullable=True))
    for nombre in _LISTAS:
        op.add_column("documentos", sa.Column(nombre, sa.JSON(), nullable=True))


def downgrade() -> None:
    for nombre in (*_LISTAS, *_TEXTOS):
        op.drop_column("documentos", nombre)
