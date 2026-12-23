"""`PATCH` de la ficha (EBI-81): qué valores de JSON se admiten, con el cuerpo tal como llega."""

import warnings
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.servicios.contenedor import Contenedor

CSRF = {"X-Requested-With": "secopilot-web"}
TIPO_JSON = {"Content-Type": "application/json"}


@pytest.fixture
def cliente_y_ruta() -> tuple[Any, str]:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    contenedor = Contenedor.en_memoria()
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    ficha = FichaSecop("SINT-F", None, None, None, None, None, None, None, "https://x/SINT-F")
    licitacion = Licitacion(
        uuid4(), "SINT-F", EstadoLicitacion.borrador, ficha, datetime(2026, 12, 23, tzinfo=UTC), None
    )
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    assert cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": "SINT-clave"}).status_code == 200
    return cliente, f"/api/v1/licitaciones/{licitacion.id}"


def _patch(cliente: Any, ruta: str, campo: str, literal: str) -> Any:
    return cliente.patch(ruta, content=f'{{"{campo}": {literal}}}', headers=TIPO_JSON)


@pytest.mark.parametrize(
    ("literal", "guardado"),
    [
        ("1234567.33", "1234567.33"),
        ("12345678901234567.89", "12345678901234567.89"),
        ("9999999999999999999999", "9999999999999999999999"),
        ("9999999999999999999999.99", "9999999999999999999999.99"),
        ('"9999999999999999999999.99"', "9999999999999999999999.99"),
        ("1.5e3", "1500"),
    ],
)
def test_un_presupuesto_se_guarda_sin_perder_cifras(
    cliente_y_ruta: tuple[Any, str], literal: str, guardado: str
) -> None:
    cliente, ruta = cliente_y_ruta

    respuesta = _patch(cliente, ruta, "presupuesto_oficial", literal)

    assert respuesta.status_code == 200
    assert respuesta.json()["presupuesto_oficial"]["usuario"] == guardado


@pytest.mark.parametrize(
    "literal",
    [
        "100.00000000000000000000000000001",
        '"100.00000000000000000000000000001"',
        "10000000000000000.001",
        "9999999999999999999999.99999999",
        '"9999999999999999999999.99999999"',
        "1E-2000000",
        '"1E-2000000"',
        "NaN",
        "Infinity",
        '"NaN"',
        "true",
    ],
)
def test_un_presupuesto_que_no_es_exacto_da_422(cliente_y_ruta: tuple[Any, str], literal: str) -> None:
    cliente, ruta = cliente_y_ruta

    respuesta = _patch(cliente, ruta, "presupuesto_oficial", literal)

    assert respuesta.status_code == 422
    assert cliente.get(ruta).json()["presupuesto_oficial"]["usuario"] is None


@pytest.mark.parametrize(
    "literal",
    ["1737000000", "1737000000.5", '"1737000000"', '"1737000000.5"', '"-1"', '"2027-01-15"', "true", "[]"],
)
def test_una_fecha_que_no_es_texto_iso_con_zona_da_422(cliente_y_ruta: tuple[Any, str], literal: str) -> None:
    cliente, ruta = cliente_y_ruta

    respuesta = _patch(cliente, ruta, "fecha_cierre", literal)

    assert respuesta.status_code == 422
    assert cliente.get(ruta).json()["fecha_cierre"]["usuario"] is None


def test_una_fecha_en_utc_se_admite(cliente_y_ruta: tuple[Any, str]) -> None:
    cliente, ruta = cliente_y_ruta

    respuesta = _patch(cliente, ruta, "fecha_cierre", '"2027-01-15T22:30:00Z"')

    assert respuesta.status_code == 200
    assert respuesta.json()["fecha_cierre"]["usuario"] == "2027-01-15T22:30:00Z"


def test_un_cuerpo_que_no_es_json_da_422(cliente_y_ruta: tuple[Any, str]) -> None:
    cliente, ruta = cliente_y_ruta

    assert cliente.patch(ruta, content="{", headers=TIPO_JSON).status_code == 422
