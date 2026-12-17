"""Unitarias de `harness.eval`, `harness.informe` y `harness.cliente` (EBI-114), sin red ni servicios."""

from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest

from secopilot.harness import eval as harness_eval
from secopilot.harness.cliente import ClienteApi, ErrorHarness
from secopilot.harness.informe import markdown


def _datos(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "proceso": "SINT-X",
        "fecha": "2026-12-17",
        "entorno_compartido": False,
        "procedencia": {"commit": "c0", "modelos": [], "prompts": {}, "hash_prompts": "h", "parametros": {}},
        "repeticiones": [
            {
                "paginas": 2,
                "propuestas": 1,
                "guardados": 1,
                "descartados": 0,
                "paginas_sin_extraer": None,
                "por_estado": {},
                "etapas": [],
                "duracion_s": None,
                "tokens_entrada": 0,
                "tokens_salida": 0,
                "coste_usd": None,
            }
        ],
        "gold": None,
        "coincidencia": None,
    }
    return {**base, **cambios}


def test_markdown_sin_datos_dice_lo_que_falta() -> None:
    texto = markdown(_datos())
    assert "falta el gold" in texto
    assert "no medida" in texto
    for esperado in ("sin dato", "sin precio", "sin validación"):
        assert esperado in texto
    assert "compartieron entorno" not in texto


def test_markdown_con_entorno_compartido_gold_y_coincidencia() -> None:
    gold = {
        "tramo": [1, 2],
        "anotados": 0,
        "propuestas": 0,
        "emparejados": 0,
        "precision": None,
        "recall": 0.5,
        "exactitud_tipo": None,
        "exactitud_categoria": None,
        "validadas": 0,
        "pendientes": 0,
        "validadas_sin_anotado": 0,
    }
    coincidencia = {"emparejadas": 4, "coinciden": 3, "proporcion": 0.75}
    texto = markdown(_datos(entorno_compartido=True, gold=gold, coincidencia=coincidencia))
    assert "no es independiente" in texto
    for ausente in ("falta el gold", "no medida"):
        assert ausente not in texto
    for presente in ("50.0 %", "75.0 %", "sin datos"):
        assert presente in texto


