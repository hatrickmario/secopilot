"""Aceptación de corregir la ficha de la licitación (EBI-81, change `corregir-ficha`).

Caja negra sobre la interfaz pública de `design.md` y las respuestas de la lectura en frío. El borrador sale de la
grabación real de `CO1.NTC.10633812`; el dato no informado, de un `ClienteSecop` de prueba que devuelve la fila de
`SINT-HUMO-001` sin la fecha de cierre (`tasks.md`). No se modifica ninguna grabación.
"""

import importlib
import json
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from tests.aceptacion.conftest import (
    CLAVE_ADMIN,
    CLAVE_SINT_A,
    CLAVE_SINT_B,
    EMPRESA_SINT_A,
    EMPRESA_SINT_B,
    licitacion_con_requisitos,
)
from tests.rutas import RAIZ

RUTA_LICITACIONES = "/api/v1/licitaciones"
CODIGO_DEMO = "CO1.NTC.10633812"
CODIGO_SIN_FECHA = "SINT-HUMO-001"
CIERRE_FUENTE = "2026-08-06T08:00:00-05:00"
PRESUPUESTO_FUENTE = Decimal("170000000")
CIERRE_CORREGIDO = "2027-01-15T17:30:00-05:00"
PRESUPUESTO_CORREGIDO = "1234567.33"
CAMPOS = ("fecha_cierre", "presupuesto_oficial")


