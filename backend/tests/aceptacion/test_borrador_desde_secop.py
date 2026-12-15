"""Aceptación de borrador de licitación desde SECOP II (EBI-43, change `borrador-desde-secop`).

Caja negra sobre la interfaz pública de `design.md` y la lectura en frío de la DoR. Las respuestas `SINT-` de la
fuente se escriben en un directorio temporal que lee `ClienteSecopReproductor`; la grabación real de S0-07 se copia
de `tests/grabaciones/secop/` sin modificarla. La caída de la fuente usa un `ClienteSecop` de prueba.
"""

import importlib
import json
import shutil
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B

CODIGO_DEMO = "CO1.NTC.10633812"
GRABACIONES = Path(__file__).resolve().parents[1] / "grabaciones" / "secop"
URL_BASE = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="
RUTA_PROCESOS = "/api/v1/secop/procesos"
RUTA_LICITACIONES = "/api/v1/licitaciones"
CODIGOS_SIN_PRECIO = {
    "SINT-PRECIO-AUSENTE": "ausente",
    "SINT-PRECIO-VACIO": "",
    "SINT-PRECIO-NODEFINIDO": "no definido",
}


def _fila(codigo: str, nombre: str, url: str | None = None, **extra: Any) -> dict[str, Any]:
    fila: dict[str, Any] = {
        "entidad": "ENTIDAD SINTETICA DE PRUEBA",
        "id_del_proceso": "SINT-REQ-001",
        "referencia_del_proceso": f"{codigo} (Presentación de oferta)",
        "nombre_del_procedimiento": nombre,
        "descripci_n_del_procedimiento": f"Descripción sintética de {nombre}",
        "fase": "Presentación de oferta",
        "precio_base": "100000000",
        "fecha_de_recepcion_de": "2027-01-15T10:00:00.000",
        "urlproceso": {"url": url or f"{URL_BASE}{codigo}"},
    }
    fila.update(extra)
    return fila


def _escribir(directorio: Path, codigo: str, filas: list[dict[str, Any]]) -> None:
    (directorio / f"{codigo}.json").write_text(json.dumps(filas), encoding="utf-8")


@pytest.fixture
def directorio_secop(tmp_path: Path) -> Path:
    """Directorio de grabaciones: la real de la demo y respuestas `SINT-` construidas aquí."""
    directorio = tmp_path / "secop"
    directorio.mkdir()
    shutil.copy(GRABACIONES / f"{CODIGO_DEMO}.json", directorio / f"{CODIGO_DEMO}.json")
    for codigo, modo in CODIGOS_SIN_PRECIO.items():
        fila = _fila(codigo, f"Proceso {codigo}")
        if modo == "ausente":
            del fila["precio_base"]
        else:
            fila["precio_base"] = modo
        _escribir(directorio, codigo, [fila])
    _escribir(directorio, "SINT-PRECIO-CERO", [_fila("SINT-PRECIO-CERO", "Proceso cero", precio_base="0")])
    _escribir(
        directorio,
        "SINT-ENTIDAD-NODEFINIDO",
        [_fila("SINT-ENTIDAD-NODEFINIDO", "Proceso entidad no definida", entidad="No Definido")],
    )
    _escribir(
        directorio,
        "SINT-VARIAS-001",
        [
            _fila("SINT-VARIAS-001", "Primera ficha SINT"),
            _fila("SINT-VARIAS-001", "Segunda ficha SINT", url=f"{URL_BASE}SINT-VARIAS-001&otra=1"),
            _fila("SINT-VARIAS-0011", "Otro proceso SINT con el código como prefijo"),
        ],
    )
    return directorio


@pytest.fixture
def contenedor(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, directorio_secop: Path) -> Any:
    """`Contenedor.en_memoria()` con el reproductor sobre `directorio_secop`; con `indirect`, otro `ClienteSecop`."""
    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    monkeypatch.setenv("SECOPILOT_CLIENTE_SECOP", "reproducir")
    monkeypatch.setenv("SECOPILOT_GRABACIONES_SECOP_DIR", str(directorio_secop))
    if getattr(request, "param", None) == "caida":
        try:
            instancia = modulo.Contenedor.en_memoria(cliente_secop=_fuente_caida())
        except TypeError as error:
            pytest.fail(f"`Contenedor.en_memoria` debe aceptar `cliente_secop` (design): {error}")
    else:
        instancia = modulo.Contenedor.en_memoria()
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id="00000000-0000-4000-8000-00000000000a")
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id="00000000-0000-4000-8000-00000000000b")
    return instancia


