"""Documentos del repositorio de una empresa: `licitacion_id` nulo y huella única por ámbito (S1-09a, FR-03).

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

UUID = sa.Uuid(native_uuid=True)


def upgrade() -> None:
    # La clave foránea de `licitacion_id` usaba el índice de la unicidad: se le da uno propio antes de quitarla.
    op.create_index("ix_documentos_licitacion", "documentos", ["licitacion_id"])
    op.drop_constraint("uq_documentos_licitacion_huella", "documentos", type_="unique")
    op.alter_column("documentos", "licitacion_id", existing_type=UUID, nullable=True)
    # El ámbito es la licitación o, si no hay, la empresa: MariaDB no indexa expresiones, por eso la columna generada.
    op.add_column(
        "documentos",
        sa.Column("ambito_id", UUID, sa.Computed("coalesce(licitacion_id, owner_id)", persisted=True), nullable=True),
    )
    op.create_unique_constraint(
        "uq_documentos_ambito_huella", "documentos", ["tipo_propietario", "ambito_id", "huella_sha256"]
    )


def downgrade() -> None:
    # Los documentos de empresa no caben en la tabla anterior: se borran (sus bloques y lecturas, en cascada) y
    # también los trabajos del ámbito `repositorio`, que apuntan a ellos sin FK.
    op.execute("DELETE FROM trabajos WHERE ambito = 'repositorio'")
    op.execute("DELETE FROM documentos WHERE licitacion_id IS NULL")
    op.drop_constraint("uq_documentos_ambito_huella", "documentos", type_="unique")
    op.drop_column("documentos", "ambito_id")
    op.alter_column("documentos", "licitacion_id", existing_type=UUID, nullable=False)
    op.create_unique_constraint("uq_documentos_licitacion_huella", "documentos", ["licitacion_id", "huella_sha256"])
    op.drop_index("ix_documentos_licitacion", table_name="documentos")
