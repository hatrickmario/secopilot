"""Tablas `bloques` y `lecturas` y su repositorio sobre MariaDB (FR-05, ADR-008 §3.4).

La escritura no es de este repositorio: `escribir_lectura` la llama `AlmacenTrabajosSql.cerrar` con la sesión que ya
comprobó el token de reclamo, para que el resultado y el estado del trabajo se confirmen (o se descarten) juntos.
"""

from collections.abc import Collection
from typing import assert_never
from uuid import UUID

from sqlalchemy import (
    JSON,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    delete,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.bloques import Bloque, ResultadoLectura, ResumenLectura, TiemposOcr, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.persistencia.base import Base

LOTE = 1000  # filas por INSERT: una página de PDF tiene decenas de bloques, un pliego largo miles

# `TEXT` de MariaDB admite 64 KB; una fila de tabla ancha puede pasarse.
TEXTO_LARGO = Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")


class LecturaFila(Base):
    """Fila de `lecturas`: lo que se sabe de un documento leído. Una por documento."""

    __tablename__ = "lecturas"
    __table_args__ = (Index("ix_lecturas_ambito", "ambito_id"),)

    documento_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), primary_key=True
    )
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    paginas: Mapped[int] = mapped_column(Integer)
    paginas_requieren_ocr: Mapped[list[int]] = mapped_column(JSON)
    calidades: Mapped[list[float | None] | None] = mapped_column(JSON(none_as_null=True))  # una por página
    fragmentos: Mapped[int | None] = mapped_column(Integer)  # los de `indexacion`; nulo mientras no se indexa
    # El OCR de la lectura (S2-04): nulos si el motor no leyó ninguna página.
    ocr_segundos: Mapped[float | None] = mapped_column(Double)
    ocr_paginas: Mapped[int | None] = mapped_column(Integer)
    ocr_paralelo: Mapped[int | None] = mapped_column(Integer)


class BloqueFila(Base):
    """Fila de `bloques`. `(documento_id, pagina, orden)` es único y sirve de índice de la clave foránea."""

    __tablename__ = "bloques"
    __table_args__ = (
        UniqueConstraint("documento_id", "pagina", "orden", name="uq_bloques_documento_pagina_orden"),
        Index("ix_bloques_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"))
    ambito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    pagina: Mapped[int] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[str] = mapped_column(String(20))
    texto: Mapped[str] = mapped_column(TEXTO_LARGO)
    caja_x0: Mapped[float | None] = mapped_column(Double)
    caja_top: Mapped[float | None] = mapped_column(Double)
    caja_x1: Mapped[float | None] = mapped_column(Double)
    caja_bottom: Mapped[float | None] = mapped_column(Double)
    # El valor por defecto solo lo usa una fila insertada sin él (todas las de antes son de PDF): `a_bloque` lo deriva.
    localizador: Mapped[str] = mapped_column(String(255), server_default="")
    seccion: Mapped[str | None] = mapped_column(TEXTO_LARGO)
    texto_extraccion: Mapped[str | None] = mapped_column(TEXTO_LARGO)  # los pares de una fila de tabla (EBI-135)


def _a_caja(fila: BloqueFila) -> tuple[float, float, float, float] | None:
    if fila.caja_x0 is None or fila.caja_top is None or fila.caja_x1 is None or fila.caja_bottom is None:
        return None
    return fila.caja_x0, fila.caja_top, fila.caja_x1, fila.caja_bottom


def a_bloque(fila: BloqueFila) -> Bloque:
    return Bloque(
        id=fila.id,
        documento_id=fila.documento_id,
        pagina=fila.pagina,
        orden=fila.orden,
        tipo=TipoBloque(fila.tipo),
        texto=fila.texto,
        caja=_a_caja(fila),
        localizador=fila.localizador or f"p. {fila.pagina}",
        seccion=fila.seccion,
        texto_extraccion=fila.texto_extraccion,
    )


def a_resumen(fila: LecturaFila) -> ResumenLectura:
    calidades = None if fila.calidades is None else tuple(fila.calidades)
    return ResumenLectura(fila.paginas, tuple(fila.paginas_requieren_ocr), fila.fragmentos, calidades)


def valores_de_bloques(resultado: ResultadoLectura) -> list[dict[str, object]]:
    """Las filas de `bloques` del resultado, listas para un INSERT múltiple."""
    return [
        {
            "id": b.id,
            "tipo_propietario": resultado.tipo_propietario.value,
            "owner_id": resultado.owner_id,
            "documento_id": b.documento_id,
            "ambito_id": resultado.ambito_id,
            "pagina": b.pagina,
            "orden": b.orden,
            "tipo": b.tipo.value,
            "texto": b.texto,
            "caja_x0": b.caja[0] if b.caja is not None else None,
            "caja_top": b.caja[1] if b.caja is not None else None,
            "caja_x1": b.caja[2] if b.caja is not None else None,
            "caja_bottom": b.caja[3] if b.caja is not None else None,
            "localizador": b.localizador,
            "seccion": b.seccion,
            "texto_extraccion": b.texto_extraccion,
        }
        for b in resultado.bloques
    ]


