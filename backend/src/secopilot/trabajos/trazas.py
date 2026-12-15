"""Trazas del worker en producción (ADR-009 §3.1, §3.3 y §4.2).

Con `OTEL_TRACES_EXPORTER=otlp` y sin `OTEL_SDK_DISABLED=true`, el worker instala un `TracerProvider` del SDK con el
recurso de ADR-009 §3.1 y un `BatchSpanProcessor` sobre el exportador OTLP/HTTP, envuelto en el filtro de §3.3.3. En
cualquier otro caso no hay proveedor propio y los spans van al global, que sin SDK configurado no exporta nada.
"""

import os
from collections.abc import Callable, Mapping, Sequence

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult

# ADR-009 §3.3.3: la instrumentación de FastAPI puede añadirlos y llevan texto de la petición.
ATRIBUTOS_OCULTOS = frozenset({"url.query", "url.full"})
EVENTO_OCULTO = "exception"
SERVICIO = "secopilot-worker"


class ExportadorFiltrado(SpanExporter):
    """Quita de cada span los eventos `exception` y los atributos `url.query` y `url.full` antes de exportarlo."""

    def __init__(self, destino: SpanExporter) -> None:
        self._destino = destino

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._destino.export([_filtrado(span) for span in spans])

    def shutdown(self) -> None:
        self._destino.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._destino.force_flush(timeout_millis)


def _filtrado(span: ReadableSpan) -> ReadableSpan:
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes={k: v for k, v in (span.attributes or {}).items() if k not in ATRIBUTOS_OCULTOS},
        events=[e for e in span.events if e.name != EVENTO_OCULTO],
        links=span.links,
        kind=span.kind,
        status=span.status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


def crear_proveedor_de_trazas(
    *,
    version: str,
    entorno: str,
    huella_prompts: str,
    variables: Mapping[str, str] | None = None,
    crear_exportador: Callable[[], SpanExporter] = OTLPSpanExporter,
) -> TracerProvider | None:
    """El `TracerProvider` del worker, o `None` si la exportación no está activa.

    `variables` es el entorno del proceso (por defecto, `os.environ`). El exportador OTLP lee de él su endpoint y
    cabeceras (`OTEL_EXPORTER_OTLP_*`); `crear_exportador` permite sustituirlo en las pruebas.
    """
    entorno_proceso = os.environ if variables is None else variables
    if entorno_proceso.get("OTEL_TRACES_EXPORTER", "none").strip().lower() != "otlp":
        return None
    if entorno_proceso.get("OTEL_SDK_DISABLED", "").strip().lower() == "true":
        return None
    recurso = Resource.create(
        {
            "service.name": SERVICIO,
            "service.version": version,
            "deployment.environment.name": entorno,
            "secopilot.prompts.sha256": huella_prompts,
        }
    )
    proveedor = TracerProvider(resource=recurso)
    proveedor.add_span_processor(BatchSpanProcessor(ExportadorFiltrado(crear_exportador())))
    return proveedor
