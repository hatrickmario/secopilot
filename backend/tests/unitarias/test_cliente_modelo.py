"""Pruebas unitarias del cliente del modelo (EBI-116): ramas que la aceptación no cubre."""

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from secopilot.config import Config
from secopilot.ia.modelo import (
    ClienteGrabador,
    ClienteReproductor,
    ClienteSimulado,
    ClienteValidado,
    FalloModelo,
    PeticionModelo,
    crear_cliente_modelo,
    huella_peticion,
)
from secopilot.ia.umbrales import Umbrales, cargar_umbrales


class Esquema(BaseModel):
    valor: int


def _peticion(sistema: str = "SINT-s") -> PeticionModelo:
    return PeticionModelo(
        prompt_id="SINT-p", version_prompt="v1", sistema=sistema, mensajes=[], esquema=Esquema, parametros={}
    )


def _precios(tmp_path: Path, entrada: str = "1.0") -> Path:
    ruta = tmp_path / "precios.yaml"
    ruta.write_text(
        "modelos:\n  claude-haiku-5-5:\n"
        f"    entrada_mtok: {entrada}\n    salida_mtok: 2.0\n    cache_lectura_mtok: 0.0\n    cache_creacion_mtok: 0.0\n",
        encoding="utf-8",
    )
    return ruta


def test_huella_estable_y_sensible_al_contenido() -> None:
    assert huella_peticion(_peticion()) == huella_peticion(_peticion())
    assert huella_peticion(_peticion()) != huella_peticion(_peticion("otro"))


def test_simulado_acepta_dict_y_se_agota() -> None:
    cliente = ClienteSimulado([{"valor": 1}])
    assert json.loads(cliente.completar(_peticion()).texto) == {"valor": 1}
    with pytest.raises(FalloModelo) as info:
        cliente.completar(_peticion())
    assert info.value.causa == "simulado_agotado"


def test_coste_con_precios_y_sin_precio(tmp_path: Path) -> None:
    con = ClienteValidado(
        ClienteSimulado([{"valor": 1}], tokens=(1_000_000, 1_000_000)), concurrencia_max=1, precios=_precios(tmp_path)
    )
    assert con.completar_json(_peticion()).coste_usd == 3.0
    sin = ClienteValidado(
        ClienteSimulado([{"valor": 1}], modelo="otro"), concurrencia_max=1, precios=_precios(tmp_path)
    )
    assert sin.completar_json(_peticion()).coste_usd is None
    nulo = ClienteValidado(ClienteSimulado([{"valor": 1}]), concurrencia_max=1, precios=_precios(tmp_path, "null"))
    assert nulo.completar_json(_peticion()).coste_usd is None


def test_grabador_acumula_el_reintento_y_el_reproductor_lo_repite(tmp_path: Path) -> None:
    grabaciones = tmp_path / "g"
    grabador = ClienteValidado(
        ClienteGrabador(ClienteSimulado(["no json", {"valor": 2}]), grabaciones),
        concurrencia_max=1,
        precios=_precios(tmp_path),
    )
    assert grabador.completar_json(_peticion()).reintentos == 1
    archivo = next(grabaciones.rglob("*.json"))
    assert len(json.loads(archivo.read_text(encoding="utf-8"))["respuestas"]) == 2
    reproductor = ClienteValidado(ClienteReproductor(grabaciones), concurrencia_max=1, precios=_precios(tmp_path))
    respuesta = reproductor.completar_json(_peticion())
    assert respuesta.datos == {"valor": 2}
    assert respuesta.reintentos == 1


def test_reproductor_sin_segunda_respuesta(tmp_path: Path) -> None:
    grabaciones = tmp_path / "g"
    ClienteValidado(
        ClienteGrabador(ClienteSimulado([{"valor": 2}]), grabaciones), concurrencia_max=1, precios=_precios(tmp_path)
    ).completar_json(_peticion())
    with pytest.raises(FalloModelo) as info:
        ClienteReproductor(grabaciones).completar(_peticion(), 1)
    assert info.value.causa == "grabacion_faltante"


def test_umbrales_del_repositorio() -> None:
    umbrales = cargar_umbrales()
    assert isinstance(umbrales, Umbrales)
    assert umbrales.formatos_admitidos == ["pdf"]
    assert umbrales.modelo_timeout_s == 120


def test_crear_cliente_simulado_y_reproducir(tmp_path: Path) -> None:
    prompts = Path(__file__).resolve().parents[3] / "prompts"
    for tipo in ("simulado", "reproducir"):
        config = Config(cliente_modelo=tipo, prompts_dir=prompts, grabaciones_dir=tmp_path)
        assert crear_cliente_modelo(config) is not None


def test_reintento_suma_el_consumo_de_ambos_intentos(tmp_path: Path) -> None:
    cliente = ClienteValidado(
        ClienteSimulado(["no json", {"valor": 1}], tokens=(100, 50)), concurrencia_max=1, precios=_precios(tmp_path)
    )
    respuesta = cliente.completar_json(_peticion())
    assert respuesta.reintentos == 1
    assert (respuesta.tokens_entrada, respuesta.tokens_salida) == (200, 100)
    assert respuesta.coste_usd == pytest.approx((200 * 1.0 + 100 * 2.0) / 1_000_000)


def test_fallo_lleva_el_consumo_de_ambos_intentos(tmp_path: Path) -> None:
    cliente = ClienteValidado(
        ClienteSimulado(["no json", "tampoco"], tokens=(100, 50)), concurrencia_max=1, precios=_precios(tmp_path)
    )
    with pytest.raises(FalloModelo) as info:
        cliente.completar_json(_peticion())
    assert (info.value.tokens_entrada, info.value.tokens_salida) == (200, 100)
    assert info.value.coste_usd == pytest.approx((200 * 1.0 + 100 * 2.0) / 1_000_000)


def test_fallo_del_crudo_se_anota_en_el_span_y_se_relanza(tmp_path: Path) -> None:
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    cliente = ClienteValidado(ClienteSimulado([]), concurrencia_max=1, precios=_precios(tmp_path))
    cliente._tracer = proveedor.get_tracer("prueba")
    with pytest.raises(FalloModelo) as info:
        cliente.completar_json(_peticion())
    assert info.value.causa == "simulado_agotado"
    (span,) = exportador.get_finished_spans()
    assert span.attributes is not None
    assert span.attributes["causa"] == "simulado_agotado"


def test_crear_cliente_usa_modelo_concurrencia_max_de_umbrales(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from secopilot.ia import modelo as modulo

    umbrales = cargar_umbrales().model_copy(update={"MODELO_CONCURRENCIA_MAX": 2})
    monkeypatch.setattr(modulo, "cargar_umbrales", lambda: umbrales)

    en_curso = 0
    maximo = 0
    cerrojo = threading.Lock()

    class Lento(ClienteSimulado):
        def completar(self, peticion: PeticionModelo, intento: int = 0):  # type: ignore[no-untyped-def]
            nonlocal en_curso, maximo
            with cerrojo:
                en_curso += 1
                maximo = max(maximo, en_curso)
            time.sleep(0.05)
            with cerrojo:
                en_curso -= 1
            return super().completar(peticion, intento)

    monkeypatch.setattr(modulo, "ClienteSimulado", lambda _respuestas: Lento([{"valor": 1}] * 8))
    prompts = Path(__file__).resolve().parents[3] / "prompts"
    cliente = crear_cliente_modelo(Config(cliente_modelo="simulado", prompts_dir=prompts, grabaciones_dir=tmp_path))
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda _: cliente.completar_json(_peticion()), range(6)))
    assert maximo == 2
