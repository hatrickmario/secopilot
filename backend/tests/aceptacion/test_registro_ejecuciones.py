"""Aceptación de `registro-ejecuciones` (EBI-133, infraestructura, sin FR).

Caja negra sobre `## Public interface` y la lectura en frío de la DoR del change. La etapa de prueba se registra
desde cada prueba; el modelo es un `ClienteSimulado` con precios en `tmp_path`; los spans se leen de un
`InMemorySpanExporter`. Todas las importaciones del código nuevo van dentro de las pruebas o fixtures.
"""

import importlib
import inspect
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import BaseModel

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

CODIGO_DEMO = "CO1.NTC.10633812"
GRABACIONES = Path(__file__).resolve().parents[1] / "grabaciones" / "secop"
URL_PROCESO = f"https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID={CODIGO_DEMO}"
OWNER_ID = uuid.UUID("00000000-0000-4000-8000-0000000000f0")
DOC_1 = uuid.UUID("00000000-0000-4000-8000-0000000000d1")
DOC_2 = uuid.UUID("00000000-0000-4000-8000-0000000000d2")
COMMIT = "SINT-commit"
MODELO = "claude-haiku-5-5"
PROMPT_ID = "SINT-prompt"
VERSION_PROMPT = "SINT-v1"
PRECIOS_FECHA = "2026-11-30"
TEXTO_DOCUMENTO = "SINT-texto-confidencial-del-documento-7f3a"
TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
SPAN_ID = "b7ad6b7169203331"
TRACEPARENT = f"00-{TRACE_ID}-{SPAN_ID}-01"
# Por llamada del `ClienteSimulado`: 100 tokens de entrada y 50 de salida; precios por millón de tokens.
COSTE_POR_LLAMADA = (100 * 1.0 + 50 * 5.0) / 1_000_000


class EsquemaSint(BaseModel):
    veredicto: str


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


@pytest.fixture
def exportador() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def contenedor(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exportador: InMemorySpanExporter) -> Any:
    """`Contenedor.en_memoria` con la etapa `extraccion`, un `TracerProvider` en memoria y el modelo simulado."""
    modulo = _importar("secopilot.servicios.contenedor")
    secop = tmp_path / "secop"
    secop.mkdir()
    (secop / f"{CODIGO_DEMO}.json").write_bytes((GRABACIONES / f"{CODIGO_DEMO}.json").read_bytes())
    monkeypatch.setenv("SECOPILOT_CLIENTE_SECOP", "reproducir")
    monkeypatch.setenv("SECOPILOT_GRABACIONES_SECOP_DIR", str(secop))
    monkeypatch.setenv("SECOPILOT_COMMIT", COMMIT)
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    if _acepta_tracer(modulo):
        instancia = modulo.Contenedor.en_memoria(etapas={"extraccion"}, tracer_provider=proveedor)
    else:
        instancia = modulo.Contenedor.en_memoria(etapas={"extraccion"})
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _acepta_tracer(modulo: Any) -> bool:
    return "tracer_provider" in inspect.signature(modulo.Contenedor.en_memoria).parameters


def _poner_modelo(contenedor: Any, tmp_path: Path, respuestas: int) -> None:
    precios = tmp_path / "precios.yaml"
    precios.write_text(
        f"fecha: '{PRECIOS_FECHA}'\nmoneda: USD\nmodelos:\n  {MODELO}:\n    entrada_mtok: 1.0\n"
        "    salida_mtok: 5.0\n    cache_lectura_mtok: 0.1\n    cache_creacion_mtok: 1.25\n",
        encoding="utf-8",
    )
    modelo = _importar("secopilot.ia.modelo")
    simulado = modelo.ClienteSimulado([{"veredicto": "SINT-ok"} for _ in range(respuestas)])
    contenedor.cliente_modelo = modelo.ClienteValidado(simulado, concurrencia_max=2, precios=precios)


