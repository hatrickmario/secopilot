"""Tablas `requisitos` y `extracciones` y su repositorio sobre MariaDB (FR-07, FR-08, ADR-008 §3.4).

Como en `bloques`, la escritura no es de este repositorio: `escribir_extraccion` la llama `AlmacenTrabajosSql.cerrar` con
la sesión que ya comprobó el token de reclamo.
"""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, delete, func, insert, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    EstadoRevision,
    Requisito,
    ResultadoExtraccion,
    TipoRequisito,
)
from secopilot.persistencia.base import Base
from secopilot.persistencia.bloques import TEXTO_LARGO


class ExtraccionFila(Base):
    """Fila de `extracciones`: lo que se sabe de la extracción de un documento. Una por documento."""

    __tablename__ = "extracciones"
    __table_args__ = (Index("ix_extracciones_ambito", "ambito_id"),)

    documento_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), primary_key=True
    )
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    requisitos_descartados: Mapped[int] = mapped_column(Integer)


class RequisitoFila(Base):
    """Fila de `requisitos`. `orden` es la posición en el documento; la huella es única por documento.

    `bloque_id` no es clave foránea: repetir la lectura sustituye los bloques, y qué pasa entonces con los requisitos ya
    revisados lo decide la reextracción (S2-08).
    """

    __tablename__ = "requisitos"
    __table_args__ = (
        UniqueConstraint("documento_id", "huella", name="uq_requisitos_documento_huella"),
        Index("ix_requisitos_ambito", "ambito_id"),
        Index("ix_requisitos_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"))
    orden: Mapped[int] = mapped_column(Integer)
    texto_literal: Mapped[str] = mapped_column(TEXTO_LARGO)
    pagina: Mapped[int] = mapped_column(Integer)
    bloque_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    tipo: Mapped[str] = mapped_column(String(30))
    categoria: Mapped[str] = mapped_column(String(30))
    estado_revision: Mapped[str | None] = mapped_column(String(30))
    huella: Mapped[str] = mapped_column(String(64))
    fragmento_citado: Mapped[str] = mapped_column(TEXTO_LARGO)
    motivo_revision: Mapped[str | None] = mapped_column(TEXTO_LARGO)
    estado_validacion: Mapped[str | None] = mapped_column(String(30))


def a_requisito(fila: RequisitoFila) -> Requisito:
    return Requisito(
        id=fila.id,
        documento_id=fila.documento_id,
        texto_literal=fila.texto_literal,
        pagina=fila.pagina,
        bloque_id=fila.bloque_id,
        tipo=TipoRequisito(fila.tipo),
        categoria=CategoriaRequisito(fila.categoria),
        huella=fila.huella,
        fragmento_citado=fila.fragmento_citado,
        estado_revision=EstadoRevision(fila.estado_revision) if fila.estado_revision is not None else None,
        motivo_revision=fila.motivo_revision,
        estado_validacion=EstadoRevision(fila.estado_validacion) if fila.estado_validacion is not None else None,
    )


def valores_de_requisitos(resultado: ResultadoExtraccion) -> list[dict[str, object]]:
    """Las filas de `requisitos` del resultado, listas para un INSERT múltiple."""
    return [
        {
            "id": r.id,
            "tipo_propietario": resultado.tipo_propietario.value,
            "owner_id": resultado.owner_id,
            "ambito_id": resultado.ambito_id,
            "documento_id": r.documento_id,
            "orden": orden,
            "texto_literal": r.texto_literal,
            "pagina": r.pagina,
            "bloque_id": r.bloque_id,
            "tipo": r.tipo.value,
            "categoria": r.categoria.value,
            "estado_revision": r.estado_revision.value if r.estado_revision is not None else None,
            "huella": r.huella,
            "fragmento_citado": r.fragmento_citado,
            "motivo_revision": r.motivo_revision,
            "estado_validacion": r.estado_validacion.value if r.estado_validacion is not None else None,
        }
        for orden, r in enumerate(resultado.requisitos)
    ]


