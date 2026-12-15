"""Contrato del `AlmacenCuentas` sobre su implementación en memoria (la que usa G1; ADR-008 §3.14).

Las pruebas de `contrato_almacen` no saben qué implementación reciben: G2 puede repetirlas con `AlmacenCuentasSql`.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import CuentaExistente, Perfil, RegistroCuenta, RegistroSesion
from secopilot.servicios.memoria import AlmacenCuentasMemoria
from secopilot.servicios.puertos import AlmacenCuentas

AHORA = datetime(2026, 12, 15, 8, 0)  # noqa: DTZ001


def _cuenta(usuario: str = "SINT-A", empresa_id: UUID | None = None) -> RegistroCuenta:
    return RegistroCuenta(uuid4(), usuario, "hash", Perfil.EMPRESA, empresa_id or uuid4(), True)


def _sesion(cuenta: RegistroCuenta) -> RegistroSesion:
    return RegistroSesion("t1", cuenta.id, AHORA, AHORA, AHORA, None)


@pytest.fixture(params=[AlmacenCuentasMemoria], ids=["memoria"])
def almacen(request: pytest.FixtureRequest) -> AlmacenCuentas:
    fabrica: Callable[[], AlmacenCuentas] = request.param
    return fabrica()


def contrato_cuentas(almacen: AlmacenCuentas) -> None:
    cuenta = _cuenta()
    assert almacen.cuenta_por_usuario("SINT-A") is None
    assert almacen.cuenta_por_id(cuenta.id) is None

    almacen.guardar_cuenta(cuenta)

    assert almacen.cuenta_por_usuario("SINT-A") == cuenta
    assert almacen.cuenta_por_id(cuenta.id) == cuenta


def contrato_guardar_cuenta_actualiza_por_id(almacen: AlmacenCuentas) -> None:
    cuenta = _cuenta()
    almacen.guardar_cuenta(cuenta)

    almacen.guardar_cuenta(replace(cuenta, clave_hash="otro", activa=False))

    guardada = almacen.cuenta_por_id(cuenta.id)
    assert guardada is not None
    assert (guardada.clave_hash, guardada.activa) == ("otro", False)


def contrato_usuario_y_empresa_son_unicos(almacen: AlmacenCuentas) -> None:
    cuenta = _cuenta()
    almacen.guardar_cuenta(cuenta)

    with pytest.raises(CuentaExistente):
        almacen.guardar_cuenta(_cuenta("SINT-A"))
    with pytest.raises(CuentaExistente):
        almacen.guardar_cuenta(_cuenta("SINT-B", empresa_id=cuenta.empresa_id))
    # Dos cuentas de administración (sin empresa) sí pueden convivir.
    almacen.guardar_cuenta(replace(_cuenta("admin1"), perfil=Perfil.ADMINISTRACION, empresa_id=None))
    almacen.guardar_cuenta(replace(_cuenta("admin2"), perfil=Perfil.ADMINISTRACION, empresa_id=None))


def contrato_el_usuario_distingue_mayusculas(almacen: AlmacenCuentas) -> None:
    almacen.guardar_cuenta(_cuenta("SINT-A"))

    assert almacen.cuenta_por_usuario("sint-a") is None
    almacen.guardar_cuenta(_cuenta("sint-a"))


def contrato_sesiones(almacen: AlmacenCuentas) -> None:
    cuenta = _cuenta()
    almacen.guardar_cuenta(cuenta)
    sesion = _sesion(cuenta)
    assert almacen.sesion_por_token("t1") is None

    almacen.guardar_sesion(sesion)
    assert almacen.sesion_por_token("t1") == sesion

    almacen.guardar_sesion(replace(sesion, cerrada_en=AHORA))
    cerrada = almacen.sesion_por_token("t1")
    assert cerrada is not None
    assert cerrada.cerrada_en == AHORA


@pytest.mark.parametrize(
    "contrato",
    [
        contrato_cuentas,
        contrato_guardar_cuenta_actualiza_por_id,
        contrato_usuario_y_empresa_son_unicos,
        contrato_el_usuario_distingue_mayusculas,
        contrato_sesiones,
    ],
    ids=lambda f: f.__name__,
)
def test_contrato_del_almacen(almacen: AlmacenCuentas, contrato: Callable[[AlmacenCuentas], None]) -> None:
    contrato(almacen)
