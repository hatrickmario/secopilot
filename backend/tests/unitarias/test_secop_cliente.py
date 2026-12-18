"""`ClienteSecopReal` (con `httpx.MockTransport`, sin red) y `ClienteSecopReproductor`."""

import json
from collections.abc import Iterator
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
    assert peticiones[0].url.params["$order"] == ":id"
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


class _Reloj:
    """Reloj que avanza solo cuando la prueba lo dice: el plazo total no hace esperar 30 s a nadie."""

    def __init__(self) -> None:
        self.ahora = 1000.0

    def __call__(self) -> float:
        return self.ahora


class _CuerpoLento(httpx.SyncByteStream):
    """Cuerpo que entrega un trozo cada `segundos` de reloj simulado: cada fase es rápida, el total no."""

    def __init__(self, reloj: _Reloj, trozos: list[bytes], segundos: float) -> None:
        self._reloj = reloj
        self._trozos = trozos
        self._segundos = segundos
        self.entregados = 0

    def __iter__(self) -> Iterator[bytes]:
        for trozo in self._trozos:
            self._reloj.ahora += self._segundos
            self.entregados += 1
            yield trozo


def _lento(reloj: _Reloj, cuerpo: _CuerpoLento, *, plazo_s: float) -> ClienteSecopReal:
    transporte = httpx.MockTransport(lambda _: httpx.Response(200, stream=cuerpo))
    return ClienteSecopReal(transporte=transporte, reloj=reloj, plazo_s=plazo_s)


def test_un_cuerpo_que_llega_a_cuentagotas_pasa_del_plazo_total_y_es_fuente_caida() -> None:
    reloj = _Reloj()
    cuerpo = _CuerpoLento(reloj, [b"[", b"{}", b",{}", b",{}", b"]"], segundos=10.0)

    with pytest.raises(FuenteNoDisponible, match="plazo"):
        _lento(reloj, cuerpo, plazo_s=30.0).buscar("SINT-001")

    assert cuerpo.entregados == 4  # corta en cuanto se pasa del plazo: no espera al resto


def test_un_cuerpo_dentro_del_plazo_total_se_lee_entero() -> None:
    reloj = _Reloj()
    cuerpo = _CuerpoLento(reloj, [b"[", b'{"a": 1}', b"]"], segundos=5.0)

    assert _lento(reloj, cuerpo, plazo_s=30.0).buscar("SINT-001") == [{"a": 1}]


def test_una_respuesta_que_tarda_en_empezar_pasa_del_plazo_total() -> None:
    reloj = _Reloj()

    def responder(_: httpx.Request) -> httpx.Response:
        reloj.ahora += 31.0  # las fases no pasan su timeout, pero entre todas suman más del plazo
        return httpx.Response(200, json=[])

    cliente = ClienteSecopReal(transporte=httpx.MockTransport(responder), reloj=reloj, plazo_s=30.0)

    with pytest.raises(FuenteNoDisponible, match="plazo"):
        cliente.buscar("SINT-001")


def test_el_plazo_total_se_cuenta_desde_cada_consulta() -> None:
    reloj = _Reloj()
    cuerpo = _CuerpoLento(reloj, [b"[]"], segundos=20.0)
    cliente = _lento(reloj, cuerpo, plazo_s=30.0)

    assert cliente.buscar("SINT-001") == []
    assert cliente.buscar("SINT-001") == []  # la segunda no arrastra los 20 s de la primera


class _FuenteQueTarda(httpx.BaseTransport):
    """Fuente que tarda `segundos` de reloj simulado en empezar a responder (`None`: no responde nunca).

    Respeta el timeout de lectura de la petición como lo haría la red: si la espera lo pasa, el reloj avanza hasta ese
    timeout y la petición acaba en `ReadTimeout`.
    """

    def __init__(self, reloj: _Reloj, segundos: float | None) -> None:
        self._reloj = reloj
        self._segundos = segundos

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        espera_maxima = request.extensions["timeout"]["read"]
        if self._segundos is None or self._segundos > espera_maxima:
            self._reloj.ahora += espera_maxima
            raise httpx.ReadTimeout("sin respuesta", request=request)
        self._reloj.ahora += self._segundos
        return httpx.Response(200, json=[{"a": 1}])


def test_una_fuente_que_tarda_mas_de_10_s_en_empezar_pero_cabe_en_el_plazo_responde() -> None:
    reloj = _Reloj()
    cliente = ClienteSecopReal(transporte=_FuenteQueTarda(reloj, 29.4), reloj=reloj)  # lo que tardó el 16-dic

    assert cliente.buscar("SINT-001") == [{"a": 1}]


def test_una_fuente_que_no_responde_es_fuente_caida_al_acabar_el_plazo_total() -> None:
    reloj = _Reloj()
    cliente = ClienteSecopReal(transporte=_FuenteQueTarda(reloj, None), reloj=reloj)

    with pytest.raises(FuenteNoDisponible):
        cliente.buscar("SINT-001")

    assert reloj.ahora - 1000.0 == 30.0  # espera el plazo total y no más


def test_el_plazo_por_defecto_es_de_30_segundos_y_conectar_no_pasa_de_10() -> None:
    cliente = ClienteSecopReal()

    assert cliente.plazo_s == 30.0
    assert cliente._cliente.timeout.connect == 10.0
    assert cliente._cliente.timeout.read == 30.0  # la fuente puede tardar casi todo el plazo en empezar a responder
    cliente.close()


def test_close_cierra_el_cliente_http() -> None:
    cliente = _real(httpx.MockTransport(lambda _: httpx.Response(200, json=[])))

    cliente.close()

    assert cliente._cliente.is_closed
    cliente.close()  # cerrarlo dos veces no falla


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
