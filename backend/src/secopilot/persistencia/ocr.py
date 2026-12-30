"""Tablas `ocr_paginas` (caché) y `progreso_ocr` (avance) y su repositorio sobre MariaDB (S2-04, ADR-008 §3.4).

Cada escritura es una sola sentencia en su transacción: la primera de la transacción es la que escribe (sin el error
1020 de MariaDB) y repetirla o hacerla dos veces a la vez no choca con las claves primarias. La caché no cuelga del
documento: la clave es el propietario, la huella, la página y la versión del motor.
"""

from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Integer, String, Uuid, delete, select, update
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.bloques import AvanceOcr
from secopilot.dominio.cuentas import OwnerId
from secopilot.persistencia.base import Base


class OcrPaginaFila(Base):
    """Fila de `ocr_paginas`: lo que el motor leyó de una página de un archivo de ese propietario."""

    __tablename__ = "ocr_paginas"

    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    huella_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    pagina: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    version_motor: Mapped[str] = mapped_column(String(64), primary_key=True)
    resultado: Mapped[dict[str, Any]] = mapped_column(JSON)


class ProgresoOcrFila(Base):
    """Fila de `progreso_ocr`: las páginas de OCR hechas de un documento. Cae con él."""

    __tablename__ = "progreso_ocr"

    documento_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("documentos.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    hechas: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)


class OcrRepositorio:
    """`RepositorioOcr` (`servicios.puertos`). Todo filtra por `owner_id`."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def cache(self, huella_sha256: str, version_motor: str, pagina: int, *, owner_id: OwnerId) -> dict[str, Any] | None:
        consulta = select(OcrPaginaFila.resultado).where(
            OcrPaginaFila.owner_id == owner_id,
            OcrPaginaFila.huella_sha256 == huella_sha256,
            OcrPaginaFila.version_motor == version_motor,
            OcrPaginaFila.pagina == pagina,
        )
        with self._fabrica() as sesion:
            return sesion.execute(consulta).scalar_one_or_none()

    def guardar_cache(
        self, huella_sha256: str, version_motor: str, pagina: int, resultado: dict[str, Any], *, owner_id: OwnerId
    ) -> None:
        sentencia = mysql.insert(OcrPaginaFila).values(
            owner_id=owner_id,
            huella_sha256=huella_sha256,
            pagina=pagina,
            version_motor=version_motor,
            resultado=resultado,
        )
        with self._fabrica.begin() as sesion:
            sesion.execute(sentencia.on_duplicate_key_update(resultado=sentencia.inserted.resultado))

    def purgar_cache(self, huellas: Collection[str], *, owner_id: OwnerId) -> None:
        """Borra lo que el motor leyó de esos archivos de ese propietario (todas las páginas y versiones)."""
        if not huellas:
            return
        with self._fabrica.begin() as sesion:
            sesion.execute(
                delete(OcrPaginaFila).where(
                    OcrPaginaFila.owner_id == owner_id, OcrPaginaFila.huella_sha256.in_(list(huellas))
                )
            )

    def empezar(self, documento_id: UUID, total: int, *, owner_id: OwnerId) -> None:
        sentencia = mysql.insert(ProgresoOcrFila).values(
            documento_id=documento_id, owner_id=owner_id, hechas=0, total=total
        )
        with self._fabrica.begin() as sesion:
            # El documento de la clave primaria es de un solo propietario: la fila que haya es suya.
            sesion.execute(sentencia.on_duplicate_key_update(hechas=0, total=total))

    def avanzar(self, documento_id: UUID, hechas: int, *, owner_id: OwnerId) -> None:
        with self._fabrica.begin() as sesion:
            sesion.execute(
                update(ProgresoOcrFila)
                .where(ProgresoOcrFila.documento_id == documento_id, ProgresoOcrFila.owner_id == owner_id)
                .values(hechas=hechas)
            )

    def progresos(self, documento_ids: Collection[UUID], *, owner_id: OwnerId) -> dict[UUID, AvanceOcr]:
        if not documento_ids:
            return {}
        consulta = select(ProgresoOcrFila).where(
            ProgresoOcrFila.documento_id.in_(list(documento_ids)), ProgresoOcrFila.owner_id == owner_id
        )
        with self._fabrica() as sesion:
            return {f.documento_id: AvanceOcr(f.hechas, f.total) for f in sesion.execute(consulta).scalars()}