def escribir_lectura(sesion: Session, resultado: ResultadoLectura) -> None:
    """Sustituye la lectura del documento (resumen y bloques) dentro de la transacción de `sesion`."""
    sesion.execute(
        delete(BloqueFila).where(
            BloqueFila.documento_id == resultado.documento_id, BloqueFila.owner_id == resultado.owner_id
        )
    )
    sesion.execute(
        delete(LecturaFila).where(
            LecturaFila.documento_id == resultado.documento_id, LecturaFila.owner_id == resultado.owner_id
        )
    )
    sesion.execute(
        insert(LecturaFila).values(
            documento_id=resultado.documento_id,
            tipo_propietario=resultado.tipo_propietario.value,
            owner_id=resultado.owner_id,
            ambito_id=resultado.ambito_id,
            paginas=resultado.resumen.paginas,
            paginas_requieren_ocr=list(resultado.resumen.paginas_requieren_ocr),
            calidades=None if resultado.resumen.calidades is None else list(resultado.resumen.calidades),
            ocr_segundos=None if resultado.ocr is None else resultado.ocr.segundos,
            ocr_paginas=None if resultado.ocr is None else resultado.ocr.paginas,
            ocr_paralelo=None if resultado.ocr is None else resultado.ocr.paralelo,
        )
    )
    filas = valores_de_bloques(resultado)
    for desde in range(0, len(filas), LOTE):
        sesion.execute(insert(BloqueFila), filas[desde : desde + LOTE])


def escribir_indexacion(sesion: Session, resultado: ResultadoIndexacion) -> None:
    """Guarda cuántos fragmentos dejó la indexación en la `lectura` del documento, dentro de la transacción de `sesion`."""
    sesion.execute(
        update(LecturaFila)
        .where(LecturaFila.documento_id == resultado.documento_id, LecturaFila.owner_id == resultado.owner_id)
        .values(fragmentos=resultado.fragmentos)
    )


def escribir_resultado(sesion: Session, resultado: ResultadoLectura | ResultadoIndexacion) -> None:
    """Escribe el resultado de una etapa que guarda en `lecturas`, según su tipo; `cerrar` lo llama con la sesión que comprobó el token."""
    match resultado:
        case ResultadoIndexacion():
            escribir_indexacion(sesion, resultado)
        case ResultadoLectura():
            escribir_lectura(sesion, resultado)
        case _:
            assert_never(resultado)


class BloqueRepositorio:
    """`RepositorioBloques` (`servicios.puertos`) sobre las tablas `bloques` y `lecturas`. Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def listar(
        self,
        documento_id: UUID,
        *,
        ambito_id: UUID,
        owner_id: OwnerId,
        pagina: int | None = None,
        limite: int,
        desplazamiento: int = 0,
    ) -> tuple[list[Bloque], int]:
        """Los bloques del documento por página y orden, y cuántos hay en total (con el filtro de página)."""
        condiciones = [
            BloqueFila.documento_id == documento_id,
            BloqueFila.ambito_id == ambito_id,
            BloqueFila.owner_id == owner_id,
        ]
        if pagina is not None:
            condiciones.append(BloqueFila.pagina == pagina)
        consulta = (
            select(BloqueFila)
            .where(*condiciones)
            .order_by(BloqueFila.pagina, BloqueFila.orden)
            .limit(limite)
            .offset(desplazamiento)
        )
        with self._fabrica() as sesion:
            filas = sesion.execute(consulta).scalars().all()
            total = sesion.execute(select(func.count()).select_from(BloqueFila).where(*condiciones)).scalar_one()
            return [a_bloque(fila) for fila in filas], int(total)

    def resumen(self, documento_id: UUID, *, ambito_id: UUID, owner_id: OwnerId) -> ResumenLectura | None:
        """Páginas y páginas sin texto del documento, o `None` si no se ha leído."""
        consulta = select(LecturaFila).where(
            LecturaFila.documento_id == documento_id,
            LecturaFila.ambito_id == ambito_id,
            LecturaFila.owner_id == owner_id,
        )
        with self._fabrica() as sesion:
            fila = sesion.execute(consulta).scalars().first()
            return a_resumen(fila) if fila is not None else None

    def resumenes(self, ambito_id: UUID, *, owner_id: OwnerId) -> dict[UUID, ResumenLectura]:
        """El resumen de cada documento leído de la licitación, por `documento_id`."""
        consulta = select(LecturaFila).where(LecturaFila.ambito_id == ambito_id, LecturaFila.owner_id == owner_id)
        with self._fabrica() as sesion:
            return {fila.documento_id: a_resumen(fila) for fila in sesion.execute(consulta).scalars()}

    def tiempos_ocr(self, documento_ids: Collection[UUID], *, ambito_id: UUID, owner_id: OwnerId) -> list[TiemposOcr]:
        """Los tiempos de OCR de las lecturas de esos documentos que usaron el motor."""
        if not documento_ids:
            return []
        consulta = select(LecturaFila).where(
            LecturaFila.documento_id.in_(list(documento_ids)),
            LecturaFila.ambito_id == ambito_id,
            LecturaFila.owner_id == owner_id,
            LecturaFila.ocr_paginas.is_not(None),
        )
        with self._fabrica() as sesion:
            return [
                TiemposOcr(f.ocr_segundos or 0.0, f.ocr_paginas or 0, f.ocr_paralelo or 0)
                for f in sesion.execute(consulta).scalars()
            ]
