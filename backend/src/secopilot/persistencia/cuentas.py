"""Tablas `cuentas` y `sesiones` y su almacén sobre MariaDB (ADR-008 §3.8). Son de la plataforma: no llevan `owner_id`."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Uuid, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from secopilot.dominio.cuentas import CuentaExistente, Perfil, RegistroCuenta, RegistroSesion
from secopilot.persistencia.base import Base

# `utf8mb4_bin`: el usuario distingue mayúsculas (`SINT-A` no es `sint-a`) y se compara byte a byte.
COLACION_USUARIO = "utf8mb4_bin"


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
    usuario: Mapped[str] = mapped_column(String(100, collation=COLACION_USUARIO), unique=True)
    clave_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[str] = mapped_column(String(20))
    empresa_id: Mapped[UUID | None] = mapped_column(Uuid(native_uuid=True), unique=True)
    activa: Mapped[bool] = mapped_column(Boolean)


class SesionFila(Base):
    """Fila de `sesiones`; la clave es el SHA-256 del token, nunca el token."""

    __tablename__ = "sesiones"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    cuenta_id: Mapped[UUID] = mapped_column(Uuid(native_uuid=True), ForeignKey("cuentas.id"), index=True)
    creada_en: Mapped[datetime] = mapped_column(DateTime)
    ultimo_uso_en: Mapped[datetime] = mapped_column(DateTime)
    expira_en: Mapped[datetime] = mapped_column(DateTime)
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime)


def a_registro_cuenta(fila: CuentaFila) -> RegistroCuenta:
    return RegistroCuenta(fila.id, fila.usuario, fila.clave_hash, Perfil(fila.perfil), fila.empresa_id, fila.activa)


def a_fila_cuenta(registro: RegistroCuenta) -> CuentaFila:
    return CuentaFila(
        id=registro.id,
        usuario=registro.usuario,
        clave_hash=registro.clave_hash,
        perfil=registro.perfil.value,
        empresa_id=registro.empresa_id,
        activa=registro.activa,
    )


def a_registro_sesion(fila: SesionFila) -> RegistroSesion:
    return RegistroSesion(
        fila.token_hash, fila.cuenta_id, fila.creada_en, fila.ultimo_uso_en, fila.expira_en, fila.cerrada_en
    )


def a_fila_sesion(registro: RegistroSesion) -> SesionFila:
    return SesionFila(
        token_hash=registro.token_hash,
        cuenta_id=registro.cuenta_id,
        creada_en=registro.creada_en,
        ultimo_uso_en=registro.ultimo_uso_en,
        expira_en=registro.expira_en,
        cerrada_en=registro.cerrada_en,
    )


class AlmacenCuentasSql:
    """`AlmacenCuentas` (`servicios.puertos`) sobre SQLAlchemy. Cada método abre y confirma su propia transacción."""

    def __init__(self, fabrica: sessionmaker[Session]) -> None:
        self._fabrica = fabrica

    def cuenta_por_usuario(self, usuario: str) -> RegistroCuenta | None:
        with self._fabrica.begin() as sesion:
            fila = sesion.scalars(select(CuentaFila).filter_by(usuario=usuario)).one_or_none()
            return a_registro_cuenta(fila) if fila else None

    def cuenta_por_id(self, cuenta_id: UUID) -> RegistroCuenta | None:
        with self._fabrica.begin() as sesion:
            fila = sesion.get(CuentaFila, cuenta_id)
            return a_registro_cuenta(fila) if fila else None

    def guardar_cuenta(self, cuenta: RegistroCuenta) -> None:
        try:
            with self._fabrica.begin() as sesion:
                sesion.merge(a_fila_cuenta(cuenta))
        except IntegrityError as error:
            raise CuentaExistente(cuenta.usuario) from error

    def sesion_por_token(self, token_hash: str) -> RegistroSesion | None:
        with self._fabrica.begin() as sesion:
            fila = sesion.get(SesionFila, token_hash)
            return a_registro_sesion(fila) if fila else None

    def guardar_sesion(self, sesion: RegistroSesion) -> None:
        with self._fabrica.begin() as base:
            base.merge(a_fila_sesion(sesion))
