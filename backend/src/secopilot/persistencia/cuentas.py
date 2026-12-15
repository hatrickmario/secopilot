"""Tablas `cuentas` y `sesiones` y su almacén (ADR-008 §3.8). Son de la plataforma: no llevan `owner_id`."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    """Base declarativa de los modelos de la plataforma."""


class CuentaFila(Base):
    """Fila de `cuentas`."""

    __tablename__ = "cuentas"
    __table_args__ = (
        CheckConstraint(
            "(perfil = 'empresa' AND empresa_id IS NOT NULL) OR (perfil = 'administracion' AND empresa_id IS NULL)",
            name="ck_cuentas_perfil_empresa",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), primary_key=True)
    usuario: Mapped[str] = mapped_column(String(100), unique=True)
    clave_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[str] = mapped_column(String(20))
    empresa_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True), unique=True)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)


class SesionFila(Base):
    """Fila de `sesiones`; la clave es el SHA-256 del token, nunca el token."""

    __tablename__ = "sesiones"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    cuenta_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("cuentas.id"), index=True)
    creada_en: Mapped[datetime] = mapped_column(DateTime)
    ultimo_uso_en: Mapped[datetime] = mapped_column(DateTime)
    expira_en: Mapped[datetime] = mapped_column(DateTime)
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime)


class AlmacenCuentas:
    """Lectura y escritura de cuentas y sesiones sobre una sesión de SQLAlchemy."""

    def __init__(self, sesion: Session) -> None:
        self._sesion = sesion

    def cuenta_por_usuario(self, usuario: str) -> CuentaFila | None:
        return self._sesion.query(CuentaFila).filter_by(usuario=usuario).one_or_none()

    def cuenta_por_id(self, cuenta_id: UUID) -> CuentaFila | None:
        return self._sesion.get(CuentaFila, cuenta_id)

    def guardar_cuenta(self, cuenta: CuentaFila) -> None:
        self._sesion.add(cuenta)
        self._sesion.flush()

    def guardar_sesion(self, sesion: SesionFila) -> None:
        self._sesion.add(sesion)
        self._sesion.flush()

    def sesion_por_token(self, token_hash: str) -> SesionFila | None:
        return self._sesion.get(SesionFila, token_hash)
