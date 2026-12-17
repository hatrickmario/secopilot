"""Unitarias del entorno del harness (EBI-114): órdenes, variables y limpieza con dobles, sin red ni servicios."""

import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any

import httpx
import pytest

from secopilot.harness.cliente import ErrorHarness
from secopilot.harness.entorno import (
    Operaciones,
    Proceso,
    _esperar_salud,
    _nombre_seguro,
    _parar,
    api_existente,
    entorno_propio,
    variables_del_entorno,
)

VARIABLES = {
    "SECOPILOT_BASE_DATOS_URL": "mariadb+pymysql://secopilot:secopilot_dev@127.0.0.1:3306/secopilot",
    "MARIADB_ROOT_PASSWORD": "SINT-root",
    "PATH": "/usr/bin",
}


class ProcesoFalso:
    def __init__(self, vivo: bool = True, lento: bool = False) -> None:
        self.codigo: int | None = None if vivo else 1
        self.lento = lento
        self.llamadas: list[str] = []

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self.llamadas.append("terminate")

    def kill(self) -> None:
        self.llamadas.append("kill")
        self.codigo = -9

    def wait(self, timeout: float | None = None) -> int:
        self.llamadas.append("wait")
        if self.lento and "kill" not in self.llamadas:
            raise subprocess.TimeoutExpired("x", timeout or 0)
        self.codigo = self.codigo or 0
        return self.codigo


class Dobles:
    def __init__(self, falla_en: str | None = None, worker_vivo: bool = True) -> None:
        self.eventos: list[tuple[str, Any]] = []
        self.procesos: list[ProcesoFalso] = []
        self.falla_en = falla_en
        self.worker_vivo = worker_vivo
        self.sueños: list[float] = []

    def _registrar(self, nombre: str, dato: Any) -> None:
        self.eventos.append((nombre, dato))
        if self.falla_en == nombre:
            raise ErrorHarness(f"falla {nombre}")

    def operaciones(self) -> Operaciones:
        def lanzar(orden: Sequence[str], entorno: Mapping[str, str]) -> Proceso:
            self._registrar("lanzar", (list(orden), dict(entorno)))
            proceso = ProcesoFalso(vivo=self.worker_vivo or len(self.procesos) == 0)
            self.procesos.append(proceso)
            return proceso

        return Operaciones(
            ejecutar=lambda orden, entorno: self._registrar("ejecutar", (list(orden), dict(entorno))),
            lanzar=lanzar,
            crear_base=lambda _v, base: self._registrar("crear_base", base),
            borrar_base=lambda _v, base: self._registrar("borrar_base", base),
            borrar_coleccion=lambda _v, nombre: self._registrar("borrar_coleccion", nombre),
            borrar_bucket=lambda _v, nombre: self._registrar("borrar_bucket", nombre),
            puerto_libre=lambda: 5555,
            abrir_http=lambda url: httpx.Client(base_url=url),
            esperar_salud=lambda _h, _p, _d, _l: self._registrar("salud", None),
            sufijo=lambda: "abc123",
            dormir=self.sueños.append,
        )

    def nombres(self) -> list[str]:
        return [n for n, _ in self.eventos]


def test_variables_del_entorno_propio() -> None:
    entorno = variables_del_entorno(VARIABLES, "abc123")
    assert entorno["SECOPILOT_BASE_DATOS_URL"].endswith("@127.0.0.1:3306/secopilot_eval_abc123")
    assert "secopilot_dev@" in entorno["SECOPILOT_BASE_DATOS_URL"]
    assert entorno["SECOPILOT_QDRANT_COLECCION"] == "fragmentos_eval_abc123"
    assert entorno["SECOPILOT_S3_BUCKET"] == "secopilot-eval-abc123"
    assert entorno["SECOPILOT_CLIENTE_MODELO"] == "anthropic"
    assert entorno["SECOPILOT_CLIENTE_SECOP"] == "reproducir"
    assert entorno["PATH"] == "/usr/bin"


def test_el_entorno_propio_construye_las_ordenes_en_orden_y_limpia() -> None:
    dobles = Dobles()
    with entorno_propio(VARIABLES, dobles.operaciones(), intervalo_s=7.0) as api:
        assert str(api.http.base_url) == "http://127.0.0.1:5555"
        assert dobles.nombres() == ["crear_base", "ejecutar", "ejecutar", "lanzar", "lanzar", "salud"]
        ordenes = [dato[0] for nombre, dato in dobles.eventos if nombre in {"ejecutar", "lanzar"}]
        assert ordenes[0][1:] == ["-m", "alembic", "upgrade", "head"]
        assert ordenes[1][1:] == ["-m", "secopilot.api.crear_cuenta", "--desarrollo"]
        assert ordenes[2][0] == sys.executable
        assert ordenes[2][1:] == [
            "-m", "uvicorn", "--factory", "secopilot.api.app:crear_app", "--host", "127.0.0.1", "--port", "5555"
        ]  # fmt: skip
        assert ordenes[3][1:] == ["-m", "secopilot.trabajos.worker"]
        entorno = next(dato[1] for nombre, dato in dobles.eventos if nombre == "lanzar")
        assert entorno["SECOPILOT_BASE_DATOS_URL"].endswith("/secopilot_eval_abc123")
        api.esperar()
        assert dobles.sueños == [7.0]
    assert dobles.nombres()[-3:] == ["borrar_base", "borrar_coleccion", "borrar_bucket"]
    assert [d for n, d in dobles.eventos if n.startswith("borrar")] == [
        "secopilot_eval_abc123",
        "fragmentos_eval_abc123",
        "secopilot-eval-abc123",
    ]
    assert all(p.llamadas == ["terminate", "wait"] for p in dobles.procesos)