def escribir_extraccion(sesion: Session, resultado: ResultadoExtraccion) -> None:
    """Sustituye la extracción del documento (requisitos y descartes) dentro de la transacción de `sesion`."""
    sesion.execute(
        delete(RequisitoFila).where(
            RequisitoFila.documento_id == resultado.documento_id, RequisitoFila.owner_id == resultado.owner_id
        )
    )
    sesion.execute(
        delete(ExtraccionFila).where(
            ExtraccionFila.documento_id == resultado.documento_id, ExtraccionFila.owner_id == resultado.owner_id
        )
    )
    sesion.execute(
        insert(ExtraccionFila).values(
            documento_id=resultado.documento_id,
            tipo_propietario=resultado.tipo_propietario.value,
            owner_id=resultado.owner_id,
            ambito_id=resultado.ambito_id,
            requisitos_descartados=resultado.descartados,
        )
    )
    filas = valores_de_requisitos(resultado)
    if filas:
        sesion.execute(insert(RequisitoFila), filas)


def escribir_validacion(
    sesion: Session, requisito_id: UUID, *, owner_id: UUID, estado: EstadoRevision, motivo: str
) -> None:
    """Guarda lo que decidió la validación dentro de la transacción de `sesion`.

    Si una persona ya revisó el requisito, su estado y su motivo no se tocan.
    """
    propio = (RequisitoFila.id == requisito_id, RequisitoFila.owner_id == owner_id)
    sesion.execute(update(RequisitoFila).where(*propio).values(estado_validacion=estado.value))
    sesion.execute(
        update(RequisitoFila)
        .where(*propio, RequisitoFila.estado_revision.is_(None))
        .values(estado_revision=estado.value, motivo_revision=motivo)
    )


class RequisitoRepositorio:
    """`RepositorioRequisitos` (`servicios.puertos`) sobre `requisitos` y `extracciones`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def listar(
        self,
        ambito_id: UUID,
        *,
        owner_id: OwnerId,
        documento_id: UUID | None = None,
        estado_revision: EstadoRevision | None = None,
        limite: int,
        desplazamiento: int = 0,
    ) -> tuple[list[Requisito], int]:
        """Los requisitos de la licitación (de un documento o en un estado, si se pide) y cuántos hay con ese filtro."""
        condiciones = [RequisitoFila.ambito_id == ambito_id, RequisitoFila.owner_id == owner_id]
        if documento_id is not None:
            condiciones.append(RequisitoFila.documento_id == documento_id)
        if estado_revision is not None:
            condiciones.append(RequisitoFila.estado_revision == estado_revision.value)
        consulta = (
            select(RequisitoFila)
            .where(*condiciones)
            .order_by(RequisitoFila.documento_id, RequisitoFila.orden)
            .limit(limite)
            .offset(desplazamiento)
        )
        with self._fabrica() as sesion:
            filas = sesion.execute(consulta).scalars().all()
            total = sesion.execute(select(func.count()).select_from(RequisitoFila).where(*condiciones)).scalar_one()
            return [a_requisito(fila) for fila in filas], int(total)

    def obtener(self, requisito_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> Requisito | None:
        consulta = select(RequisitoFila).where(
            RequisitoFila.id == requisito_id,
            RequisitoFila.ambito_id == ambito_id,
            RequisitoFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_requisito(fila) if fila is not None else None

    def recuento_validacion(
        self, requisito_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId
    ) -> dict[EstadoRevision, int]:
        """Cuántos de esos requisitos dejó la validación por agente en cada estado."""
        if not requisito_ids:
            return {}
        consulta = (
            select(RequisitoFila.estado_validacion, func.count())
            .where(
                RequisitoFila.id.in_(list(requisito_ids)),
                RequisitoFila.ambito_id == ambito_id,
                RequisitoFila.owner_id == owner_id,
            )
            .group_by(RequisitoFila.estado_validacion)
        )
        with self._fabrica() as sesion:
            return {EstadoRevision(estado): int(n) for estado, n in sesion.execute(consulta) if estado is not None}

    def descartados(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, int]:
        """Cuántas propuestas se descartaron en cada documento ya extraído de la licitación, por `documento_id`."""
        consulta = select(ExtraccionFila).where(
            ExtraccionFila.ambito_id == ambito_id, ExtraccionFila.owner_id == owner_id
        )
        with self._fabrica() as sesion:
            return {x.documento_id: x.requisitos_descartados for x in sesion.execute(consulta).scalars()}