class _FuenteSinFecha:
    """`ClienteSecop` de prueba: la fila grabada de `SINT-HUMO-001` sin el campo de la fecha de cierre."""

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        ruta = RAIZ / "backend" / "tests" / "grabaciones" / "secop" / f"{CODIGO_SIN_FECHA}.json"
        filas: list[dict[str, Any]] = json.loads(ruta.read_text(encoding="utf-8"))
        for fila in filas:
            del fila["fecha_de_recepcion_de"]
        return filas


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria; con `indirect`, `sin_fecha` cambia la fuente y `publicable` registra las etapas."""
    modulo = importlib.import_module("secopilot.servicios.contenedor")
    variante = getattr(request, "param", None)
    if variante == "sin_fecha":
        instancia = modulo.Contenedor.en_memoria(cliente_secop=_FuenteSinFecha())
    elif variante == "publicable":
        instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion", "indexacion"})
    else:
        instancia = modulo.Contenedor.en_memoria()
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _borrador(cliente: Any, codigo: str = CODIGO_DEMO) -> dict[str, Any]:
    consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": codigo})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente.post(
        RUTA_LICITACIONES, json={"codigo": codigo, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    cuerpo: dict[str, Any] = creada.json()
    return cuerpo


def _detalle(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}")
    assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _patch(cliente: Any, licitacion_id: str, cuerpo: dict[str, Any]) -> Any:
    return cliente.patch(f"{RUTA_LICITACIONES}/{licitacion_id}", json=cuerpo)


def _corregir(cliente: Any, licitacion_id: str, cuerpo: dict[str, Any]) -> dict[str, Any]:
    respuesta = _patch(cliente, licitacion_id, cuerpo)
    assert respuesta.status_code == 200, f"el PATCH {cuerpo} devolvió {respuesta.status_code}"
    corregida: dict[str, Any] = respuesta.json()
    assert corregida["id"] == licitacion_id
    return corregida


def _valores(licitacion: dict[str, Any], campo: str) -> dict[str, Any]:
    assert campo in licitacion, f"`Licitacion` no trae `{campo}`"
    valores: dict[str, Any] = licitacion[campo]
    assert set(valores) == {"sistema", "usuario", "efectivo"}
    return valores


def _fecha(valor: Any) -> tuple[datetime, timedelta | None]:
    """El instante y el desfase: comparar solo los `datetime` daría por iguales dos zonas distintas."""
    assert isinstance(valor, str), f"la fecha debe venir como texto, no {valor!r}"
    fecha = datetime.fromisoformat(valor)
    return fecha, fecha.utcoffset()


def _importe(valor: Any) -> Decimal:
    assert isinstance(valor, str), f"el presupuesto se serializa como cadena, no {valor!r}"
    return Decimal(valor)


def _resumen(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    respuesta = cliente.get(RUTA_LICITACIONES)
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    propios = [e for e in respuesta.json()["elementos"] if e["id"] == licitacion_id]
    assert len(propios) == 1
    resumen: dict[str, Any] = propios[0]
    return resumen


def _problema(respuesta: Any, estado: int, codigo: str) -> None:
    assert respuesta.status_code == estado, f"se esperaba {estado} y llegó {respuesta.status_code}"
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert respuesta.json()["type"] == f"https://secopilot.local/problemas/{codigo}"


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:ficha-con-tres-valores")
def test_ficha_con_tres_valores(cliente_admin: Any) -> None:
    creada = _borrador(cliente_admin)
    for licitacion in (creada, _detalle(cliente_admin, creada["id"])):
        cierre = _valores(licitacion, "fecha_cierre")
        assert _fecha(cierre["sistema"]) == _fecha(CIERRE_FUENTE)
        assert cierre["usuario"] is None
        assert cierre["efectivo"] == cierre["sistema"]
        presupuesto = _valores(licitacion, "presupuesto_oficial")
        assert _importe(presupuesto["sistema"]) == PRESUPUESTO_FUENTE
        assert presupuesto["usuario"] is None
        assert presupuesto["efectivo"] == presupuesto["sistema"]
    assert _fecha(_resumen(cliente_admin, creada["id"])["fecha_cierre"]) == _fecha(CIERRE_FUENTE)


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:corregir-el-presupuesto")
def test_corregir_el_presupuesto(cliente_admin: Any) -> None:
    creada = _borrador(cliente_admin)
    corregida = _corregir(cliente_admin, creada["id"], {"presupuesto_oficial": "185000000.50"})
    consultada = _detalle(cliente_admin, creada["id"])
    for licitacion in (corregida, consultada):
        presupuesto = _valores(licitacion, "presupuesto_oficial")
        assert _importe(presupuesto["sistema"]) == PRESUPUESTO_FUENTE
        assert _importe(presupuesto["usuario"]) == Decimal("185000000.50")
        assert presupuesto["efectivo"] == presupuesto["usuario"]
        # El campo ausente del cuerpo no cambia y `ficha` sigue siendo lo que dio SECOP II.
        cierre = _valores(licitacion, "fecha_cierre")
        assert cierre["usuario"] is None
        assert _fecha(cierre["efectivo"]) == _fecha(CIERRE_FUENTE)
        assert licitacion["ficha"] == creada["ficha"]
    assert consultada["presupuesto_oficial"] == corregida["presupuesto_oficial"]

    otra = _corregir(cliente_admin, creada["id"], {"presupuesto_oficial": "0.01"})
    assert _importe(_valores(otra, "presupuesto_oficial")["efectivo"]) == Decimal("0.01")


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:corregir-el-presupuesto")
@pytest.mark.parametrize(
    "cuerpo",
    [
        pytest.param({}, id="sin-campos"),
        pytest.param({"presupuesto_oficial": "0"}, id="presupuesto-cero"),
        pytest.param({"presupuesto_oficial": "-1"}, id="presupuesto-negativo"),
        pytest.param({"presupuesto_oficial": "100.001"}, id="tres-decimales"),
        pytest.param({"fecha_cierre": "2027-02-01T09:00:00"}, id="fecha-sin-zona"),
        pytest.param({"presupuesto_oficial": "0", "fecha_cierre": "2027-02-01T09:00:00-05:00"}, id="una-valida"),
        pytest.param({"presupuesto_oficial": "5", "fecha_cierre": "2027-02-01T09:00:00"}, id="la-otra-valida"),
    ],
)
def test_correccion_invalida_no_cambia_nada(cliente_admin: Any, cuerpo: dict[str, Any]) -> None:
    licitacion_id = _borrador(cliente_admin)["id"]
    _corregir(
        cliente_admin, licitacion_id, {"presupuesto_oficial": PRESUPUESTO_CORREGIDO, "fecha_cierre": CIERRE_CORREGIDO}
    )
    antes = _detalle(cliente_admin, licitacion_id)

    respuesta = _patch(cliente_admin, licitacion_id, cuerpo)

    assert respuesta.status_code == 422, f"el PATCH {cuerpo} devolvió {respuesta.status_code}"
    assert _detalle(cliente_admin, licitacion_id) == antes


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:corregir-el-presupuesto")
def test_corregir_una_licitacion_que_no_existe(cliente_admin: Any) -> None:
    respuesta = _patch(cliente_admin, str(uuid.uuid4()), {"presupuesto_oficial": PRESUPUESTO_CORREGIDO})
    _problema(respuesta, 404, "licitacion-no-encontrada")


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:corregir-el-presupuesto")
def test_corregir_es_solo_de_administracion(cliente_admin: Any, cliente_sint_a: Any, cliente_anonimo: Any) -> None:
    licitacion_id = _borrador(cliente_admin)["id"]
    antes = _detalle(cliente_admin, licitacion_id)
    cuerpo = {"presupuesto_oficial": PRESUPUESTO_CORREGIDO}

    _problema(_patch(cliente_sint_a, licitacion_id, cuerpo), 403, "perfil-no-autorizado")
    assert _patch(cliente_anonimo, licitacion_id, cuerpo).status_code == 401
    assert _detalle(cliente_admin, licitacion_id) == antes


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:dato-no-informado")
@pytest.mark.parametrize("contenedor", [pytest.param("sin_fecha", id="sin-fecha")], indirect=True)
def test_dato_no_informado(cliente_admin: Any) -> None:
    creada = _borrador(cliente_admin, CODIGO_SIN_FECHA)
    licitacion_id = creada["id"]
    assert creada["ficha"]["fecha_cierre"] is None
    assert _valores(creada, "fecha_cierre") == {"sistema": None, "usuario": None, "efectivo": None}
    assert _resumen(cliente_admin, licitacion_id)["fecha_cierre"] is None

    # Corregir solo el presupuesto no supone ninguna fecha.
    otra = _corregir(cliente_admin, licitacion_id, {"presupuesto_oficial": PRESUPUESTO_CORREGIDO})
    assert _valores(otra, "fecha_cierre") == {"sistema": None, "usuario": None, "efectivo": None}

    corregida = _corregir(cliente_admin, licitacion_id, {"fecha_cierre": CIERRE_CORREGIDO})
    for licitacion in (corregida, _detalle(cliente_admin, licitacion_id)):
        cierre = _valores(licitacion, "fecha_cierre")
        assert cierre["sistema"] is None
        assert _fecha(cierre["usuario"]) == _fecha(CIERRE_CORREGIDO)
        assert cierre["efectivo"] == cierre["usuario"]
        assert licitacion["ficha"]["fecha_cierre"] is None
    assert _fecha(_resumen(cliente_admin, licitacion_id)["fecha_cierre"]) == _fecha(CIERRE_CORREGIDO)

    borrada = _corregir(cliente_admin, licitacion_id, {"fecha_cierre": None})
    assert _valores(borrada, "fecha_cierre") == {"sistema": None, "usuario": None, "efectivo": None}


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:volver-al-valor-de-la-fuente")
def test_volver_al_valor_de_la_fuente(cliente_admin: Any) -> None:
    creada = _borrador(cliente_admin)
    licitacion_id = creada["id"]
    corregida = _corregir(
        cliente_admin, licitacion_id, {"presupuesto_oficial": PRESUPUESTO_CORREGIDO, "fecha_cierre": CIERRE_CORREGIDO}
    )

    # `null` borra solo ese valor; el campo ausente se queda como estaba.
    sin_presupuesto = _corregir(cliente_admin, licitacion_id, {"presupuesto_oficial": None})
    for licitacion in (sin_presupuesto, _detalle(cliente_admin, licitacion_id)):
        assert _valores(licitacion, "presupuesto_oficial") == _valores(creada, "presupuesto_oficial")
        assert _valores(licitacion, "fecha_cierre") == _valores(corregida, "fecha_cierre")

    sin_fecha = _corregir(cliente_admin, licitacion_id, {"fecha_cierre": None})
    for licitacion in (sin_fecha, _detalle(cliente_admin, licitacion_id)):
        for campo in CAMPOS:
            valores = _valores(licitacion, campo)
            assert valores["usuario"] is None
            assert valores["efectivo"] == valores["sistema"]
            assert valores == _valores(creada, campo)
    assert _fecha(_resumen(cliente_admin, licitacion_id)["fecha_cierre"]) == _fecha(CIERRE_FUENTE)


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:decimales-y-zona-sin-perdida")
@pytest.mark.parametrize(
    ("presupuesto", "cierre"),
    [
        pytest.param(PRESUPUESTO_CORREGIDO, CIERRE_CORREGIDO, id="bogota"),
        pytest.param("98765432109876.99", "2027-01-15T23:45:30+05:30", id="otro-desfase"),
    ],
)
def test_decimales_y_zona_sin_perdida(cliente_admin: Any, presupuesto: str, cierre: str) -> None:
    creada = _borrador(cliente_admin)
    corregida = _corregir(cliente_admin, creada["id"], {"presupuesto_oficial": presupuesto, "fecha_cierre": cierre})

    for licitacion in (corregida, _detalle(cliente_admin, creada["id"])):
        valores = _valores(licitacion, "presupuesto_oficial")
        assert valores["usuario"] == presupuesto
        assert valores["efectivo"] == presupuesto
        fechas = _valores(licitacion, "fecha_cierre")
        assert _fecha(fechas["usuario"]) == _fecha(cierre)
        assert _fecha(fechas["efectivo"]) == _fecha(cierre)
        assert licitacion["ficha"] == creada["ficha"]
    assert _fecha(_resumen(cliente_admin, creada["id"])["fecha_cierre"]) == _fecha(cierre)


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("corregir-ficha:ficha-de-una-licitacion-publicada")
@pytest.mark.parametrize("contenedor", [pytest.param("publicable", id="publicable")], indirect=True)
def test_ficha_de_una_licitacion_publicada(contenedor: Any, cliente_admin: Any, cliente_sint_a: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, True])
    _corregir(cliente_admin, licitacion_id, {"presupuesto_oficial": PRESUPUESTO_CORREGIDO})
    _corregir(cliente_admin, licitacion_id, {"fecha_cierre": CIERRE_CORREGIDO})
    publicada = cliente_admin.post(f"{RUTA_LICITACIONES}/{licitacion_id}/publicar")
    assert publicada.status_code == 200, f"la publicación devolvió {publicada.status_code}"
    antes = _detalle(cliente_admin, licitacion_id)

    for cuerpo in (
        {"presupuesto_oficial": "1"},
        {"fecha_cierre": "2028-01-01T00:00:00-05:00"},
        {"presupuesto_oficial": None, "fecha_cierre": None},
    ):
        _problema(_patch(cliente_admin, licitacion_id, cuerpo), 409, "licitacion-publicada")
        assert _detalle(cliente_admin, licitacion_id) == antes

    vista = _detalle(cliente_sint_a, licitacion_id)
    presupuesto = _valores(vista, "presupuesto_oficial")
    assert _importe(presupuesto["sistema"]) == PRESUPUESTO_FUENTE
    assert presupuesto["usuario"] == PRESUPUESTO_CORREGIDO
    assert presupuesto["efectivo"] == PRESUPUESTO_CORREGIDO
    cierre = _valores(vista, "fecha_cierre")
    assert _fecha(cierre["sistema"]) == _fecha(CIERRE_FUENTE)
    assert _fecha(cierre["usuario"]) == _fecha(CIERRE_CORREGIDO)
    assert _fecha(cierre["efectivo"]) == _fecha(CIERRE_CORREGIDO)
    assert _fecha(_resumen(cliente_sint_a, licitacion_id)["fecha_cierre"]) == _fecha(CIERRE_CORREGIDO)
    _problema(_patch(cliente_sint_a, licitacion_id, {"presupuesto_oficial": "1"}), 403, "perfil-no-autorizado")