@pytest.mark.parametrize("fase", ["crear_base", "ejecutar", "lanzar", "salud"])
def test_si_algo_falla_se_borra_todo_y_se_paran_los_procesos(fase: str) -> None:
    dobles = Dobles(falla_en=fase)
    with pytest.raises(ErrorHarness), entorno_propio(VARIABLES, dobles.operaciones()):
        pytest.fail("no debería llegar al cuerpo")
    assert dobles.nombres()[-3:] == ["borrar_base", "borrar_coleccion", "borrar_bucket"]
    assert all("terminate" in p.llamadas for p in dobles.procesos if p.codigo is None or p.llamadas)


def test_si_el_cuerpo_falla_tambien_se_limpia() -> None:
    dobles = Dobles()
    with pytest.raises(RuntimeError), entorno_propio(VARIABLES, dobles.operaciones()):
        raise RuntimeError("fallo del cuerpo")
    assert dobles.nombres()[-3:] == ["borrar_base", "borrar_coleccion", "borrar_bucket"]


def test_un_borrado_que_falla_no_impide_los_demas(capsys: pytest.CaptureFixture[str]) -> None:
    dobles = Dobles(falla_en="borrar_base")
    with entorno_propio(VARIABLES, dobles.operaciones()):
        pass
    assert dobles.nombres()[-3:] == ["borrar_base", "borrar_coleccion", "borrar_bucket"]
    assert "No se pudo borrar secopilot_eval_abc123: ErrorHarness" in capsys.readouterr().err


def test_si_el_worker_muere_esperar_falla() -> None:
    dobles = Dobles(worker_vivo=False)
    with entorno_propio(VARIABLES, dobles.operaciones()) as api, pytest.raises(ErrorHarness, match="worker"):
        api.esperar()


def test_parar_un_proceso_que_no_termina_lo_mata() -> None:
    lento = ProcesoFalso(lento=True)
    _parar(lento)
    assert lento.llamadas == ["terminate", "wait", "kill", "wait"]
    muerto = ProcesoFalso(vivo=False)
    _parar(muerto)
    assert muerto.llamadas == []


def test_nombre_seguro() -> None:
    assert _nombre_seguro("secopilot_eval_ab12") == "secopilot_eval_ab12"
    with pytest.raises(ErrorHarness):
        _nombre_seguro("x`; DROP DATABASE y")


