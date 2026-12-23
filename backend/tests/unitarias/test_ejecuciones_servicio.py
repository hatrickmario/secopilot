"""Ejecuciones desde la cola y el worker: apertura, cierre, llamadas registradas y span del trabajo (ADR-008 §3.12)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from pydantic import BaseModel

from secopilot.contrato.huellas import huella_archivo, huella_prompts
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.ejecuciones import RegistroEjecucion
from secopilot.dominio.trabajos import Ambito, Cierre, EstadoTrabajo, Etapa, NuevoTrabajo, TipoPropietario, Trabajo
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

    def saltar(self, segundos: float) -> None:
        self.ahora += timedelta(seconds=segundos)


class Esquema(BaseModel):
    ok: bool


class ModeloFalso:
    """Modelo que responde o falla con tokens fijos y declara la fecha de sus precios."""

    precios_fecha = "2026-11-30"

    def __init__(self, fallo: bool = False, transporte: bool = False) -> None:
        self._fallo = fallo
        self._transporte = transporte

    def completar_json(self, peticion: PeticionModelo) -> RespuestaModelo:
        if self._transporte:  # el crudo falló antes de gastar nada: sin tokens ni coste
            raise FalloModelo("transporte", prompt_id=peticion.prompt_id, huella="h")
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
def reloj() -> Reloj:
    return Reloj()


@pytest.fixture
def contenedor(exportador: InMemorySpanExporter, reloj: Reloj) -> Contenedor:
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    return Contenedor.en_memoria(reloj=reloj, etapas={"lectura", "extraccion", "valoracion"}, tracer_provider=proveedor)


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


def test_la_ejecucion_guarda_commit_huellas_fecha_de_precios_y_umbrales(contenedor: Contenedor) -> None:
    _encolar(contenedor)
    ejecucion_id = ultima_ejecucion_id(contenedor, LICITACION)
    assert ejecucion_id is not None

    ejecucion = contenedor.ejecuciones.obtener(
        ejecucion_id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )

    assert ejecucion is not None
    carpeta = contenedor.directorio_prompts
    assert ejecucion.hash_prompts == huella_prompts(carpeta)  # la de ADR-009 §4.4, no un valor cualquiera
    assert ejecucion.hash_umbrales == huella_archivo(carpeta / "umbrales.yaml")
    assert ejecucion.hash_precios == huella_archivo(carpeta / "precios.yaml")
    assert ejecucion.hash_umbrales is not None
    assert ejecucion.hash_precios is not None
    assert ejecucion.commit == contenedor.commit
    assert ejecucion.precios_fecha == contenedor.cliente_modelo.precios_fecha  # type: ignore[attr-defined]
    assert ejecucion.parametros["umbrales"]["intentos_max"] == contenedor.umbrales.intentos_max


def test_los_parametros_del_registro_llevan_los_hashes_y_los_umbrales(contenedor: Contenedor) -> None:
    _encolar(contenedor)

    parametros = _registro(contenedor).parametros

    assert parametros["hash_umbrales"] == contenedor.huella_umbrales
    assert parametros["hash_precios"] == contenedor.huella_precios
    assert parametros["umbrales"]["intentos_max"] == contenedor.umbrales.intentos_max
    assert parametros["umbrales"]["modelo_timeout_s"] == contenedor.umbrales.modelo_timeout_s
    assert parametros["umbrales"]["calidad_lectura_umbral"] == contenedor.umbrales.calidad_lectura_umbral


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


def test_la_fecha_de_precios_se_fija_al_abrir_y_el_registro_no_actualiza_la_ejecucion(contenedor: Contenedor) -> None:
    """Fijarla en la primera llamada obligaba a un UPDATE del padre tras el INSERT del hijo (interbloqueo en InnoDB)."""
    contenedor.cliente_modelo = ModeloFalso()
    _encolar(contenedor)
    contenedor.cliente_modelo = type("_Otro", (ModeloFalso,), {"precios_fecha": "2030-01-01"})()
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)

    drenar(contenedor)

    assert _registro(contenedor).precios_fecha == "2026-11-30"


def test_sin_llamadas_el_coste_es_cero(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor)

    drenar(contenedor)

    assert _registro(contenedor).coste_usd == 0.0


def test_un_fallo_de_transporte_sin_coste_ni_tokens_no_deja_nulo_el_coste_de_la_ejecucion(
    contenedor: Contenedor,
) -> None:
    contenedor.cliente_modelo = ModeloFalso()
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)
    _encolar(contenedor)
    drenar(contenedor)
    contenedor.cliente_modelo = ModeloFalso(transporte=True)
    _encolar(contenedor)  # otra unidad: otro trabajo de la misma ejecución

    drenar(contenedor)
    registro = _registro(contenedor)

    assert registro.coste_usd == pytest.approx(0.01)
    llamadas = contenedor.ejecuciones.listar_llamadas(
        registro.id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )
    assert sorted(x.coste_usd for x in llamadas if x.coste_usd is not None) == [0.0, 0.01]


def test_una_llamada_fallida_tambien_mide_su_duracion(contenedor: Contenedor, monkeypatch: pytest.MonkeyPatch) -> None:
    instantes = iter([100.0, 102.5])
    monkeypatch.setattr("secopilot.trabajos.registro.monotonic", lambda: next(instantes))
    contenedor.cliente_modelo = ModeloFalso(fallo=True)
    registrar_etapa(contenedor.etapas, "extraccion", _llamar_al_modelo)
    _encolar(contenedor)

    drenar(contenedor)

    llamada = contenedor.ejecuciones.listar_llamadas(
        _registro(contenedor).id, tipo_propietario=TipoPropietario.administracion, owner_id=OWNER_ADMINISTRACION
    )[0]
    assert llamada.duracion_s == 2.5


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
    assert ejecucion.version_ambito == 3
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


def _reclamar(contenedor: Contenedor) -> Trabajo:
    trabajo = cola.reclamar(contenedor, {Etapa.extraccion})
    assert trabajo is not None
    return trabajo


def test_dos_cierres_intercalados_dejan_la_ejecucion_terminada_con_todo_el_resumen(contenedor: Contenedor) -> None:
    """El estado se deriva al leer: no hay un resumen que dos workers escriban pisándose."""
    _encolar(contenedor)
    _encolar(contenedor)
    primero, segundo = _reclamar(contenedor), _reclamar(contenedor)

    assert cola.cerrar(contenedor, segundo, EstadoTrabajo.hecho) is Cierre.escrito
    assert _registro(contenedor).fin is None  # el primero sigue en curso
    assert cola.cerrar(contenedor, primero, EstadoTrabajo.hecho) is Cierre.escrito

    registro = _registro(contenedor)
    ultimo = max(t.actualizado_en for t in contenedor.trabajos.listar_ambito_global(Ambito.licitacion, LICITACION))
    assert registro.fin == ultimo
    assert registro.etapas[0].elementos == 2


def test_un_trabajo_vencido_por_latido_que_pasa_a_fallido_termina_la_ejecucion(
    contenedor: Contenedor, reloj: Reloj
) -> None:
    _encolar(contenedor)
    for _ in range(contenedor.umbrales.intentos_max):
        _reclamar(contenedor)
        assert _registro(contenedor).fin is None
        reloj.saltar(contenedor.umbrales.latido_vencimiento_s + 1)
        assert cola.reencolar_vencidos(contenedor) == 1

    registro = _registro(contenedor)

    assert registro.fin is not None
    assert (registro.etapas[0].fallidos, registro.etapas[0].reintentos) == (1, contenedor.umbrales.intentos_max - 1)


def test_dos_versiones_del_mismo_ambito_tienen_cada_una_sus_etapas_y_su_fin(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor, version=1)
    _encolar(contenedor, version=1)
    drenar(contenedor)
    _encolar(contenedor, version=2)

    def registro_de(version: int) -> RegistroEjecucion:
        ejecucion = contenedor.ejecuciones.buscar(
            Ambito.licitacion,
            LICITACION,
            version,
            tipo_propietario=TipoPropietario.administracion,
            owner_id=OWNER_ADMINISTRACION,
        )
        assert ejecucion is not None
        registro = consultar_ejecucion(contenedor, LICITACION, ejecucion.id)
        assert registro is not None
        return registro

    primera, segunda = registro_de(1), registro_de(2)
    assert primera.fin is not None
    assert primera.etapas[0].elementos == 2
    assert segunda.fin is None  # la versión 2 sigue pendiente aunque la 1 ya terminó
    assert segunda.etapas[0].elementos == 0
    drenar(contenedor)
    assert registro_de(2).fin is not None
    assert registro_de(2).etapas[0].elementos == 1
    assert registro_de(1) == primera


def test_los_trabajos_de_administracion_de_cualquier_owner_cuentan_en_su_ejecucion(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OwnerId(uuid4()),  # los de administración no siempre llevan OWNER_ADMINISTRACION
        ambito=Ambito.licitacion,
        ambito_id=LICITACION,
        etapa="extraccion",
        unidad_id=uuid4(),
    )

    drenar(contenedor)

    assert _registro(contenedor).fin is not None


class _EjecucionesSeguidas:
    """Envuelve el almacén de ejecuciones y anota qué métodos se llaman."""

    def __init__(self, real: Any) -> None:
        self._real = real
        self.llamadas: list[str] = []

    def __getattr__(self, nombre: str) -> Any:
        self.llamadas.append(nombre)
        return getattr(self._real, nombre)


def test_el_worker_no_abre_la_ejecucion_si_ya_existe(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    _encolar(contenedor)
    seguido = _EjecucionesSeguidas(contenedor.ejecuciones)
    contenedor.ejecuciones = seguido

    assert drenar(contenedor) == 1

    assert "abrir" not in seguido.llamadas
    assert "buscar" in seguido.llamadas


def test_un_trabajo_encolado_sin_ejecucion_la_abre_el_worker(contenedor: Contenedor) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    contenedor.trabajos.encolar(
        NuevoTrabajo(
            TipoPropietario.administracion,
            OWNER_ADMINISTRACION,
            Ambito.licitacion,
            LICITACION,
            Etapa.extraccion,
            uuid4(),
        )
    )

    assert drenar(contenedor) == 1

    assert _registro(contenedor).fin is not None


def test_un_error_al_abrir_la_ejecucion_se_trata_como_un_error_del_trabajo(
    contenedor: Contenedor, exportador: InMemorySpanExporter
) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    identificador = contenedor.trabajos.encolar(
        NuevoTrabajo(
            TipoPropietario.administracion,
            OWNER_ADMINISTRACION,
            Ambito.licitacion,
            LICITACION,
            Etapa.extraccion,
            uuid4(),
        )
    )

    def roto(*args: Any, **kwargs: Any) -> Any:
        raise ConnectionError("SINT-texto-del-error")

    contenedor.ejecuciones.buscar = roto  # type: ignore[method-assign]

    assert drenar(contenedor) == 2  # un intento y su reintento

    trabajo = contenedor.trabajos.obtener(identificador)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "infraestructura:ConnectionError")
    spans = _spans(exportador, "trabajo extraccion")
    assert [s.status.description for s in spans] == ["infraestructura:ConnectionError"] * 2


def test_un_trabajo_cuya_ejecucion_es_de_otro_propietario_falla_sin_ejecutar_la_etapa(contenedor: Contenedor) -> None:
    ejecutadas: list[UUID] = []
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: ejecutadas.append(trabajo.id))
    cola.encolar(  # abre la ejecución de la versión 1 como empresa
        contenedor,
        tipo_propietario="empresa",
        owner_id=EMPRESA,
        ambito=Ambito.licitacion,
        ambito_id=LICITACION,
        etapa="extraccion",
        unidad_id=uuid4(),
    )
    identificador = contenedor.trabajos.encolar(  # mismo ámbito y versión, de administración
        NuevoTrabajo(
            TipoPropietario.administracion,
            OWNER_ADMINISTRACION,
            Ambito.licitacion,
            LICITACION,
            Etapa.extraccion,
            uuid4(),
        )
    )

    drenar(contenedor, etapas={"extraccion"})

    trabajo = contenedor.trabajos.obtener(identificador)
    assert trabajo is not None
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "infraestructura:EjecucionAjena")
    assert identificador not in ejecutadas


def test_el_span_lleva_el_id_del_trabajo_y_sigue_siendo_raiz_dentro_de_otro_span(
    contenedor: Contenedor, exportador: InMemorySpanExporter
) -> None:
    registrar_etapa(contenedor.etapas, "extraccion", _nada)
    identificador = _encolar(contenedor)

    with contenedor.tracer.start_as_current_span("externo"):
        drenar(contenedor)
    (span,) = _spans(exportador, "trabajo extraccion")

    assert span.parent is None
    assert (span.attributes or {})["secopilot.trabajo.id"] == str(identificador)
    assert (span.attributes or {})["secopilot.trabajo.intento"] == 1