def _peticion(sistema: str = "SINT-sistema") -> Any:
    return _importar("secopilot.ia.modelo").PeticionModelo(
        modelo=MODELO,
        prompt_id=PROMPT_ID,
        version_prompt=VERSION_PROMPT,
        sistema=sistema,
        mensajes=[],
        esquema=EsquemaSint,
        parametros={"max_tokens": 256, "temperature": 0.0},
    )


def _registrar(contenedor: Any, funcion: Callable[[Any, Any], None]) -> None:
    modulo = _importar("secopilot.servicios.contenedor")
    assert _acepta_tracer(modulo), "`Contenedor.en_memoria` debe aceptar `tracer_provider` (design, resp. 6)"
    _importar("secopilot.trabajos.etapas").registrar_etapa(contenedor.etapas, "extraccion", funcion)


def _crear_licitacion(cliente: Any) -> str:
    respuesta = cliente.post("/api/v1/licitaciones", json={"codigo": CODIGO_DEMO, "url_proceso": URL_PROCESO})
    assert respuesta.status_code == 201, f"crear la licitación devolvió {respuesta.status_code}"
    identificador: str = respuesta.json()["id"]
    return identificador


def _encolar(contenedor: Any, licitacion_id: str, unidad_id: uuid.UUID, **extra: Any) -> uuid.UUID:
    ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
    trabajo_id: uuid.UUID = _importar("secopilot.trabajos.cola").encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER_ID,
        ambito=ambito,
        ambito_id=uuid.UUID(licitacion_id),
        etapa="extraccion",
        unidad_id=unidad_id,
        **extra,
    )
    return trabajo_id


def _drenar(contenedor: Any) -> int:
    return int(_importar("secopilot.trabajos.worker").drenar(contenedor))


