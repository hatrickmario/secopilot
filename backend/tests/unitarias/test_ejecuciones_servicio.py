"""Ejecuciones desde la cola y el worker: apertura, cierre, llamadas registradas y span del trabajo (ADR-008 §3.12)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from pydantic import BaseModel

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import RegistroEjecucion
from secopilot.dominio.trabajos import Ambito, Etapa, TipoPropietario, Trabajo
from secopilot.ia.modelo import FalloModelo, PeticionModelo, RespuestaModelo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import consultar_ejecucion, ultima_ejecucion_id
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import drenar, procesar_siguiente

LICITACION = UUID("00000000-0000-4000-8000-0000000000c1")
POSTULACION = UUID("00000000-0000-4000-8000-0000000000c2")
EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
TRACE_ID = 0x0AF7651916CD43DD8448EB211C80319C
TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


class Reloj:
    """Cada lectura avanza un segundo: las duraciones salen distintas de cero."""

    def __init__(self) -> None:
        self.ahora = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.ahora += timedelta(seconds=1)
        return self.ahora


class Esquema(BaseModel):
    ok: bool


class ModeloFalso:
    """Modelo que responde o falla con tokens fijos y declara la fecha de sus precios."""

    precios_fecha = "2026-11-30"

    def __init__(self, fallo: bool = False) -> None:
        self._fallo = fallo

    def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo:
        if self._fallo:
            raise FalloModelo(
                "esquema_incumplido",
                prompt_id=peticion.prompt_id,
                huella="h",
                reintentos=1,
                tokens_entrada=7,
                coste_usd=0.5,
            )
        return RespuestaModelo(
            datos={"ok": True},
            modelo="SINT-modelo",
            version_prompt=peticion.version_prompt,
            tokens_entrada=10,
            tokens_salida=5,
            duracion_s=0.2,
            reintentos=0,
            coste_usd=0.01,
            precios_fecha=self.precios_fecha,
            reintentos_http=2,
        )


def _llamar_al_modelo(contexto: Contexto, trabajo: Trabajo) -> None:
    assert contexto.modelo is not None
    contexto.modelo.completar_json(
        PeticionModelo(
            modelo="SINT-modelo",
            prompt_id="SINT-prompt",
            version_prompt="v1",
            sistema="SINT-sistema",
            mensajes=[],
            esquema=Esquema,
            parametros={},
        )
    )


def _nada(contexto: Contexto, trabajo: Trabajo) -> None:
    return None


def _falla(contexto: Contexto, trabajo: Trabajo) -> None:
    raise RuntimeError("SINT-texto-del-error")


@pytest.fixture
def exportador() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def contenedor(exportador: InMemorySpanExporter) -> Contenedor:
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    return Contenedor.en_memoria(
        reloj=Reloj(), etapas={"lectura", "extraccion", "valoracion"}, tracer_provider=proveedor
    )


def _encolar(
    contenedor: Contenedor, etapa: str = "extraccion", version: int = 1, traceparent: str | None = None
) -> UUID:
    return cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER_ADMINISTRACION,
        ambito=Ambito.licitacion,
        ambito_id=LICITACION,
        etapa=etapa,
        unidad_id=uuid4(),
        version_ambito=version,
        traceparent=traceparent,
    )


def _registro(contenedor: Contenedor) -> RegistroEjecucion:
    ejecucion_id = ultima_ejecucion_id(contenedor, LICITACION)
    assert ejecucion_id is not None
    registro = consultar_ejecucion(contenedor, LICITACION, ejecucion_id)
    assert registro is not None
    return registro


def _spans(exportador: InMemorySpanExporter, nombre: str) -> list[ReadableSpan]:
    return [s for s in exportador.get_finished_spans() if s.name == nombre]


def test_encolar_abre_una_ejecucion_por_ambito_y_version(contenedor: Contenedor) -> None:
    assert ultima_ejecucion_id(contenedor, LICITACION) is None

    _encolar(contenedor)
    primera = ultima_ejecucion_id(contenedor, LICITACION)
    _encolar(contenedor)
    assert ultima_ejecucion_id(contenedor, LICITACION) == primera
    _encolar(contenedor, version=2)

    assert ultima_ejecucion_id(contenedor, LICITACION) not in (None, primera)


def test_la_ejecucion_guarda_commit_y_huellas(contenedor: Contenedor) -> None:
    _encolar(contenedor)
    ejecucion_id = ultima_ejecucion_id(contenedor, LICITACION)
    assert ejecucion_id is not None

    ejecucion = contenedor.ejecuciones.obtener(
        ejecucion_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )

    assert ejecucion is not None
    assert ejecucion.hash_prompts == contenedor.huella_prompts
    assert ejecucion.hash_umbrales == contenedor.huella_umbrales
    assert ejecucion.hash_precios == contenedor.huella_precios
    assert ejecucion.commit == contenedor.commit
    assert ejecucion.terminada_en is None


def test_la_ejecucion_termina_al_cerrar_el_ultimo_trabajo(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor)
    _encolar(contenedor)

    assert _registro(contenedor).fin is None
    assert procesar_siguiente(contenedor)
    assert _registro(contenedor).fin is None
    assert procesar_siguiente(contenedor)
    registro = _registro(contenedor)

    assert registro.fin is not None
    assert registro.etapas[0].elementos == 2
    assert registro.duracion_s is not None
    assert registro.duracion_s > 0


def test_con_un_reintento_pendiente_la_ejecucion_sigue_abierta(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _falla)
    _encolar(contenedor)

    assert procesar_siguiente(contenedor)
    assert _registro(contenedor).fin is None
    assert procesar_siguiente(contenedor)
    cerrada = _registro(contenedor)

    assert cerrada.fin is not None
    etapa = cerrada.etapas[0]
    assert (etapa.elementos, etapa.reintentos, etapa.fallidos) == (0, 1, 1)


def test_las_etapas_encadenadas_van_a_la_misma_ejecucion(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "lectura", _nada)
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor, "lectura")

    drenar(contenedor)
    registro = _registro(contenedor)

    assert [e.etapa for e in registro.etapas] == [Etapa.lectura, Etapa.extraccion]
    assert registro.fin is not None


def test_cada_llamada_queda_registrada_con_sus_tokens_y_la_fecha_de_precios(contenedor: Contenedor) -> None:
    contenedor.cliente_modelo = ModeloFalso()
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)
    _encolar(contenedor)
    _encolar(contenedor)

    drenar(contenedor)
    registro = _registro(contenedor)

    assert (registro.tokens_entrada, registro.tokens_salida) == (20, 10)
    assert registro.coste_usd == pytest.approx(0.02)
    assert registro.modelos == ("SINT-modelo",)
    assert registro.prompts == {"SINT-prompt": "v1"}
    assert registro.precios_fecha == "2026-11-30"


def test_una_llamada_fallida_tambien_cuenta_sus_tokens(contenedor: Contenedor) -> None:
    contenedor.cliente_modelo = ModeloFalso(fallo=True)
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)
    _encolar(contenedor)

    drenar(contenedor)
    registro = _registro(contenedor)

    assert registro.tokens_entrada == 7
    assert registro.coste_usd == 0.5
    assert registro.etapas[0].fallidos == 1


def test_el_registro_de_otra_licitacion_no_se_lee(contenedor: Contenedor) -> None:
    _encolar(contenedor)
    ejecucion_id = ultima_ejecucion_id(contenedor, LICITACION)
    assert ejecucion_id is not None

    assert consultar_ejecucion(contenedor, uuid4(), ejecucion_id) is None
    assert consultar_ejecucion(contenedor, LICITACION, uuid4()) is None


def test_una_ejecucion_de_empresa_lleva_el_id_de_la_postulacion_en_el_span(
    contenedor: Contenedor, exportador: InMemorySpanExporter
) -> None:
    registrar_etapa(contenedor.etapas, "valoracion", _nada)
    cola.encolar(
        contenedor,
        tipo_propietario="empresa",
        owner_id=EMPRESA,
        ambito=Ambito.postulacion,
        ambito_id=POSTULACION,
        etapa="valoracion",
        unidad_id=uuid4(),
        version_ambito=3,
    )
    drenar(contenedor)

    ejecucion = contenedor.ejecuciones.ultima(
        Ambito.postulacion, POSTULACION, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA
    )
    atributos = _spans(exportador, "trabajo valoracion")[0].attributes or {}

    assert ejecucion is not None
    assert (ejecucion.version_ambito, ejecucion.terminada_en is not None) == (3, True)
    assert consultar_ejecucion(contenedor, POSTULACION, ejecucion.id) is None
    assert atributos["session.id"] == str(POSTULACION)
    assert atributos["secopilot.postulacion.id"] == str(POSTULACION)
    assert atributos["secopilot.analisis.version"] == 3
    assert atributos["secopilot.propietario.tipo"] == "empresa"
    assert "secopilot.licitacion.id" not in atributos


def test_el_span_enlaza_el_traceparent_y_es_raiz(contenedor: Contenedor, exportador: InMemorySpanExporter) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor, traceparent=TRACEPARENT)

    drenar(contenedor)
    (span,) = _spans(exportador, "trabajo extraccion")

    assert span.parent is None
    assert [link.context.trace_id for link in span.links] == [TRACE_ID]
    assert span.status.status_code is StatusCode.UNSET
    assert (span.attributes or {})["secopilot.prompts.sha256"] == contenedor.huella_prompts


@pytest.mark.parametrize("traceparent", [None, "no-es-un-traceparent"])
def test_sin_traceparent_valido_no_hay_link(
    contenedor: Contenedor, exportador: InMemorySpanExporter, traceparent: str | None
) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor, traceparent=traceparent)

    drenar(contenedor)

    assert _spans(exportador, "trabajo extraccion")[0].links == ()


def test_un_fallo_marca_el_span_con_la_causa_y_sin_el_mensaje(
    contenedor: Contenedor, exportador: InMemorySpanExporter
) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _falla)
    _encolar(contenedor)

    drenar(contenedor)
    spans = _spans(exportador, "trabajo extraccion")

    assert len(spans) == 2  # una traza por ejecución del trabajo: el reintento es otra
    for span in spans:
        assert span.status.status_code is StatusCode.ERROR
        assert span.status.description == "infraestructura:RuntimeError"
        assert (span.attributes or {})["error.type"] == "RuntimeError"
        assert span.events == ()
    assert [(s.attributes or {})["secopilot.trabajo.intento"] for s in spans] == [1, 2]


def test_un_fallo_del_modelo_pone_la_causa_del_trabajo_en_el_span(
    contenedor: Contenedor, exportador: InMemorySpanExporter
) -> None:
    contenedor.cliente_modelo = ModeloFalso(fallo=True)
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)
    _encolar(contenedor)

    drenar(contenedor)
    (span,) = _spans(exportador, "trabajo extraccion")

    assert span.status.description == "modelo:esquema_incumplido"
    assert (span.attributes or {})["error.type"] == "FalloModelo"
