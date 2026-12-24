"""Leer DOCX, XLSX y HTML (EBI-47): localizador y sección de cada bloque, caja opcional y formato del documento.

Las filas que hay son de PDF o de ZIP (S2-plan §4.11). Bajar borra lo que la versión anterior no sabe leer: los
documentos de los formatos nuevos, sus trabajos y las evidencias que apuntan a ellos.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

_CAJAS = ("caja_x0", "caja_top", "caja_x1", "caja_bottom")
_NUEVOS = "formato IN ('docx', 'xlsx', 'html')"
_DOCUMENTOS = f"SELECT id FROM documentos WHERE {_NUEVOS}"  # noqa: S608
_REQUISITOS = f"SELECT id FROM requisitos WHERE documento_id IN ({_DOCUMENTOS})"  # noqa: S608


def upgrade() -> None:
    op.add_column("documentos", sa.Column("formato", sa.String(10), nullable=False, server_default="pdf"))
    op.execute("UPDATE documentos SET formato = 'zip' WHERE tipo_contenido = 'zip'")
    for columna in _CAJAS:
        op.alter_column("bloques", columna, existing_type=sa.Double(), nullable=True)
    op.add_column("bloques", sa.Column("localizador", sa.String(255), nullable=False, server_default=""))
    op.add_column("bloques", sa.Column("seccion", sa.Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")))
    op.execute("UPDATE bloques SET localizador = concat('p. ', pagina)")
    op.add_column("requisitos", sa.Column("localizador", sa.String(255), nullable=False, server_default=""))
    op.execute("UPDATE requisitos SET localizador = concat('p. ', pagina)")


def downgrade() -> None:
    # Primero los datos y después el DDL, que MariaDB confirma solo. `vinculos` y `vinculos_fijados` no tienen cascada;
    # el resto cae con su documento. Sin esos documentos, ningún bloque queda sin caja.
    op.execute(f"DELETE FROM vinculos_fijados WHERE documento_id IN ({_DOCUMENTOS})")  # noqa: S608
    op.execute(f"DELETE FROM vinculos WHERE documento_id IN ({_DOCUMENTOS}) OR requisito_id IN ({_REQUISITOS})")  # noqa: S608
    op.execute(f"DELETE FROM trabajos WHERE unidad_id IN ({_DOCUMENTOS}) OR unidad_id IN ({_REQUISITOS})")  # noqa: S608
    op.execute(f"DELETE FROM documentos WHERE {_NUEVOS}")  # noqa: S608
    op.drop_column("requisitos", "localizador")
    op.drop_column("bloques", "seccion")
    op.drop_column("bloques", "localizador")
    for columna in _CAJAS:
        op.alter_column("bloques", columna, existing_type=sa.Double(), nullable=False)
    op.drop_column("documentos", "formato")
