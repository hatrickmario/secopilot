"""Lo que del almacén SQL se puede comprobar sin base de datos (G1). El contrato contra MariaDB es G2."""

from datetime import datetime
from typing import Any, Self
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from secopilot.dominio.cuentas import CuentaExistente, Perfil, RegistroCuenta, RegistroSesion
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.cuentas import (
    AlmacenCuentasSql,
    a_fila_cuenta,
    a_fila_sesion,
    a_registro_cuenta,
    a_registro_sesion,
)

AHORA = datetime(2026, 12, 15, 8, 0)  # noqa: DTZ001


def test_la_cuenta_ida_y_vuelta_no_cambia() -> None:
    cuenta = RegistroCuenta(uuid4(), "SINT-A", "hash", Perfil.EMPRESA, uuid4(), True)

    fila = a_fila_cuenta(cuenta)

    assert fila.perfil == "empresa"
    assert a_registro_cuenta(fila) == cuenta


def test_la_sesion_ida_y_vuelta_no_cambia() -> None:
    sesion = RegistroSesion("t" * 64, uuid4(), AHORA, AHORA, AHORA, AHORA)

    assert a_registro_sesion(a_fila_sesion(sesion)) == sesion


def test_crear_motor_no_conecta_y_la_fabrica_conserva_los_objetos() -> None:
    motor = crear_motor("mariadb+pymysql://u:p@127.0.0.1:3306/no-se-conecta")

    assert motor.url.drivername == "mariadb+pymysql"
    assert motor.pool._pre_ping is True
    assert crear_fabrica(motor).kw["expire_on_commit"] is False


class _FabricaQueFalla:
    """`sessionmaker` cuyo `begin()` falla al confirmar con una restricción de unicidad (`Duplicate entry`)."""

    def begin(self) -> Self:
        return self

    def __enter__(self) -> Any:
        return type("_Sesion", (), {"merge": lambda self, fila: None})()

    def __exit__(self, *_: object) -> bool:
        raise IntegrityError("INSERT", {}, Exception("Duplicate entry"))


def test_una_violacion_de_unicidad_es_cuenta_existente() -> None:
    almacen = AlmacenCuentasSql(_FabricaQueFalla())  # type: ignore[arg-type]

    with pytest.raises(CuentaExistente, match="SINT-A"):
        almacen.guardar_cuenta(RegistroCuenta(uuid4(), "SINT-A", "hash", Perfil.EMPRESA, uuid4(), True))