def _ejecucion(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    detalle = cliente.get(f"/api/v1/licitaciones/{licitacion_id}")
    assert detalle.status_code == 200
    ejecucion_id = detalle.json().get("ultima_ejecucion_id")
    assert ejecucion_id, "la licitación debe traer `ultima_ejecucion_id` tras terminar la ejecución"
    respuesta = cliente.get(f"/api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}")
    assert respuesta.status_code == 200, f"la ejecución devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["id"] == ejecucion_id
    return cuerpo


def _ejecutar_con_modelo(contenedor: Any, cliente: Any, tmp_path: Path) -> dict[str, Any]:
    _poner_modelo(contenedor, tmp_path, respuestas=2)
    _registrar(contenedor, lambda contexto, trabajo: contexto.modelo.completar_json(_peticion()))
    licitacion_id = _crear_licitacion(cliente)
    _encolar(contenedor, licitacion_id, DOC_1)
    _encolar(contenedor, licitacion_id, DOC_2)
    assert _drenar(contenedor) == 2
    return _ejecucion(cliente, licitacion_id)


@pytest.mark.scenario("registro-ejecuciones:ejecucion-registrada")
def test_ejecucion_registrada(contenedor: Any, cliente_admin: Any, tmp_path: Path) -> None:
    registro = _ejecutar_con_modelo(contenedor, cliente_admin, tmp_path)

    assert registro["commit"] == COMMIT
    assert registro["modelos"] == [MODELO]
    assert registro["prompts"] == {PROMPT_ID: VERSION_PROMPT}
    assert registro["hash_prompts"]
    assert registro["inicio"]
    assert registro["fin"], "una ejecución sin trabajos pendientes ni en curso debe tener `fin`"
    assert registro["duracion_s"] >= 0
    assert len(registro["etapas"]) == 1
    etapa = registro["etapas"][0]
    assert etapa["etapa"] == "extraccion"
    assert etapa["elementos"] == 2
    assert etapa["duracion_s"] >= 0
    assert (etapa["reintentos"], etapa["fallidos"]) == (0, 0)
    assert (registro["tokens_entrada"], registro["tokens_salida"]) == (200, 100)
    assert registro["coste_usd"] is not None


@pytest.mark.scenario("registro-ejecuciones:coste-con-precios-fechados")
def test_coste_con_precios_fechados(contenedor: Any, cliente_admin: Any, tmp_path: Path) -> None:
    registro = _ejecutar_con_modelo(contenedor, cliente_admin, tmp_path)

    assert registro["tokens_entrada"] == 200
    assert registro["coste_usd"] == pytest.approx(2 * COSTE_POR_LLAMADA)
    assert registro["precios_fecha"] == PRECIOS_FECHA


@pytest.mark.scenario("registro-ejecuciones:span-del-trabajo-enlazado")
def test_span_del_trabajo_enlazado(contenedor: Any, cliente_admin: Any, exportador: InMemorySpanExporter) -> None:
    _registrar(contenedor, lambda contexto, trabajo: None)
    licitacion_id = _crear_licitacion(cliente_admin)
    _encolar(contenedor, licitacion_id, DOC_1, traceparent=TRACEPARENT)
    assert _drenar(contenedor) == 1

    spans = [s for s in exportador.get_finished_spans() if s.name == "trabajo extraccion"]
    assert len(spans) == 1, "debe haber un span `trabajo extraccion` por trabajo"
    span = spans[0]
    assert span.parent is None, "el span del trabajo es la raíz"
    assert len(span.links) == 1
    assert span.links[0].context.trace_id == int(TRACE_ID, 16)
    assert span.links[0].context.span_id == int(SPAN_ID, 16)
    atributos = span.attributes or {}
    assert atributos["session.id"] == licitacion_id
    assert atributos["secopilot.licitacion.id"] == licitacion_id
    assert atributos["secopilot.trabajo.etapa"] == "extraccion"
    assert atributos["secopilot.owner.id"] == str(OWNER_ID)


def _textos_de_spans(exportador: InMemorySpanExporter) -> list[str]:
    spans = exportador.get_finished_spans()
    assert spans, "el worker debe exportar al menos un span"
    textos: list[str] = [s.name for s in spans]
    for span in spans:
        textos += [f"{k}={v!s}" for k, v in (span.attributes or {}).items()]
        textos += [e.name for e in span.events]
        for evento in span.events:
            textos += [f"{k}={v!s}" for k, v in (evento.attributes or {}).items()]
        textos += [f"{k}={v!s}" for k, v in (span.resource.attributes or {}).items()]
    return textos


@pytest.mark.scenario("registro-ejecuciones:atributos-sin-texto-de-documentos")
def test_atributos_sin_texto_de_documentos(
    contenedor: Any, cliente_admin: Any, exportador: InMemorySpanExporter, tmp_path: Path
) -> None:
    _poner_modelo(contenedor, tmp_path, respuestas=1)
    _registrar(contenedor, lambda contexto, trabajo: contexto.modelo.completar_json(_peticion(TEXTO_DOCUMENTO)))
    licitacion_id = _crear_licitacion(cliente_admin)
    _encolar(contenedor, licitacion_id, DOC_1)
    assert _drenar(contenedor) == 1

    textos = _textos_de_spans(exportador)
    assert any(t == "trabajo extraccion" for t in textos)
    assert not [t for t in textos if TEXTO_DOCUMENTO in t]


@pytest.mark.scenario("registro-ejecuciones:atributos-sin-texto-de-documentos")
def test_excepcion_con_texto_no_llega_a_los_spans(
    contenedor: Any, cliente_admin: Any, exportador: InMemorySpanExporter
) -> None:
    def falla(contexto: Any, trabajo: Any) -> None:
        raise RuntimeError(TEXTO_DOCUMENTO)

    _registrar(contenedor, falla)
    licitacion_id = _crear_licitacion(cliente_admin)
    _encolar(contenedor, licitacion_id, DOC_1)
    _drenar(contenedor)

    textos = _textos_de_spans(exportador)
    assert any(t == "trabajo extraccion" for t in textos)
    assert not [t for t in textos if TEXTO_DOCUMENTO in t]
