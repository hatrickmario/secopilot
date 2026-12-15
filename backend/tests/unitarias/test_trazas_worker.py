"""Trazas del worker en producción: proveedor del SDK, recurso de ADR-009 §3.1 y filtro de ADR-009 §3.3.3."""

from collections.abc import Callable
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from secopilot.trabajos.trazas import ExportadorFiltrado, crear_proveedor_de_trazas

OTLP = {"OTEL_TRACES_EXPORTER": "otlp"}


def _crear(variables: dict[str, str], exportador: SpanExporter | None = None, **extra: Any) -> TracerProvider | None:
    destino = exportador or InMemorySpanExporter()
    return crear_proveedor_de_trazas(
        version="SINT-v1.2.3",
        entorno="desarrollo",
        huella_prompts="a" * 64,
        variables=variables,
        crear_exportador=lambda: destino,
        **extra,
    )


@pytest.mark.parametrize(
    "variables",
    [
        {},
        {"OTEL_TRACES_EXPORTER": "none"},
        {"OTEL_TRACES_EXPORTER": "console"},
        {"OTEL_TRACES_EXPORTER": "otlp", "OTEL_SDK_DISABLED": "true"},
        {"OTEL_TRACES_EXPORTER": "otlp", "OTEL_SDK_DISABLED": "TRUE"},
    ],
)
def test_sin_otlp_o_con_el_sdk_apagado_no_se_crea_proveedor(variables: dict[str, str]) -> None:
    creados: list[int] = []

    proveedor = crear_proveedor_de_trazas(
        version="v",
        entorno="desarrollo",
        huella_prompts="h",
        variables=variables,
        crear_exportador=lambda: creados.append(1) or InMemorySpanExporter(),  # type: ignore[func-returns-value]
    )

    assert proveedor is None
    assert creados == []


def test_con_otlp_el_recurso_lleva_los_atributos_de_adr_009() -> None:
    proveedor = _crear(OTLP)

    assert proveedor is not None
    esperados = {
        "service.name": "secopilot-worker",
        "service.version": "SINT-v1.2.3",
        "deployment.environment.name": "desarrollo",
        "secopilot.prompts.sha256": "a" * 64,
    }
    assert dict(proveedor.resource.attributes).items() >= esperados.items()


def test_los_spans_se_exportan_por_lotes_al_exportador_envuelto_en_el_filtro() -> None:
    destino = InMemorySpanExporter()
    proveedor = _crear(OTLP, destino)
    assert proveedor is not None

    with proveedor.get_tracer("t").start_as_current_span("trabajo extraccion", attributes={"session.id": "s"}):
        pass
    assert destino.get_finished_spans() == ()  # BatchSpanProcessor: no exporta en el mismo instante
    proveedor.force_flush()

    (span,) = destino.get_finished_spans()
    assert span.name == "trabajo extraccion"
    assert (span.attributes or {})["session.id"] == "s"
    assert (span.resource.attributes or {})["service.name"] == "secopilot-worker"
    proveedor.shutdown()


def test_el_filtro_quita_los_eventos_exception_y_los_atributos_de_url() -> None:
    destino = InMemorySpanExporter()
    proveedor = _crear(OTLP, destino)
    assert proveedor is not None
    tracer = proveedor.get_tracer("t")

    with tracer.start_as_current_span(
        "span",
        attributes={"url.query": "SINT-texto-secreto", "url.full": "http://x/?q=SINT", "http.route": "/ok"},
    ) as span:
        span.add_event("exception", {"exception.message": "SINT-texto-secreto"})
        span.add_event("secopilot.no_analizado", {"secopilot.causa": "modelo:x"})
    proveedor.force_flush()

    (exportado,) = destino.get_finished_spans()
    assert dict(exportado.attributes or {}) == {"http.route": "/ok"}
    assert [e.name for e in exportado.events] == ["secopilot.no_analizado"]
    assert dict(exportado.events[0].attributes or {}) == {"secopilot.causa": "modelo:x"}
    proveedor.shutdown()


def test_el_filtro_conserva_el_resto_del_span_y_delega_el_cierre() -> None:
    destino = InMemorySpanExporter()
    proveedor = TracerProvider()
    filtrado = ExportadorFiltrado(destino)
    proveedor.add_span_processor(SimpleSpanProcessor(filtrado))
    with proveedor.get_tracer("t").start_as_current_span("raiz") as raiz:
        with proveedor.get_tracer("t").start_as_current_span("hijo"):
            pass
        raiz.set_attribute("k", 1)
    (hijo, padre) = destino.get_finished_spans()

    assert hijo.parent is not None
    assert hijo.parent.span_id == padre.context.span_id
    assert hijo.context.trace_id == padre.context.trace_id
    assert hijo.start_time is not None
    assert hijo.end_time is not None
    assert (padre.attributes or {})["k"] == 1
    assert filtrado.force_flush() is True
    filtrado.shutdown()
    assert filtrado.export([padre]) is SpanExportResult.FAILURE  # el destino ya está cerrado: `shutdown` se delegó


def test_el_exportador_por_defecto_es_el_otlp_http_de_adr_009() -> None:
    import inspect

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    defecto: Callable[[], SpanExporter] = (
        inspect.signature(crear_proveedor_de_trazas).parameters["crear_exportador"].default
    )

    assert defecto is OTLPSpanExporter


def _config() -> Any:
    from pathlib import Path

    from secopilot.config import Config

    prompts = Path(__file__).resolve().parents[3] / "prompts"
    return Config(
        _env_file=None,
        cliente_modelo="simulado",
        cliente_secop="reproducir",
        commit="SINT-commit",
        prompts_dir=prompts,
    )


def test_el_arranque_del_worker_pasa_el_proveedor_otlp_al_contenedor() -> None:
    from secopilot.contrato.huellas import huella_prompts
    from secopilot.trabajos.worker import preparar_worker

    destino = InMemorySpanExporter()
    config = _config()

    contenedor, proveedor = preparar_worker(
        config,
        variables={**OTLP, "SECOPILOT_ENTORNO": "demo"},
        crear_exportador=lambda: destino,
    )

    assert proveedor is not None
    with contenedor.tracer.start_as_current_span("trabajo extraccion"):
        pass
    proveedor.force_flush()
    (span,) = destino.get_finished_spans()
    recurso = span.resource.attributes
    assert recurso["service.name"] == "secopilot-worker"
    assert recurso["service.version"] == "SINT-commit"
    assert recurso["deployment.environment.name"] == "demo"
    assert recurso["secopilot.prompts.sha256"] == huella_prompts(config.prompts_dir) == contenedor.huella_prompts
    proveedor.shutdown()


def test_el_arranque_del_worker_sin_otlp_no_crea_proveedor() -> None:
    from secopilot.trabajos.worker import preparar_worker

    contenedor, proveedor = preparar_worker(_config(), variables={})

    assert proveedor is None
    assert contenedor.tracer is not None
