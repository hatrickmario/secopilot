"""Tabla `documentos` y su repositorio sobre MariaDB (FR-02, ADR-008 §3.4).

La huella SHA-256 es única por licitación: adjuntar dos veces el mismo contenido es un duplicado, con cualquier nombre.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, String, UniqueConstraint, Uuid, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Documento, DocumentoExistente
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import Base
from secopilot.persistencia.trabajos import HORA


class DocumentoFila(Base):
    """Fila de `documentos`. `(licitacion_id, huella_sha256)` es único."""

    __tablename__ = "documentos"
    __table_args__ = (
        UniqueConstraint("licitacion_id", "huella_sha256", name="uq_documentos_licitacion_huella"),
        Index("ix_documentos_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    licitacion_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("licitaciones.id"))
    nombre: Mapped[str] = mapped_column(String(255))
    huella_sha256: Mapped[str] = mapped_column(String(64))
    tamano_bytes: Mapped[int] = mapped_column(BigInteger)
    creado_en: Mapped[datetime] = mapped_column(HORA)


def a_documento(fila: DocumentoFila) -> Documento:
    return Documento(
        id=fila.id,
        licitacion_id=fila.licitacion_id,
        nombre=fila.nombre,
        huella_sha256=fila.huella_sha256,
        tamano_bytes=fila.tamano_bytes,
        creado_en=en_utc(fila.creado_en),
    )


def a_fila(documento: Documento, owner_id: OwnerId) -> DocumentoFila:
    tipo = TipoPropietario.administracion if owner_id == OWNER_ADMINISTRACION else TipoPropietario.empresa
    return DocumentoFila(
        id=documento.id,
        tipo_propietario=tipo.value,
        owner_id=owner_id,
        licitacion_id=documento.licitacion_id,
        nombre=documento.nombre,
        huella_sha256=documento.huella_sha256,
        tamano_bytes=documento.tamano_bytes,
        creado_en=en_utc(documento.creado_en).replace(tzinfo=None),
    )


class DocumentoRepositorio:
    """`RepositorioDocumentos` (`servicios.puertos`) sobre la tabla `documentos`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def crear(self, documento: Documento, *, owner_id: OwnerId) -> None:
        """Guarda el documento; `DocumentoExistente` si la licitación ya tiene esa huella."""
        try:
            with self._fabrica.begin() as sesion:
                sesion.add(a_fila(documento, owner_id))
        except IntegrityError:
            raise DocumentoExistente(documento.huella_sha256) from None

    def obtener(self, documento_id: UUID, *, licitacion_id: UUID, owner_id: OwnerId) -> Documento | None:
        """El documento de esa licitación y ese propietario, o `None`."""
        consulta = select(DocumentoFila).where(
            DocumentoFila.id == documento_id,
            DocumentoFila.licitacion_id == licitacion_id,
            DocumentoFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_documento(fila) if fila is not None else None

    def listar(self, licitacion_id: UUID, *, owner_id: OwnerId) -> list[Documento]:
        """Los documentos de la licitación de ese propietario, por orden de creación."""
        consulta = (
            select(DocumentoFila)
            .where(DocumentoFila.licitacion_id == licitacion_id, DocumentoFila.owner_id == owner_id)
            .order_by(DocumentoFila.creado_en, DocumentoFila.id)
        )
        with self._fabrica() as sesion:
            return [a_documento(fila) for fila in sesion.execute(consulta).scalars()]
