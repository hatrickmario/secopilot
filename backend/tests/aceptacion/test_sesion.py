"""Aceptación de sesión y dos perfiles (EBI-41, change `sesion-perfiles`).

Caja negra sobre la interfaz pública de `design.md` y la lectura en frío de la DoR. Cuentas sintéticas (`SINT-`)
creadas por los fixtures de `conftest.py`.
"""

import re
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN, EMPRESA_SINT_A, EMPRESA_SINT_B

RUTA_SESION = "/api/v1/sesion"
COOKIE = "secopilot_sesion"
UUID_FIJO = "00000000-0000-4000-8000-000000000001"
METODOS = ("get", "post", "put", "patch", "delete")


def _operaciones(cliente: Any, perfiles: set[str] | None = None) -> list[tuple[str, str, str]]:
    """Operaciones (método, ruta, perfil) del OpenAPI que no son `publico`, o solo las de `perfiles`."""
    documento = cliente.app.openapi()
    resultado: list[tuple[str, str, str]] = []
    for ruta, item in documento["paths"].items():
        for metodo in METODOS:
            if metodo not in item:
                continue
            perfil = item[metodo].get("x-perfil")
            assert perfil, f"{metodo.upper()} {ruta} no declara `x-perfil`"
            elegida = perfil != "publico" if perfiles is None else perfil in perfiles
            if elegida:
                resultado.append((metodo, ruta, perfil))
    return resultado


def _llamar(cliente: Any, metodo: str, ruta: str, **extra: Any) -> Any:
    url = re.sub(r"\{[^}]+\}", UUID_FIJO, ruta)
    return cliente.request(metodo.upper(), url, **extra)


def _recorrer(cliente: Any, operaciones: list[tuple[str, str, str]], esperado: int, **extra: Any) -> Iterator[str]:
    for metodo, ruta, _ in operaciones:
        respuesta = _llamar(cliente, metodo, ruta, **extra)
        if respuesta.status_code != esperado:
            yield f"{metodo.upper()} {ruta}: {respuesta.status_code}"


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:inicio-de-sesion-valido")
def test_inicio_de_sesion_valido(cliente_anonimo: Any) -> None:
    respuesta = cliente_anonimo.post(RUTA_SESION, json={"usuario": "admin", "clave": CLAVE_ADMIN})

    assert respuesta.status_code == 200
    cookie = respuesta.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "httponly" in cookie.lower()
    assert "path=/api" in cookie.lower()
    assert "samesite=strict" in cookie.lower()
    assert COOKIE in cliente_anonimo.cookies

    consulta = cliente_anonimo.get(RUTA_SESION)
    assert consulta.status_code == 200
    cuerpo = consulta.json()
    assert cuerpo["usuario"] == "admin"
    assert cuerpo["perfil"] == "administracion"
    assert cuerpo["empresa_id"] is None


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:credenciales-invalidas")
def test_credenciales_invalidas(cliente_anonimo: Any) -> None:
    inexistente = cliente_anonimo.post(RUTA_SESION, json={"usuario": "SINT-nadie", "clave": "SINT-x"})
    clave_erronea = cliente_anonimo.post(RUTA_SESION, json={"usuario": "admin", "clave": "SINT-incorrecta"})

    assert inexistente.status_code == 401
    assert clave_erronea.status_code == 401
    detalle = inexistente.json()["detail"]
    assert detalle
    assert inexistente.json()["type"].endswith("/credenciales-invalidas")
    assert clave_erronea.json()["type"].endswith("/credenciales-invalidas")
    assert clave_erronea.json()["detail"] == detalle
    assert "SINT-nadie" not in detalle
    assert COOKIE not in cliente_anonimo.cookies


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:sesion-cerrada")
def test_sesion_cerrada(cliente_admin: Any, nuevo_cliente: Callable[[], Any]) -> None:
    valor = cliente_admin.cookies[COOKIE]

    cierre = cliente_admin.delete(RUTA_SESION)
    assert cierre.status_code == 204

    reutilizado = nuevo_cliente()
    reutilizado.headers["Cookie"] = f"{COOKIE}={valor}"
    assert reutilizado.get(RUTA_SESION).status_code == 401

    operaciones = _operaciones(reutilizado)
    assert ("get", RUTA_SESION, "cualquiera") in operaciones
    fallos = list(_recorrer(reutilizado, operaciones, 401))
    assert not fallos, f"con la sesión cerrada deben responder 401: {fallos}"


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:rutas-sin-sesion")
def test_rutas_sin_sesion(cliente_anonimo: Any) -> None:
    operaciones = _operaciones(cliente_anonimo)

    assert ("get", RUTA_SESION, "cualquiera") in operaciones
    assert ("delete", RUTA_SESION, "cualquiera") in operaciones
    fallos = list(_recorrer(cliente_anonimo, operaciones, 401))
    assert not fallos, f"sin sesión deben responder 401: {fallos}"
    for metodo, ruta, _ in operaciones:
        assert _llamar(cliente_anonimo, metodo, ruta).json()["type"].endswith("/no-autenticado"), (metodo, ruta)


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("sesion-perfiles:empresa-contra-operacion-de-administracion")
def test_empresa_contra_administracion(cliente_sint_a: Any) -> None:
    operaciones = _operaciones(cliente_sint_a, {"administracion"})

    assert operaciones, "la app de prueba debe tener operaciones `administracion`"
    fallos = list(_recorrer(cliente_sint_a, operaciones, 403))
    assert not fallos, f"una sesión de empresa debe recibir 403: {fallos}"
    for metodo, ruta, _ in operaciones:
        assert _llamar(cliente_sint_a, metodo, ruta).json()["type"].endswith("/perfil-no-autorizado"), (metodo, ruta)


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("sesion-perfiles:administracion-contra-operacion-de-empresa")
def test_administracion_contra_empresa(cliente_admin: Any) -> None:
    operaciones = _operaciones(cliente_admin, {"empresa"})

    assert operaciones, "la app de prueba debe tener operaciones `empresa`"
    fallos = list(_recorrer(cliente_admin, operaciones, 403))
    assert not fallos, f"una sesión de administración debe recibir 403: {fallos}"
    for metodo, ruta, _ in operaciones:
        assert _llamar(cliente_admin, metodo, ruta).json()["type"].endswith("/perfil-no-autorizado"), (metodo, ruta)


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("sesion-perfiles:identificador-de-empresa-por-cuenta")
def test_identificador_de_empresa_por_cuenta(cliente_sint_a: Any, cliente_sint_b: Any) -> None:
    a = cliente_sint_a.get(RUTA_SESION)
    b = cliente_sint_b.get(RUTA_SESION)

    assert a.status_code == 200
    assert b.status_code == 200
    assert a.json()["perfil"] == "empresa"
    assert a.json()["empresa_id"] == EMPRESA_SINT_A
    assert b.json()["empresa_id"] == EMPRESA_SINT_B
    assert a.json()["empresa_id"] != b.json()["empresa_id"]


@pytest.mark.fr("FR-33")
@pytest.mark.scenario("sesion-perfiles:escritura-sin-cabecera-csrf")
def test_escritura_sin_cabecera_csrf(cliente_admin: Any) -> None:
    del cliente_admin.headers["X-Requested-With"]

    respuesta = cliente_admin.delete(RUTA_SESION)

    assert respuesta.status_code == 403
    assert respuesta.json()["type"].endswith("/csrf")
    cliente_admin.headers.update(CABECERA_CSRF)
    assert cliente_admin.get(RUTA_SESION).status_code == 200
