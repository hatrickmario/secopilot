"""`ClienteSecopReal` (con `httpx.MockTransport`, sin red) y `ClienteSecopReproductor`."""

import json
from pathlib import Path

import httpx
import pytest

from secopilot.persistencia.secop import ClienteSecopReal, ClienteSecopReproductor, FuenteNoDisponible


def _real(manejador: httpx.MockTransport, **claves: str | None) -> ClienteSecopReal:
    return ClienteSecopReal(claves.get("id"), claves.get("secreto"), transporte=manejador)


def test_la_consulta_es_la_regla_del_spike() -> None:
    peticiones: list[httpx.Request] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return httpx.Response(200, json=[{"entidad": "SINT-"}])

    filas = _real(httpx.MockTransport(responder)).buscar("SINT-001")

    assert filas == [{"entidad": "SINT-"}]
    assert peticiones[0].url.host == "www.datos.gov.co"
    assert peticiones[0].url.path == "/resource/p6dx-8zbt.json"
    assert peticiones[0].url.params["$where"] == "urlproceso.url like '%SINT-001%'"
    assert peticiones[0].url.params["$limit"] == "50"
    assert "authorization" not in peticiones[0].headers


def test_con_las_dos_claves_se_autentica_con_basic() -> None:
    vistas: list[str] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        vistas.append(peticion.headers.get("authorization", ""))
        return httpx.Response(200, json=[])

    _real(httpx.MockTransport(responder), id="SINT-id", secreto="SINT-secreto").buscar("SINT-001")

    assert vistas[0].startswith("Basic ")


@pytest.mark.parametrize("claves", [{"id": "SINT-id"}, {"secreto": "SINT-secreto"}, {"id": "", "secreto": ""}])
def test_con_una_sola_clave_consulta_sin_autenticar(claves: dict[str, str]) -> None:
    vistas: list[str] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        vistas.append(peticion.headers.get("authorization", ""))
        return httpx.Response(200, json=[])

    _real(httpx.MockTransport(responder), **claves).buscar("SINT-001")

    assert vistas == [""]


def test_un_codigo_con_comillas_no_llega_a_la_fuente() -> None:
    def responder(_: httpx.Request) -> httpx.Response:
        raise AssertionError("no debe consultar")

    assert _real(httpx.MockTransport(responder)).buscar("x' OR '1'='1") == []


def test_un_http_de_error_es_fuente_caida_y_no_filtra_las_claves() -> None:
    cliente = _real(httpx.MockTransport(lambda _: httpx.Response(503)), id="SINT-id", secreto="SINT-secreto")

    with pytest.raises(FuenteNoDisponible) as error:
        cliente.buscar("SINT-001")

    assert "SINT-secreto" not in str(error.value)


def test_un_timeout_es_fuente_caida() -> None:
    def responder(peticion: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=peticion)

    with pytest.raises(FuenteNoDisponible):
        _real(httpx.MockTransport(responder)).buscar("SINT-001")


@pytest.mark.parametrize(
    "respuesta",
    [httpx.Response(200, text="no es json"), httpx.Response(200, json={"a": 1}), httpx.Response(200, json=[1, 2])],
)
def test_una_respuesta_que_no_es_una_lista_de_filas_es_fuente_caida(respuesta: httpx.Response) -> None:
    with pytest.raises(FuenteNoDisponible):
        _real(httpx.MockTransport(lambda _: respuesta)).buscar("SINT-001")


def test_el_reproductor_lee_el_archivo_del_codigo(tmp_path: Path) -> None:
    (tmp_path / "SINT-001.json").write_text(json.dumps([{"a": 1}, 5, {"b": 2}]), encoding="utf-8")

    assert ClienteSecopReproductor(tmp_path).buscar("SINT-001") == [{"a": 1}, {"b": 2}]


def test_el_reproductor_sin_archivo_no_devuelve_filas(tmp_path: Path) -> None:
    assert ClienteSecopReproductor(tmp_path).buscar("SINT-NO-EXISTE") == []


def test_el_reproductor_no_sale_del_directorio(tmp_path: Path) -> None:
    (tmp_path.parent / "secreto.json").write_text("[{}]", encoding="utf-8")

    assert ClienteSecopReproductor(tmp_path).buscar("../secreto") == []


@pytest.mark.parametrize("contenido", ["no es json", '{"a": 1}'])
def test_el_reproductor_con_una_grabacion_rota_es_fuente_caida(tmp_path: Path, contenido: str) -> None:
    (tmp_path / "SINT-001.json").write_text(contenido, encoding="utf-8")

    with pytest.raises(FuenteNoDisponible):
        ClienteSecopReproductor(tmp_path).buscar("SINT-001")