@pytest.mark.parametrize(
    "argv",
    [
        ["--humo", "--pliego", "p.pdf"],
        ["--humo", "--api", "http://x"],
        ["--pliego", "p.pdf"],
        ["--proceso", "X"],
        ["--proceso", "X", "--pliego", "p.pdf", "--repeticiones", "0"],
        ["--proceso", "X", "--pliego", "p.pdf", "--tramo", "1-2"],
        ["--proceso", "X", "--pliego", "p.pdf", "--gold", "g.json"],
        ["--proceso", "X", "--pliego", "p.pdf", "--gold", "g.json", "--tramo", "3-1"],
        ["--proceso", "X", "--pliego", "p.pdf", "--gold", "g.json", "--tramo", "a"],
    ],
)
def test_argumentos_invalidos(argv: list[str], tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        harness_eval.ejecutar([*argv, "--salida", str(tmp_path)], variables={"SECOPILOT_CLAVE_ADMIN": "x"})


def test_humo_fija_proceso_y_repeticiones() -> None:
    args = harness_eval._argumentos(
        [
            "--humo",
            "--api",
            "http://x",
            "--pliego",
            "p.pdf",
            "--salida",
            "s",
            "--proceso",
            "OTRO",
            "--repeticiones",
            "5",
        ]
    )
    assert (args.proceso, args.repeticiones, args.gold, args.tramo) == ("SINT-HUMO-001", 2, None, None)


def test_sin_clave_de_administracion_falla(tmp_path: Path) -> None:
    with pytest.raises(ErrorHarness, match="SECOPILOT_CLAVE_ADMIN"):
        harness_eval.ejecutar(["--proceso", "X", "--pliego", "p.pdf", "--salida", str(tmp_path)], variables={})


def test_main_ok(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(harness_eval, "ejecutar", lambda argv: tmp_path / "i.md")
    assert harness_eval.main(["x"]) == 0
    assert capsys.readouterr().out.strip() == str(tmp_path / "i.md")


def test_main_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def falla(argv: Any) -> Path:
        raise ErrorHarness("roto")

    monkeypatch.setattr(harness_eval, "ejecutar", falla)
    assert harness_eval.main(["x"]) == 1
    assert "roto" in capsys.readouterr().err


def test_tramo_valido() -> None:
    assert harness_eval._tramo("3-9") == (3, 9)


def _cliente(manejador: Any) -> ClienteApi:
    return ClienteApi(httpx.Client(base_url="http://x", transport=httpx.MockTransport(manejador)))


def test_el_cliente_falla_con_un_estado_inesperado() -> None:
    cliente = _cliente(lambda _: httpx.Response(401))
    with pytest.raises(ErrorHarness, match="iniciar sesión: la API respondió 401"):
        cliente.iniciar_sesion("admin", "x")


def test_el_cliente_sin_fichas_falla() -> None:
    cliente = _cliente(lambda _: httpx.Response(200, json={"fichas": []}))
    with pytest.raises(ErrorHarness, match="fichas"):
        cliente.url_de_la_ficha("X")


def _subida(guardados: list[Any], causas: list[str]) -> httpx.Response:
    rechazados = [{"nombre": "p.pdf", "causa": c} for c in causas]
    return httpx.Response(201, json={"guardados": guardados, "rechazados": rechazados})


def test_adjuntar_rechazado_por_otra_causa_falla() -> None:
    cliente = _cliente(lambda _: _subida([], ["formato_no_admitido"]))
    with pytest.raises(ErrorHarness, match="se rechazó"):
        cliente.adjuntar(uuid4(), "p.pdf", b"x")


def test_adjuntar_duplicado_sin_huella_en_el_listado_falla() -> None:
    def manejador(peticion: httpx.Request) -> httpx.Response:
        if peticion.method == "POST":
            return _subida([], ["duplicado"])
        return httpx.Response(200, json={"elementos": [], "total": 0})

    with pytest.raises(ErrorHarness, match="duplicado"):
        _cliente(manejador).adjuntar(uuid4(), "p.pdf", b"x")


def _cliente_con_documento(estado: str, causa: str | None) -> Any:
    from types import SimpleNamespace

    documento = SimpleNamespace(id=uuid4(), estado=SimpleNamespace(value=estado), causa_fallo=causa)
    return SimpleNamespace(documentos=lambda _licitacion: [documento]), documento


@pytest.mark.parametrize("estado", ["error_lectura", "sin_clasificar", "extraccion_fallida", "indexacion_fallida"])
@pytest.mark.parametrize("causa", [None, "boom"])
def test_un_estado_terminal_que_no_es_procesado_falla_con_o_sin_causa(estado: str, causa: str | None) -> None:
    cliente, documento = _cliente_con_documento(estado, causa)
    with pytest.raises(ErrorHarness, match=estado):
        harness_eval._documento_procesado(cliente, uuid4(), documento.id)()


@pytest.mark.parametrize("estado", ["en_cola", "en_procesamiento"])
def test_un_estado_en_curso_sigue_esperando(estado: str) -> None:
    cliente, documento = _cliente_con_documento(estado, None)
    assert harness_eval._documento_procesado(cliente, uuid4(), documento.id)() is None


def test_procesado_devuelve_el_documento() -> None:
    cliente, documento = _cliente_con_documento("procesado", None)
    assert harness_eval._documento_procesado(cliente, uuid4(), documento.id)() is documento


def test_markdown_con_entorno_compartido_y_sin_coincidencia_explica_por_que() -> None:
    texto = markdown(_datos(entorno_compartido=True, coincidencia=None))
    assert "misma ejecución" in texto
    assert "no se mide" in texto


def test_en_modo_compartido_la_coincidencia_no_se_mide(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import json
    from contextlib import contextmanager

    from secopilot.harness.entorno import Api

    @contextmanager
    def abrir() -> Any:
        yield Api(http=httpx.Client(), esperar=lambda: None)

    monkeypatch.setattr(harness_eval, "_repetir", lambda *_a: _repeticion_falsa())
    pliego = tmp_path / "p.pdf"
    pliego.write_bytes(b"x")
    for extra, compartido in (([], False), (["--api", "http://x"], True)):
        salida = tmp_path / str(compartido)
        ruta = harness_eval.ejecutar(
            ["--proceso", "X", "--pliego", str(pliego), "--salida", str(salida), *extra],
            abrir_api=abrir,
            variables={"SECOPILOT_CLAVE_ADMIN": "x"},
        )
        datos = json.loads(ruta.with_suffix(".json").read_text(encoding="utf-8"))
        assert datos["entorno_compartido"] is compartido
        assert (datos["coincidencia"] is None) is compartido
        assert len(datos["repeticiones"]) == 2


def _repeticion_falsa() -> Any:
    from secopilot.harness.emparejamiento import Elemento
    from secopilot.harness.informe import Repeticion

    class Ej:
        commit = "c"
        modelos: list[str] = []  # noqa: RUF012
        prompts: dict[str, str] = {}  # noqa: RUF012
        hash_prompts = "h"
        parametros: dict[str, str] = {}  # noqa: RUF012
        etapas: list[Any] = []  # noqa: RUF012
        fin = inicio = duracion_s = None
        tokens_entrada = tokens_salida = 0
        coste_usd = None

    elemento = Elemento(id="1", pagina=1, texto="t", orden=0, tipo="a", categoria="b")
    return Repeticion(1, 0, None, [elemento], {}, Ej())  # type: ignore[arg-type]
