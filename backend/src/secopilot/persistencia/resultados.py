"""Tablas `resultados` y `vinculos_fijados` (FR-14, FR-32, ADR-008 §3.4).

Las filas las crea `PostulacionRepositorio.confirmar`. Su resultado lo escribe `AlmacenTrabajosSql.cerrar` con la sesión
que ya comprobó el token de reclamo, para que se confirme junto con el estado del trabajo.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Double, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, update
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, Session, mapped_column

from secopilot.dominio.cumplimiento import (
    Cita,
    EstadoCumplimiento,
    OrigenResultado,
    RequisitoFijado,
    ResultadoAnalisis,
    ResultadoSubcondicion,
    ResultadoValoracion,
    Subcondicion,
    Valoracion,
)
from secopilot.persistencia.base import Base

TEXTO_LARGO = Text().with_variant(mysql.MEDIUMTEXT(), "mariadb")
MOTIVO_MAX = 255


class ResultadoFila(Base):
    """Fila de `resultados`: un requisito fijado al confirmar, por versión del análisis. `estado` es nulo hasta valorarlo."""

    __tablename__ = "resultados"
    __table_args__ = (
        UniqueConstraint(
            "postulacion_id", "version_analisis", "requisito_id", name="uq_resultados_postulacion_version_requisito"
        ),
        Index("ix_resultados_propietario", "tipo_propietario", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    postulacion_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("postulaciones.id", ondelete="CASCADE")
    )
    version_analisis: Mapped[int] = mapped_column(Integer)
    requisito_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    huella_requisito: Mapped[str] = mapped_column(String(64))
    orden: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str | None] = mapped_column(String(20))
    origen: Mapped[str | None] = mapped_column(String(20))
    motivo: Mapped[str | None] = mapped_column(String(MOTIVO_MAX))
    explicacion: Mapped[str | None] = mapped_column(TEXTO_LARGO)
    cita_evidencia: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    confianza: Mapped[float | None] = mapped_column(Double)
    subcondiciones: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class VinculoFijadoFila(Base):
    """Fila de `vinculos_fijados`: una evidencia con la que se valora el requisito."""

    __tablename__ = "vinculos_fijados"
    __table_args__ = (
        Index("ix_vinculos_fijados_propietario", "tipo_propietario", "owner_id"),
        Index("ix_vinculos_fijados_documento", "documento_id"),
    )

    resultado_id: Mapped[UUID] = mapped_column(
        Uuid(native_uuid=True), ForeignKey("resultados.id", ondelete="CASCADE"), primary_key=True
    )
    documento_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("documentos.id"), primary_key=True)
    tipo_propietario: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True))
    orden: Mapped[int] = mapped_column(Integer)


def _de_cita(cita: Cita | None) -> dict[str, Any] | None:
    if cita is None:
        return None
    return {"documento_id": str(cita.documento_id), "pagina": cita.pagina, "texto": cita.texto}


def _a_cita(datos: dict[str, Any] | None) -> Cita | None:
    return Cita(UUID(datos["documento_id"]), datos["pagina"], datos["texto"]) if datos is not None else None


def valores_de_valoracion(valoracion: Valoracion, origen: OrigenResultado) -> dict[str, Any]:
    """Las columnas que deja una valoración."""
    return {
        "estado": valoracion.estado.value,
        "origen": origen.value,
        "motivo": valoracion.motivo[:MOTIVO_MAX] if valoracion.motivo is not None else None,
        "explicacion": valoracion.explicacion,
        "cita_evidencia": _de_cita(valoracion.cita_evidencia),
        "confianza": valoracion.confianza,
        "subcondiciones": [
            {
                "nombre": s.nombre,
                "resultado": s.resultado.value,
                "explicacion": s.explicacion,
                "cita": _de_cita(s.cita),
            }
            for s in valoracion.subcondiciones
        ],
    }


def a_resultado(fila: ResultadoFila, documento_ids: tuple[UUID, ...]) -> ResultadoAnalisis:
    valoracion = None
    if fila.estado is not None:
        valoracion = Valoracion(
            estado=EstadoCumplimiento(fila.estado),
            explicacion=fila.explicacion,
            cita_evidencia=_a_cita(fila.cita_evidencia),
            confianza=fila.confianza,
            subcondiciones=tuple(
                Subcondicion(s["nombre"], ResultadoSubcondicion(s["resultado"]), s["explicacion"], _a_cita(s["cita"]))
                for s in fila.subcondiciones
            ),
            motivo=fila.motivo,
        )
    return ResultadoAnalisis(
        fijado=RequisitoFijado(fila.requisito_id, fila.huella_requisito),
        version_analisis=fila.version_analisis,
        documento_ids=documento_ids,
        valoracion=valoracion,
        origen=OrigenResultado(fila.origen) if fila.origen is not None else None,
    )


def escribir_valoracion(sesion: Session, resultado: ResultadoValoracion) -> None:
    """Guarda el resultado de un requisito dentro de la transacción de `sesion`."""
    sesion.execute(
        update(ResultadoFila)
        .where(
            ResultadoFila.postulacion_id == resultado.ambito_id,
            ResultadoFila.version_analisis == resultado.version_analisis,
            ResultadoFila.requisito_id == resultado.requisito_id,
            ResultadoFila.owner_id == resultado.owner_id,
        )
        .values(valores_de_valoracion(resultado.valoracion, resultado.origen))
    )
