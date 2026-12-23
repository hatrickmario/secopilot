"""Tablas `postulaciones` y `vinculos` y su repositorio sobre MariaDB (ADR-008 §3.4)."""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, delete, func, insert, select
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.cumplimiento import RequisitoFijado, ResultadoAnalisis
from secopilot.dominio.licitaciones import en_utc
from secopilot.dominio.postulaciones import (
    EstadoPostulacion,
    EvidenciasCambiadas,
    Postulacion,
    PostulacionEnviada,
    PostulacionExistente,
    Vinculo,
)
from secopilot.dominio.trabajos import NuevoTrabajo, TipoPropietario, hora_utc_sin_zona
from secopilot.persistencia.base import HORA, Base
from secopilot.persistencia.resultados import ResultadoFila, VinculoFijadoFila, a_resultado
from secopilot.persistencia.trabajos import insertar_trabajo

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

    `requisito_id` es clave foránea `ON DELETE RESTRICT`: un requisito vinculado no se puede borrar (EBI-141). El
    servicio comprueba que es de la licitación. `orden` es la posición dentro de la petición que lo vinculó y
    `creado_en`, su hora; un `PUT` reescribe los dos en toda la lista que guarda.
    """

    __tablename__ = "vinculos"
    __table_args__ = (
        UniqueConstraint(
            "postulacion_id", "requisito_id", "documento_id", name="uq_vinculos_postulacion_requisito_documento"
        ),
        Index("ix_vinculos_propietario", "tipo_propietario", "owner_id"),
        Index("ix_vinculos_documento", "documento_id"),
        Index("ix_vinculos_requisito", "requisito_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    postulacion_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("postulaciones.id", ondelete="CASCADE")
    )
    requisito_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("requisitos.id", name="fk_vinculos_requisito", ondelete="RESTRICT")
    )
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
        with self._fabrica() as sesion:
            return self._vinculos(sesion, postulacion_id, owner_id)

    @staticmethod
    def _vinculos(sesion: Session, postulacion_id: UUID, owner_id: OwnerId) -> list[Vinculo]:
        consulta = (
            select(VinculoFila)
            .where(VinculoFila.postulacion_id == postulacion_id, VinculoFila.owner_id == owner_id)
            .order_by(VinculoFila.creado_en, VinculoFila.orden, VinculoFila.id)
        )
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
        """Añade todas las evidencias o ninguna; las que ya estaban no cambian, tampoco si otra petición las añade a la vez.

        `PostulacionEnviada` si ya se confirmó.
        """
        valores = self._valores_vinculos(postulacion_id, requisito_id, documento_ids, owner_id, creado_en)
        if not valores:
            return
        tabla = Base.metadata.tables[VinculoFila.__tablename__]
        with self._fabrica.begin() as sesion:
            self._bloquear_borrador(sesion, postulacion_id, owner_id)
            sesion.execute(mysql.insert(tabla).values(valores).on_duplicate_key_update(id=tabla.c.id))

    def reemplazar(
        self,
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        *,
        owner_id: OwnerId,
        creado_en: datetime,
        conservados: Collection[UUID] = (),
    ) -> None:
        """Deja como evidencias del requisito exactamente `documento_ids` (sin repetidos), en ese orden, o no cambia nada.

        `PostulacionEnviada` si ya se confirmó y `EvidenciasCambiadas` si alguno de `conservados` ya no está.
        """
        valores = self._valores_vinculos(postulacion_id, requisito_id, documento_ids, owner_id, creado_en)
        tabla = Base.metadata.tables[VinculoFila.__tablename__]
        with self._fabrica.begin() as sesion:
            # Primera sentencia de la transacción: una lectura anterior fijaría la instantánea (error 1020).
            self._bloquear_borrador(sesion, postulacion_id, owner_id)
            actuales = sesion.execute(
                select(VinculoFila.id, VinculoFila.documento_id).where(
                    VinculoFila.postulacion_id == postulacion_id,
                    VinculoFila.requisito_id == requisito_id,
                    VinculoFila.owner_id == owner_id,
                )
            ).all()
            if not set(conservados) <= {documento_id for _, documento_id in actuales}:
                raise EvidenciasCambiadas(postulacion_id)
            # Por clave primaria: borrar por rango bloquearía huecos del índice que usan otras postulaciones.
            sobran = [vinculo_id for vinculo_id, documento_id in actuales if documento_id not in set(documento_ids)]
            if sobran:
                sesion.execute(delete(VinculoFila).where(VinculoFila.id.in_(sobran)))
            if valores:
                nuevo = mysql.insert(tabla).values(valores)
                sesion.execute(
                    nuevo.on_duplicate_key_update(orden=nuevo.inserted.orden, creado_en=nuevo.inserted.creado_en)
                )

    @staticmethod
    def _valores_vinculos(
        postulacion_id: UUID,
        requisito_id: UUID,
        documento_ids: Sequence[UUID],
        owner_id: OwnerId,
        creado_en: datetime,
    ) -> list[dict[str, Any]]:
        return [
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

    @staticmethod
    def _bloquear_borrador(sesion: Session, postulacion_id: UUID, owner_id: OwnerId) -> PostulacionFila:
        """La fila, bloqueada hasta el commit: asociar, quitar y confirmar a la vez van uno detrás del otro."""
        fila = (
            sesion.execute(
                select(PostulacionFila)
                .where(PostulacionFila.id == postulacion_id, PostulacionFila.owner_id == owner_id)
                .with_for_update()
            )
            .scalars()
            .first()
        )
        if fila is None or fila.estado != EstadoPostulacion.borrador.value:
            raise PostulacionEnviada(postulacion_id)
        return fila

    def confirmar(
        self,
        postulacion_id: UUID,
        requisitos: Sequence[RequisitoFijado],
        vinculos: Sequence[Vinculo],
        trabajos: Sequence[NuevoTrabajo],
        *,
        owner_id: OwnerId,
        version_analisis: int,
        confirmada_en: datetime,
    ) -> None:
        """Deja la postulación `enviada`, fija requisitos y evidencias y encola los trabajos en una transacción."""
        propietario = {"tipo_propietario": TipoPropietario.empresa.value, "owner_id": owner_id}
        resultados, fijados = [], []
        for orden, requisito in enumerate(requisitos):
            resultado_id = uuid4()
            resultados.append(
                {
                    **propietario,
                    "id": resultado_id,
                    "postulacion_id": postulacion_id,
                    "version_analisis": version_analisis,
                    "requisito_id": requisito.requisito_id,
                    "huella_requisito": requisito.huella,
                    "orden": orden,
                    "subcondiciones": [],
                }
            )
            propios = [v.documento_id for v in vinculos if v.requisito_id == requisito.requisito_id]
            fijados += [
                {**propietario, "resultado_id": resultado_id, "documento_id": d, "orden": i}
                for i, d in enumerate(propios)
            ]
        with self._fabrica.begin() as sesion:
            fila = self._bloquear_borrador(sesion, postulacion_id, owner_id)
            if self._vinculos(sesion, postulacion_id, owner_id) != list(vinculos):
                raise EvidenciasCambiadas(postulacion_id)
            fila.estado = EstadoPostulacion.enviada.value
            if resultados:
                sesion.execute(insert(ResultadoFila), resultados)
            if fijados:
                sesion.execute(insert(VinculoFijadoFila), fijados)
            for nuevo in trabajos:
                insertar_trabajo(sesion, nuevo, hora_utc_sin_zona(confirmada_en))

    def resultado(
        self, postulacion_id: UUID, requisito_id: UUID, *, version_analisis: int, owner_id: OwnerId
    ) -> ResultadoAnalisis | None:
        """El resultado de un requisito fijado, o `None`."""
        condiciones = (
            *self._del_analisis(postulacion_id, version_analisis, owner_id),
            ResultadoFila.requisito_id == requisito_id,
        )
        with self._fabrica() as sesion:
            return next(iter(self._leer_resultados(sesion, condiciones, limite=1, desplazamiento=0)), None)

    def resultados(
        self, postulacion_id: UUID, *, version_analisis: int, owner_id: OwnerId, limite: int, desplazamiento: int = 0
    ) -> tuple[list[ResultadoAnalisis], int]:
        """Los resultados de esa versión, en el orden en que se fijaron, y cuántos hay en total."""
        condiciones = self._del_analisis(postulacion_id, version_analisis, owner_id)
        with self._fabrica() as sesion:
            total = sesion.execute(select(func.count()).select_from(ResultadoFila).where(*condiciones)).scalar_one()
            return self._leer_resultados(sesion, condiciones, limite=limite, desplazamiento=desplazamiento), total

    @staticmethod
    def _del_analisis(postulacion_id: UUID, version_analisis: int, owner_id: OwnerId) -> tuple[Any, ...]:
        return (
            ResultadoFila.postulacion_id == postulacion_id,
            ResultadoFila.version_analisis == version_analisis,
            ResultadoFila.owner_id == owner_id,
        )

    @staticmethod
    def _leer_resultados(
        sesion: Session, condiciones: tuple[Any, ...], *, limite: int, desplazamiento: int
    ) -> list[ResultadoAnalisis]:
        consulta = (
            select(ResultadoFila).where(*condiciones).order_by(ResultadoFila.orden).limit(limite).offset(desplazamiento)
        )
        filas = sesion.execute(consulta).scalars().all()
        documentos: dict[UUID, list[UUID]] = {}
        vinculos = (
            select(VinculoFijadoFila)
            .where(VinculoFijadoFila.resultado_id.in_([fila.id for fila in filas]))
            .order_by(VinculoFijadoFila.orden)
        )
        for vinculo in sesion.execute(vinculos).scalars():
            documentos.setdefault(vinculo.resultado_id, []).append(vinculo.documento_id)
        return [a_resultado(fila, tuple(documentos.get(fila.id, ()))) for fila in filas]

    def _una(self, condicion: Any, owner_id: OwnerId) -> Postulacion | None:
        with self._fabrica() as sesion:
            fila = (
                sesion.execute(select(PostulacionFila).where(condicion, PostulacionFila.owner_id == owner_id))
                .scalars()
                .first()
            )
            return a_postulacion(fila) if fila is not None else None
