"""Descomprimir ZIP (EBI-46): columnas del contenedor en `documentos`, nombres largos y los rechazos de cada ZIP.

Las columnas nuevas admiten nulo o llevan valor por defecto (S2-plan §4.11): las filas que hay son archivos sueltos.
Bajar borra lo que la versión anterior no sabe guardar: los ZIP, sus archivos y los trabajos de unos y otros.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

_DE_ZIP = "tipo_contenido = 'zip' OR origen_zip_id IS NOT NULL"


def upgrade() -> None:
    # La tabla `documentos` es también la del repositorio de la empresa.
    op.alter_column(
        "documentos", "nombre", existing_type=sa.String(255), type_=sa.String(1000), existing_nullable=False
    )
    op.add_column("documentos", sa.Column("tipo_contenido", sa.String(10), nullable=False, server_default="archivo"))
    op.add_column("documentos", sa.Column("origen_zip_id", sa.Uuid(native_uuid=True), nullable=True))
    op.add_column("documentos", sa.Column("ruta_interna", sa.String(1000), nullable=True))
    op.create_table(
        "rechazos_zip",
        sa.Column("id", sa.Uuid(native_uuid=True), primary_key=True),
        sa.Column(
            "documento_id",
            sa.Uuid(native_uuid=True),
            sa.ForeignKey("documentos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tipo_propietario", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("ambito_id", sa.Uuid(native_uuid=True), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("ruta_interna", sa.String(1000), nullable=False),
        sa.Column("causa", sa.String(40), nullable=False),
        sa.Column("existente_id", sa.Uuid(native_uuid=True), nullable=True),
    )
    op.create_index("ix_rechazos_zip_documento", "rechazos_zip", ["documento_id"])
    op.create_index("ix_rechazos_zip_ambito", "rechazos_zip", ["tipo_propietario", "owner_id", "ambito_id"])


def downgrade() -> None:
    op.drop_table("rechazos_zip")
    op.execute(f"DELETE FROM trabajos WHERE unidad_id IN (SELECT id FROM documentos WHERE {_DE_ZIP})")  # noqa: S608
    op.execute(f"DELETE FROM documentos WHERE {_DE_ZIP}")  # noqa: S608
    op.drop_column("documentos", "ruta_interna")
    op.drop_column("documentos", "origen_zip_id")
    op.drop_column("documentos", "tipo_contenido")
    op.alter_column(
        "documentos", "nombre", existing_type=sa.String(1000), type_=sa.String(255), existing_nullable=False
    )