def _fuente_caida() -> Any:
    """`ClienteSecop` de prueba cuyas consultas lanzan `FuenteNoDisponible`, sea cual sea el nombre del método."""
    try:
        secop = importlib.import_module("secopilot.persistencia.secop")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.persistencia.secop`: {error}")

    class FuenteCaida:
        def __getattr__(self, nombre: str) -> Callable[..., Any]:
            def consultar(*_: Any, **__: Any) -> Any:
                raise secop.FuenteNoDisponible("SINT- fuente caída")

            return consultar

    return FuenteCaida()


def _consultar(cliente: Any, codigo: str) -> Any:
    return cliente.get(RUTA_PROCESOS, params={"codigo": codigo})


def _crear(cliente: Any, codigo: str, url_proceso: str) -> Any:
    return cliente.post(RUTA_LICITACIONES, json={"codigo": codigo, "url_proceso": url_proceso})


def _fichas(cliente: Any, codigo: str) -> list[dict[str, Any]]:
    respuesta = _consultar(cliente, codigo)
    assert respuesta.status_code == 200, f"la consulta de {codigo} devolvió {respuesta.status_code}"
    fichas: list[dict[str, Any]] = respuesta.json()["fichas"]
    assert fichas, f"la consulta de {codigo} no devolvió fichas"
    return fichas


def _problema(respuesta: Any, codigo: str) -> None:
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert respuesta.json()["type"] == f"https://secopilot.local/problemas/{codigo}"


def _listado(cliente: Any) -> dict[str, Any]:
    respuesta = cliente.get(RUTA_LICITACIONES)
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["total"] == len(cuerpo["elementos"])
    return cuerpo


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:ficha-del-proceso-de-la-demo")
def test_ficha_del_proceso_de_la_demo(cliente_admin: Any) -> None:
    fichas = _fichas(cliente_admin, CODIGO_DEMO)
    assert len(fichas) == 1
    ficha = fichas[0]
    assert ficha["codigo"] == CODIGO_DEMO
    assert ficha["nombre"].startswith("ADQUISICIÓN DE UN SOFTWARE PARA LA GESTIÓN")
    assert ficha["descripcion"].startswith("ADQUISICIÓN DE UN SOFTWARE")
    assert ficha["referencia"].startswith("SAMC-014-2026")
    assert ficha["entidad"] == "ALCALDIA MUNICIPAL DE CHIA"
    assert ficha["fase"] == "Presentación de oferta"
    assert Decimal(ficha["presupuesto_oficial"]) == Decimal("170000000")
    assert isinstance(ficha["presupuesto_oficial"], str)
    cierre = datetime.fromisoformat(ficha["fecha_cierre"])
    assert cierre.utcoffset() == timedelta(hours=-5)
    assert (cierre.year, cierre.month, cierre.day, cierre.hour, cierre.minute) == (2026, 8, 6, 8, 0)
    assert CODIGO_DEMO in ficha["url"]


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:ficha-del-proceso-de-la-demo")
def test_consulta_solo_para_administracion(cliente_sint_a: Any, cliente_anonimo: Any) -> None:
    assert _consultar(cliente_sint_a, CODIGO_DEMO).status_code == 403
    assert _consultar(cliente_anonimo, CODIGO_DEMO).status_code == 401


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:dato-no-informado")
@pytest.mark.parametrize("codigo", sorted(CODIGOS_SIN_PRECIO))
def test_dato_no_informado_es_nulo(cliente_admin: Any, codigo: str) -> None:
    ficha = _fichas(cliente_admin, codigo)[0]
    assert "presupuesto_oficial" in ficha
    assert ficha["presupuesto_oficial"] is None
    assert ficha["nombre"] == f"Proceso {codigo}"


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:dato-no-informado")
def test_texto_no_definido_es_nulo(cliente_admin: Any) -> None:
    ficha = _fichas(cliente_admin, "SINT-ENTIDAD-NODEFINIDO")[0]
    assert "entidad" in ficha
    assert ficha["entidad"] is None
    assert ficha["nombre"] == "Proceso entidad no definida"


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:dato-no-informado")
def test_un_cero_no_es_dato_no_informado(cliente_admin: Any) -> None:
    ficha = _fichas(cliente_admin, "SINT-PRECIO-CERO")[0]
    assert ficha["presupuesto_oficial"] is not None
    assert Decimal(ficha["presupuesto_oficial"]) == 0


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:codigo-no-encontrado")
def test_codigo_no_encontrado(cliente_admin: Any) -> None:
    respuesta = _consultar(cliente_admin, "SINT-NO-EXISTE-001")
    assert respuesta.status_code == 404
    _problema(respuesta, "proceso-no-encontrado")
    assert _listado(cliente_admin)["total"] == 0


@pytest.mark.fr("FR-28")
@pytest.mark.scenario("borrador-desde-secop:fuente-caida")
@pytest.mark.parametrize("contenedor", [pytest.param("caida", id="fuente-caida")], indirect=True)
def test_fuente_caida(cliente_admin: Any) -> None:
    respuesta = _consultar(cliente_admin, CODIGO_DEMO)
    assert respuesta.status_code == 502
    _problema(respuesta, "fuente-no-disponible")
    assert _listado(cliente_admin)["total"] == 0
    creada = _crear(cliente_admin, CODIGO_DEMO, f"{URL_BASE}{CODIGO_DEMO}")
    assert creada.status_code == 502
    _problema(creada, "fuente-no-disponible")
    assert _listado(cliente_admin)["total"] == 0


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:varias-fichas")
def test_varias_fichas(cliente_admin: Any) -> None:
    fichas = _fichas(cliente_admin, "SINT-VARIAS-001")
    assert [ficha["nombre"] for ficha in fichas] == ["Primera ficha SINT", "Segunda ficha SINT"]
    assert len({ficha["url"] for ficha in fichas}) == 2
    assert _listado(cliente_admin)["total"] == 0
    elegida = fichas[1]
    creada = _crear(cliente_admin, "SINT-VARIAS-001", elegida["url"])
    assert creada.status_code == 201
    assert creada.json()["ficha"]["nombre"] == "Segunda ficha SINT"
    assert _listado(cliente_admin)["total"] == 1


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:borrador-creado")
def test_borrador_creado(cliente_admin: Any) -> None:
    ficha = _fichas(cliente_admin, CODIGO_DEMO)[0]
    respuesta = _crear(cliente_admin, CODIGO_DEMO, ficha["url"])
    assert respuesta.status_code == 201
    licitacion = respuesta.json()
    assert licitacion["codigo"] == CODIGO_DEMO
    assert licitacion["estado"] == "borrador"
    assert licitacion["publicada_en"] is None
    assert licitacion["creada_en"]
    assert licitacion["ficha"]["nombre"] == ficha["nombre"]
    assert Decimal(licitacion["ficha"]["presupuesto_oficial"]) == Decimal("170000000")
    propios = [e for e in _listado(cliente_admin)["elementos"] if e["codigo"] == CODIGO_DEMO]
    assert len(propios) == 1
    assert propios[0]["estado"] == "borrador"
    assert propios[0]["id"] == licitacion["id"]
    assert propios[0]["entidad"] == "ALCALDIA MUNICIPAL DE CHIA"
    detalle = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion['id']}")
    assert detalle.status_code == 200
    assert detalle.json()["estado"] == "borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:borrador-creado")
def test_creacion_con_url_que_la_fuente_no_devuelve(cliente_admin: Any) -> None:
    respuesta = _crear(cliente_admin, CODIGO_DEMO, f"{URL_BASE}SINT-AJENA-999")
    assert respuesta.status_code == 422
    _problema(respuesta, "ficha-no-coincide")
    assert _listado(cliente_admin)["total"] == 0


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:codigo-con-licitacion")
def test_codigo_con_licitacion(cliente_admin: Any) -> None:
    ficha = _fichas(cliente_admin, CODIGO_DEMO)[0]
    primera = _crear(cliente_admin, CODIGO_DEMO, ficha["url"])
    assert primera.status_code == 201
    segunda = _crear(cliente_admin, CODIGO_DEMO, ficha["url"])
    assert segunda.status_code == 200
    assert segunda.json()["id"] == primera.json()["id"]
    listado = _listado(cliente_admin)
    assert listado["total"] == 1
    assert [e["codigo"] for e in listado["elementos"]] == [CODIGO_DEMO]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:borrador-invisible-para-empresas")
def test_borrador_invisible_para_empresas(cliente_admin: Any, cliente_sint_a: Any, cliente_sint_b: Any) -> None:
    ficha = _fichas(cliente_admin, CODIGO_DEMO)[0]
    licitacion = _crear(cliente_admin, CODIGO_DEMO, ficha["url"]).json()
    assert _listado(cliente_admin)["total"] == 1
    for empresa in (cliente_sint_a, cliente_sint_b):
        listado = _listado(empresa)
        assert listado["total"] == 0
        assert listado["elementos"] == []
        assert empresa.get(f"{RUTA_LICITACIONES}/{licitacion['id']}").status_code == 404
    assert cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion['id']}").status_code == 200


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:borrador-creado")
def test_creacion_solo_para_administracion(cliente_admin: Any, cliente_sint_a: Any, cliente_anonimo: Any) -> None:
    url = f"{URL_BASE}{CODIGO_DEMO}"
    prohibida = _crear(cliente_sint_a, CODIGO_DEMO, url)
    assert prohibida.status_code == 403
    assert prohibida.json()["type"].endswith("/perfil-no-autorizado")
    assert _crear(cliente_anonimo, CODIGO_DEMO, url).status_code == 401
    assert _listado(cliente_admin)["total"] == 0


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("borrador-desde-secop:borrador-invisible-para-empresas")
def test_lectura_sin_sesion_es_401(cliente_admin: Any, cliente_anonimo: Any) -> None:
    ficha = _fichas(cliente_admin, CODIGO_DEMO)[0]
    licitacion = _crear(cliente_admin, CODIGO_DEMO, ficha["url"]).json()
    assert cliente_anonimo.get(RUTA_LICITACIONES).status_code == 401
    assert cliente_anonimo.get(f"{RUTA_LICITACIONES}/{licitacion['id']}").status_code == 401