def _http(manejador: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(base_url="http://x", transport=httpx.MockTransport(manejador))


def test_esperar_salud_reintenta_hasta_200() -> None:
    respuestas: Iterator[httpx.Response | Exception] = iter(
        [httpx.ConnectError("no"), httpx.Response(503), httpx.Response(200)]
    )

    def manejador(_: httpx.Request) -> httpx.Response:
        siguiente = next(respuestas)
        if isinstance(siguiente, httpx.Response):
            return siguiente
        raise siguiente

    sueños: list[float] = []
    _esperar_salud(_http(manejador), ProcesoFalso(), sueños.append, 60.0)
    assert len(sueños) == 2


def test_esperar_salud_falla_si_la_api_termina_o_se_agota() -> None:
    cliente = _http(lambda _: httpx.Response(503))
    with pytest.raises(ErrorHarness, match="terminó al arrancar"):
        _esperar_salud(cliente, ProcesoFalso(vivo=False), lambda _s: None, 60.0)
    with pytest.raises(ErrorHarness, match="agotarse"):
        _esperar_salud(cliente, ProcesoFalso(), lambda _s: None, 0.0)


def test_api_existente_lleva_csrf_y_espera_el_intervalo(monkeypatch: pytest.MonkeyPatch) -> None:
    dormidos: list[float] = []
    monkeypatch.setattr("secopilot.harness.entorno.time.sleep", dormidos.append)
    with api_existente("http://127.0.0.1:9999", intervalo_s=2.5) as api:
        assert api.http.headers["X-Requested-With"] == "secopilot-web"
        assert str(api.http.base_url) == "http://127.0.0.1:9999"
        api.esperar()
    assert dormidos == [2.5]


def test_variables_del_entorno_fija_el_commit_si_falta() -> None:
    assert variables_del_entorno(VARIABLES, "a", commit="abc")["SECOPILOT_COMMIT"] == "abc"
    con = {**VARIABLES, "SECOPILOT_COMMIT": "previo"}
    assert variables_del_entorno(con, "a", commit="abc")["SECOPILOT_COMMIT"] == "previo"
    assert "SECOPILOT_COMMIT" not in variables_del_entorno(VARIABLES, "a")


def test_el_entorno_propio_pone_el_commit_de_git() -> None:
    dobles = Dobles()
    ops = dobles.operaciones()
    ops = Operaciones(**{**ops.__dict__, "commit": lambda: "deadbeef"})
    with entorno_propio(VARIABLES, ops):
        entorno = next(dato[1] for nombre, dato in dobles.eventos if nombre == "lanzar")
        assert entorno["SECOPILOT_COMMIT"] == "deadbeef"


def test_si_git_falla_el_commit_queda_desconocido_y_avisa(capsys: pytest.CaptureFixture[str]) -> None:
    def falla() -> str:
        raise ErrorHarness("git no disponible")

    dobles = Dobles()
    ops = Operaciones(**{**dobles.operaciones().__dict__, "commit": falla})
    with entorno_propio(VARIABLES, ops):
        entorno = next(dato[1] for nombre, dato in dobles.eventos if nombre == "lanzar")
        assert entorno["SECOPILOT_COMMIT"] == "desconocido"
    assert "commit" in capsys.readouterr().err


def test_commit_de_git_real_o_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from secopilot.harness import entorno as modulo

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="abc\n"))
    assert modulo._commit_git() == "abc"

    def falla(*_a: Any, **_k: Any) -> Any:
        raise OSError("sin git")

    monkeypatch.setattr(subprocess, "run", falla)
    with pytest.raises(ErrorHarness):
        modulo._commit_git()


def test_sin_url_de_base_usa_el_valor_por_defecto_de_la_aplicacion() -> None:
    sin_url = {k: v for k, v in VARIABLES.items() if k != "SECOPILOT_BASE_DATOS_URL"}
    entorno = variables_del_entorno(sin_url, "abc123")
    assert entorno["SECOPILOT_BASE_DATOS_URL"] == (
        "mariadb+pymysql://secopilot:secopilot_dev@127.0.0.1:3306/secopilot_eval_abc123"
    )


class CursorFalso:
    def __init__(self, sentencias: list[tuple[str, Any]], falla_en: str | None) -> None:
        self.sentencias = sentencias
        self.falla_en = falla_en

    def __enter__(self) -> "CursorFalso":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, sql: str, parametros: Any = None) -> None:
        self.sentencias.append((sql, parametros))
        if self.falla_en is not None and sql.startswith(self.falla_en):
            raise RuntimeError("SINT fallo de MariaDB")


class ConexionFalsa:
    def __init__(self, falla_en: str | None = None) -> None:
        self.sentencias: list[tuple[str, Any]] = []
        self.falla_en = falla_en

    def __enter__(self) -> "ConexionFalsa":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def cursor(self) -> CursorFalso:
        return CursorFalso(self.sentencias, self.falla_en)


@pytest.mark.parametrize("falla_en", [None, "REVOKE"])
def test_borrar_la_base_retira_el_permiso_y_la_borra(monkeypatch: pytest.MonkeyPatch, falla_en: str | None) -> None:
    from secopilot.harness import entorno

    conexion = ConexionFalsa(falla_en)
    monkeypatch.setattr(entorno, "_conexion_root", lambda _: conexion)
    entorno._borrar_base(VARIABLES, "secopilot_eval_abc123")
    assert conexion.sentencias == [
        ("REVOKE ALL ON `secopilot_eval_abc123`.* FROM %s@'%%'", ("secopilot",)),
        ("DROP DATABASE IF EXISTS `secopilot_eval_abc123`", None),
    ]


def test_crear_la_base_da_permiso_al_usuario_de_la_url(monkeypatch: pytest.MonkeyPatch) -> None:
    from secopilot.harness import entorno

    conexion = ConexionFalsa()
    monkeypatch.setattr(entorno, "_conexion_root", lambda _: conexion)
    entorno._crear_base(VARIABLES, "secopilot_eval_abc123")
    assert conexion.sentencias == [
        ("CREATE DATABASE `secopilot_eval_abc123`", None),
        ("GRANT ALL ON `secopilot_eval_abc123`.* TO %s@'%%'", ("secopilot",)),
    ]


def test_sin_clave_de_root_el_error_es_claro() -> None:
    from secopilot.harness import entorno

    sin_clave = {k: v for k, v in VARIABLES.items() if k != "MARIADB_ROOT_PASSWORD"}
    with pytest.raises(ErrorHarness, match="MARIADB_ROOT_PASSWORD"):
        entorno._conexion_root(sin_clave)
