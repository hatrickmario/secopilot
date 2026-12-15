"""Pruebas de aceptación: una por FR, con `@pytest.mark.fr("FR-NN")` y `@pytest.mark.scenario` (ADR-007 §8.4).

Un FR que se construye en varios issues tiene una prueba por issue. Cada issue añade sus escenarios y no
modifica los que ya existen.
"""

import importlib
import warnings
from collections.abc import Callable
from typing import Any

import pytest

CABECERA_CSRF = {"X-Requested-With": "secopilot-web"}
CLAVE_ADMIN = "SINT-clave-admin"
CLAVE_SINT_A = "SINT-clave-a"
CLAVE_SINT_B = "SINT-clave-b"
EMPRESA_SINT_A = "00000000-0000-4000-8000-00000000000a"
EMPRESA_SINT_B = "00000000-0000-4000-8000-00000000000b"


def _testclient() -> Any:
    """Importa `TestClient` ignorando solo el aviso de obsolescencia que provoca FastAPI (ver `test_salud.py`)."""
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"The opentelemetry\._logs module is deprecated",
            category=DeprecationWarning,
        )
        from fastapi.testclient import TestClient
    return TestClient


def _montar_rutas_de_perfil(app: Any) -> None:
    """Añade a la app dos rutas de prueba, una `administracion` y otra `empresa`, con la dependencia de producción.

    Mientras ninguna historia declare operaciones de esos perfiles, son las que hacen que las pruebas de 403
    comprueben algo (`design.md`, respuesta 3 de la lectura en frío). Solo usan la interfaz pública de
    `secopilot.api.dependencias`.
    """
    from fastapi import Depends

    dependencias = importlib.import_module("secopilot.api.dependencias")

    def ruta_administracion(_: Any = Depends(dependencias.administracion_actual)) -> dict[str, str]:  # noqa: B008
        return {"ok": "administracion"}

    def ruta_empresa(_: Any = Depends(dependencias.empresa_actual)) -> dict[str, str]:  # noqa: B008
        return {"ok": "empresa"}

    for perfil, funcion in (("administracion", ruta_administracion), ("empresa", ruta_empresa)):
        for metodo in ("get", "post"):
            app.add_api_route(
                f"/api/v1/sint-prueba-{perfil}", funcion, methods=[metodo.upper()], **dependencias.declarar(perfil)
            )


@pytest.fixture
def contenedor() -> Any:
    """`Contenedor.en_memoria()` con las cuentas sintéticas `admin`, `SINT-A` y `SINT-B`.

    Las importaciones van dentro del fixture y no en la colección. Mientras el módulo no exista devuelve `None`:
    los clientes sin sesión siguen usando `crear_app()` y fallan por aserción de comportamiento; los que necesitan
    una cuenta fallan en su inicio de sesión.
    """
    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    instancia = modulo.Contenedor.en_memoria()
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


@pytest.fixture
def nuevo_cliente(contenedor: Any) -> Callable[[], Any]:
    """Fábrica de clientes HTTP nuevos (sin cookies) sobre la app del `contenedor`, con la cabecera CSRF."""

    def crear() -> Any:
        try:
            modulo = importlib.import_module("secopilot.api.app")
        except ImportError as error:
            pytest.fail(f"no se puede importar `secopilot.api.app`: {error}")
        app = modulo.crear_app(contenedor) if contenedor is not None else modulo.crear_app()
        _montar_rutas_de_perfil(app)
        return _testclient()(app, headers=dict(CABECERA_CSRF))

    return crear


@pytest.fixture
def cliente_anonimo(nuevo_cliente: Callable[[], Any]) -> Any:
    return nuevo_cliente()


def _con_sesion(nuevo_cliente: Callable[[], Any], usuario: str, clave: str) -> Any:
    cliente = nuevo_cliente()
    respuesta = cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave})
    assert respuesta.status_code == 200, f"el inicio de sesión de {usuario} devolvió {respuesta.status_code}"
    return cliente


@pytest.fixture
def cliente_admin(nuevo_cliente: Callable[[], Any]) -> Any:
    return _con_sesion(nuevo_cliente, "admin", CLAVE_ADMIN)


@pytest.fixture
def cliente_sint_a(nuevo_cliente: Callable[[], Any]) -> Any:
    return _con_sesion(nuevo_cliente, "SINT-A", CLAVE_SINT_A)


@pytest.fixture
def cliente_sint_b(nuevo_cliente: Callable[[], Any]) -> Any:
    return _con_sesion(nuevo_cliente, "SINT-B", CLAVE_SINT_B)
