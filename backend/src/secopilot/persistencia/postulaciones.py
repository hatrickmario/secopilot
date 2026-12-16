"""Tablas `postulaciones` y `vinculos` y su repositorio sobre MariaDB (ADR-008 §3.4)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, select
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.postulaciones import EstadoPostulacion, Postulacion, PostulacionExistente, Vinculo
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import HORA, Base

POSTULACION_UNICA = "uq_postulaciones_empresa_licitacion"


class PostulacionFila(Base):
    """Fila de `postulaciones`. Una por empresa (`owner_id`) y licitación."""

    __tablename__ = "postulaciones"
    __table_args__ = (
        UniqueConstraint("owner_id", "licitacion_id", name=POSTULACION_UNICA),
        Index("ix_postulaciones_propietario", "tipo_propietario", "owner_id"),
        Index("ix_postulaciones_licitacion", "licitacion_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    licitacion_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("licitaciones.id"))
    estado: Mapped[str] = mapped_column(String(20))
    creada_en: Mapped[datetime] = mapped_column(HORA)


class VinculoFila(Base):
    """Fila de `vinculos`: un documento de la empresa como evidencia de un requisito de la licitación.

    `requisito_id` no es clave foránea: el requisito es de administración y el servicio comprueba que es de la
    licitación. `orden` es la posición dentro de la petición que lo vinculó.
    """

    __tablename__ = "vinculos"
    __table_args__ = (
        UniqueConstraint(
            "postulacion_id", "requisito_id", "documento_id", name="uq_vinculos_postulacion_requisito_documento"
        ),
        Index("ix_vinculos_propietario", "tipo_propietario", "owner_id"),
        Index("ix_vinculos_documento", "documento_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    postulacion_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("postulaciones.id", ondelete="CASCADE")
    )
    requisito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id"))
    orden: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(HORA)


def a_postulacion(fila: PostulacionFila) -> Postulacion:
    return Postulacion(
        id=fila.id,
        licitacion_id=fila.licitacion_id,
        estado=EstadoPostulacion(fila.estado),
        creada_en=en_utc(fila.creada_en),
    )


def a_fila_postulacion(postulacion: Postulacion, owner_id: OwnerId) -> PostulacionFila:
    return PostulacionFila(
        id=postulacion.id,
        tipo_propietario=TipoPropietario.empresa.value,
        owner_id=owner_id,
        licitacion_id=postulacion.licitacion_id,
        estado=postulacion.estado.value,
        creada_en=en_utc(postulacion.creada_en).replace(tzinfo=None),
    )


class PostulacionRepositorio:
    """`RepositorioPostulaciones` (`servicios.puertos`) sobre MariaDB. Todo filtra por la empresa."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def crear(self, postulacion: Postulacion, *, owner_id: OwnerId) -> None:
        """Guarda la postulación; `PostulacionExistente` si la empresa ya tiene una a esa licitación."""
        try:
            with self._fabrica.begin() as sesion:
                sesion.add(a_fila_postulacion(postulacion, owner_id))
        except IntegrityError as error:
            if POSTULACION_UNICA not in str(error.orig):
                raise
            raise PostulacionExistente(postulacion.licitacion_id) from None

    def obtener(self, postulacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        """La postulación de esa empresa, o `None`."""
        return self._una(PostulacionFila.id == postulacion_id, owner_id)

    def obtener_por_licitacion(self, licitacion_id: UUID, *, owner_id: OwnerId) -> Postulacion | None:
        """La postulación de esa empresa a esa licitación, o `None`."""
        return self._una(PostulacionFila.licitacion_id == licitacion_id, owner_id)

    def listar(self, *, owner_id: OwnerId) -> list[Postulacion]:
        """Las postulaciones de la empresa por orden de creación."""
        consulta = (
            select(PostulacionFila)
            .where(PostulacionFila.owner_id == owner_id)
            .order_by(PostulacionFila.creada_en, PostulacionFila.id)
        )
        with self._fabrica() as sesion:
            return [a_postulacion(fila) for fila in sesion.execute(consulta).scalars()]

    def vinculos(self, postulacion_id: UUID, *, owner_id: OwnerId) -> list[Vinculo]:
        """Las evidencias de la postulación, en el orden en que se vincularon."""
        consulta = (
            select(VinculoFila)
            .where(VinculoFila.postulacion_id == postulacion_id, VinculoFila.owner_id == owner_id)
            .order_by(VinculoFila.creado_en, VinculoFila.orden, VinculoFila.id)
        )
        with self._fabrica() as sesion:
            return [Vinculo(fila.requisito_id, fila.documento_id) for fila in sesion.execute(consulta).scalars()]

    def vincular(
        self,
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        *,
        owner_id: OwnerId,
        creado_en: datetime,
    ) -> None:
        """Añade todas las evidencias o ninguna; las que ya estaban no cambian, tampoco si otra petición las añade a la vez."""
        valores = [
            {
                "id": uuid4(),
                "tipo_propietario": TipoPropietario.empresa.value,
                "owner_id": owner_id,
                "postulacion_id": postulacion_id,
                "requisito_id": requisito_id,
                "documento_id": documento_id,
                "orden": orden,
                "creado_en": en_utc(creado_en).replace(tzinfo=None),
            }
            for orden, documento_id in enumerate(documento_ids)
        ]
        if not valores:
            return
        tabla = Base.metadata.tables[VinculoFila.__tablename__]
        with self._fabrica.begin() as sesion:
            sesion.execute(mysql.insert(tabla).values(valores).on_duplicate_key_update(id=tabla.c.id))

    def _una(self, condicion: Any, owner_id: OwnerId) -> Postulacion | None:
        with self._fabrica() as sesion:
            fila = (
                sesion.execute(select(PostulacionFila).where(condicion, PostulacionFila.owner_id == owner_id))
                .scalars()
                .first()
            )
            return a_postulacion(fila) if fila is not None else None
