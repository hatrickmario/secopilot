"""Tablas `ejecuciones` y `llamadas_modelo` y su almacén sobre MariaDB (ADR-008 §3.10 y §3.12).

Implementa `AlmacenEjecuciones` (`servicios.puertos`). Cada método abre su propia transacción corta.
"""

import json
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, select, update
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.ejecuciones import Ejecucion, LlamadaModelo, NuevaEjecucion, ResumenEtapa
from secopilot.dominio.trabajos import Ambito, Etapa, TipoPropietario, hora_utc_sin_zona
from secopilot.persistencia.base import Base
from secopilot.persistencia.trabajos import HORA


class EjecucionFila(Base):
    """Fila de `ejecuciones`. Una por `(ambito, ambito_id, version_ambito)`."""

    __tablename__ = "ejecuciones"
    __table_args__ = (
        UniqueConstraint("ambito", "ambito_id", "version_ambito", name="uq_ejecuciones_ambito_version"),
        Index("ix_ejecuciones_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito: Mapped[str] = mapped_column(String(20))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    version_ambito: Mapped[int] = mapped_column(Integer)
    commit: Mapped[str] = mapped_column(String(64))
    hash_prompts: Mapped[str] = mapped_column(String(64))
    hash_umbrales: Mapped[str | None] = mapped_column(String(64))
    hash_precios: Mapped[str | None] = mapped_column(String(64))
    precios_fecha: Mapped[str | None] = mapped_column(String(10))
    etapas: Mapped[str | None] = mapped_column(Text)
    iniciada_en: Mapped[datetime] = mapped_column(HORA)
    terminada_en: Mapped[datetime | None] = mapped_column(HORA)


class LlamadaModeloFila(Base):
    """Fila de `llamadas_modelo`."""

    __tablename__ = "llamadas_modelo"
    __table_args__ = (Index("ix_llamadas_modelo_ejecucion", "ejecucion_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    ejecucion_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("ejecuciones.id"))
    trabajo_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    prompt_id: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(64))
    modelo: Mapped[str] = mapped_column(String(100))
    tokens_entrada: Mapped[int] = mapped_column(Integer)
    tokens_salida: Mapped[int] = mapped_column(Integer)
    tokens_cache_lectura: Mapped[int] = mapped_column(Integer)
    tokens_cache_creacion: Mapped[int] = mapped_column(Integer)
    coste_usd: Mapped[float | None] = mapped_column(Float(53))
    duracion_s: Mapped[float] = mapped_column(Float(53))
    reintentos_http: Mapped[int] = mapped_column(Integer)
    creada_en: Mapped[datetime] = mapped_column(HORA)


def _etapas_a_texto(etapas: Sequence[ResumenEtapa]) -> str:
    return json.dumps(
        [
            {
                "etapa": e.etapa.value,
                "elementos": e.elementos,
                "duracion_s": e.duracion_s,
                "reintentos": e.reintentos,
                "fallidos": e.fallidos,
            }
            for e in etapas
        ]
    )


def _etapas_desde_texto(texto: str | None) -> tuple[ResumenEtapa, ...]:
    if not texto:
        return ()
    return tuple(
        ResumenEtapa(Etapa(x["etapa"]), x["elementos"], x["duracion_s"], x["reintentos"], x["fallidos"])
        for x in json.loads(texto)
    )


def a_ejecucion(fila: EjecucionFila) -> Ejecucion:
    return Ejecucion(
        id=fila.id,
        tipo_propietario=TipoPropietario(fila.tipo_propietario),
        owner_id=OwnerId(fila.owner_id),
        ambito=Ambito(fila.ambito),
        ambito_id=fila.ambito_id,
        version_ambito=fila.version_ambito,
        commit=fila.commit,
        hash_prompts=fila.hash_prompts,
        hash_umbrales=fila.hash_umbrales,
        hash_precios=fila.hash_precios,
        iniciada_en=fila.iniciada_en,
        terminada_en=fila.terminada_en,
        etapas=_etapas_desde_texto(fila.etapas),
        precios_fecha=fila.precios_fecha,
    )


def a_llamada(fila: LlamadaModeloFila) -> LlamadaModelo:
    return LlamadaModelo(
        id=fila.id,
        ejecucion_id=fila.ejecucion_id,
        trabajo_id=fila.trabajo_id,
        prompt_id=fila.prompt_id,
        prompt_version=fila.prompt_version,
        modelo=fila.modelo,
        tokens_entrada=fila.tokens_entrada,
        tokens_salida=fila.tokens_salida,
        tokens_cache_lectura=fila.tokens_cache_lectura,
        tokens_cache_creacion=fila.tokens_cache_creacion,
        coste_usd=fila.coste_usd,
        duracion_s=fila.duracion_s,
        reintentos_http=fila.reintentos_http,
        creada_en=fila.creada_en,
    )


def a_fila_llamada(llamada: LlamadaModelo) -> LlamadaModeloFila:
    return LlamadaModeloFila(
        id=llamada.id,
        ejecucion_id=llamada.ejecucion_id,
        trabajo_id=llamada.trabajo_id,
        prompt_id=llamada.prompt_id,
        prompt_version=llamada.prompt_version,
        modelo=llamada.modelo,
        tokens_entrada=llamada.tokens_entrada,
        tokens_salida=llamada.tokens_salida,
        tokens_cache_lectura=llamada.tokens_cache_lectura,
        tokens_cache_creacion=llamada.tokens_cache_creacion,
        coste_usd=llamada.coste_usd,
        duracion_s=llamada.duracion_s,
        reintentos_http=llamada.reintentos_http,
        creada_en=hora_utc_sin_zona(llamada.creada_en),
    )


class AlmacenEjecucionesSql:
    """`AlmacenEjecuciones` sobre `ejecuciones` y `llamadas_modelo`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def abrir(self, nueva: NuevaEjecucion) -> UUID:
        """`INSERT ... ON DUPLICATE KEY UPDATE id = id` y relectura por la clave única: idempotente y sin carreras."""
        tabla = Base.metadata.tables[EjecucionFila.__tablename__]
        valores = {
            "id": uuid4(),
            "tipo_propietario": nueva.tipo_propietario.value,
            "owner_id": nueva.owner_id,
            "ambito": nueva.ambito.value,
            "ambito_id": nueva.ambito_id,
            "version_ambito": nueva.version_ambito,
            "commit": nueva.commit,
            "hash_prompts": nueva.hash_prompts,
            "hash_umbrales": nueva.hash_umbrales,
            "hash_precios": nueva.hash_precios,
            "iniciada_en": hora_utc_sin_zona(nueva.iniciada_en),
        }
        with self._fabrica.begin() as sesion:
            sesion.execute(mysql.insert(tabla).values(valores).on_duplicate_key_update(id=tabla.c.id))
            return sesion.execute(
                select(EjecucionFila.id)
                .where(
                    EjecucionFila.ambito == nueva.ambito.value,
                    EjecucionFila.ambito_id == nueva.ambito_id,
                    EjecucionFila.version_ambito == nueva.version_ambito,
                )
                .with_for_update()
            ).scalar_one()

    def actualizar_resumen(
        self, ejecucion_id: UUID, etapas: Sequence[ResumenEtapa], terminada_en: datetime | None
    ) -> None:
        hora = hora_utc_sin_zona(terminada_en) if terminada_en is not None else None
        with self._fabrica.begin() as sesion:
            sesion.execute(
                update(EjecucionFila)
                .where(EjecucionFila.id == ejecucion_id)
                .values(etapas=_etapas_a_texto(etapas), terminada_en=hora)
            )

    def registrar_llamada(self, llamada: LlamadaModelo, *, precios_fecha: str | None) -> None:
        with self._fabrica.begin() as sesion:
            sesion.add(a_fila_llamada(llamada))
            if precios_fecha is not None:
                sesion.flush()  # la llamada referencia la ejecución: si no existe, falla aquí
                sesion.execute(
                    update(EjecucionFila)
                    .where(EjecucionFila.id == llamada.ejecucion_id, EjecucionFila.precios_fecha.is_(None))
                    .values(precios_fecha=precios_fecha)
                )

    def obtener(self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId) -> Ejecucion | None:
        consulta = select(EjecucionFila).where(
            EjecucionFila.id == ejecucion_id,
            EjecucionFila.tipo_propietario == tipo_propietario.value,
            EjecucionFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_ejecucion(fila) if fila is not None else None

    def ultima(
        self, ambito: Ambito, ambito_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> Ejecucion | None:
        consulta = (
            select(EjecucionFila)
            .where(
                EjecucionFila.ambito == ambito.value,
                EjecucionFila.ambito_id == ambito_id,
                EjecucionFila.tipo_propietario == tipo_propietario.value,
                EjecucionFila.owner_id == owner_id,
            )
            .order_by(EjecucionFila.version_ambito.desc())
            .limit(1)
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_ejecucion(fila) if fila is not None else None

    def listar_llamadas(
        self, ejecucion_id: UUID, *, tipo_propietario: TipoPropietario, owner_id: OwnerId
    ) -> list[LlamadaModelo]:
        consulta = (
            select(LlamadaModeloFila)
            .join(EjecucionFila, EjecucionFila.id == LlamadaModeloFila.ejecucion_id)
            .where(
                LlamadaModeloFila.ejecucion_id == ejecucion_id,
                EjecucionFila.tipo_propietario == tipo_propietario.value,
                EjecucionFila.owner_id == owner_id,
            )
            .order_by(LlamadaModeloFila.creada_en, LlamadaModeloFila.id)
        )
        with self._fabrica() as sesion:
            return [a_llamada(fila) for fila in sesion.execute(consulta).scalars()]
