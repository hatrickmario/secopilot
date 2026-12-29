"""Etapa `extraccion` en el servicio, con almacenes en memoria y `ClienteSimulado` (change `extraer-requisitos`)."""

import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.requisitos import Requisito
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa, Trabajo
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado, Cruda, FalloModelo, PeticionModelo
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, DocumentoConEstado, adjuntar, listar_documentos
from secopilot.servicios.requisitos import listar_requisitos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.rutas import RAIZ
from tests.unitarias.publicar import publicar_en_almacen

AHORA = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
LINEA = "SINT El proponente debe aportar el RUT."


def _propuesta(texto: str = LINEA, pagina: int = 1, **cambios: Any) -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": pagina, "tipo": "documento_obligatorio", "categoria": "documental"} | (
        cambios
    )


def _salida(*propuestas: dict[str, Any]) -> dict[str, Any]:
    return {"requisitos": list(propuestas)}


RECHAZO = "SINT rechazo"


class _SimuladoQueRechaza(ClienteSimulado):
    """Como `ClienteSimulado`, pero la respuesta `RECHAZO` es una negativa del modelo a responder."""

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        cruda = super().completar(peticion, intento)
        if cruda.texto == RECHAZO:
            raise FalloModelo(
                "rechazo",
                prompt_id=peticion.prompt_id,
                huella="h",
                reintentos=intento,
                tokens_entrada=cruda.tokens_entrada,
                tokens_salida=cruda.tokens_salida,
            )
        return cruda


def _contenedor(*respuestas: str | dict[str, Any], **extra: Any) -> Contenedor:
    cliente = ClienteValidado(
        _SimuladoQueRechaza(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    return Contenedor.en_memoria(etapas={"lectura", "extraccion"}, cliente_modelo=cliente, **extra)


def _licitacion(contenedor: Contenedor, estado: EstadoLicitacion = EstadoLicitacion.borrador) -> UUID:
    ficha = FichaSecop("SINT-EXT", None, None, None, None, None, None, None, "https://x/SINT-EXT")
    licitacion = Licitacion(uuid4(), f"SINT-EXT-{uuid4()}", estado, ficha, AHORA, None)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _adjuntar(contenedor: Contenedor, licitacion_id: UUID, pdf: bytes) -> UUID:
    resultado = adjuntar(
        contenedor, licitacion_id, [ArchivoSubido("SINT-a.pdf", io.BytesIO(pdf))], owner_id=OWNER_ADMINISTRACION
    )
    return resultado.guardados[0].documento.id


def _documento(contenedor: Contenedor, licitacion_id: UUID) -> DocumentoConEstado:
    (documento,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return documento


def _requisitos(contenedor: Contenedor, licitacion_id: UUID, **extra: Any) -> tuple[list[Requisito], int]:
    encontrados = listar_requisitos(contenedor, Perfil.ADMINISTRACION, licitacion_id, limite=200, **extra)
    assert encontrados is not None
    return [x.requisito for x in encontrados[0]], encontrados[1]


def _trabajo(contenedor: Contenedor, licitacion_id: UUID, etapa: Etapa) -> Trabajo:
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    return next(t for t in trabajos if t.etapa is etapa)


def test_un_requisito_repetido_se_guarda_una_vez_y_no_cuenta_como_descarte() -> None:
    contenedor = _contenedor(_salida(_propuesta(), _propuesta(LINEA.upper())))
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))
    assert _documento(contenedor, licitacion_id).requisitos_descartados is None  # aún no se ha extraído

    drenar(contenedor)

    (requisito,), total = _requisitos(contenedor, licitacion_id)
    assert (requisito.texto_literal, total) == (LINEA, 1)
    documento = _documento(contenedor, licitacion_id)
    assert (documento.estado, documento.requisitos_descartados) == (EstadoDocumento.procesado, 0)
    assert documento.paginas_sin_extraer == ()


def test_una_pagina_sin_texto_no_se_pide_al_modelo() -> None:
    contenedor = _contenedor(_salida(_propuesta()), _salida(_propuesta(pagina=3)))  # dos respuestas para tres páginas
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(3, LINEA, paginas_sin_texto=[2]))

    drenar(contenedor)

    requisitos, _ = _requisitos(contenedor, licitacion_id)
    assert [r.pagina for r in requisitos] == [1, 3]


def test_una_cita_de_otra_pagina_del_documento_se_descarta() -> None:
    ajena = _propuesta("Pagina 1 de 2", pagina=2)  # existe en el documento, pero no en la página que cita
    contenedor = _contenedor(_salida(ajena), _salida(ajena))
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(2, LINEA))

    drenar(contenedor)

    assert _requisitos(contenedor, licitacion_id) == ([], 0)
    assert _documento(contenedor, licitacion_id).requisitos_descartados == 2


def test_una_propuesta_que_cita_una_pagina_distinta_de_la_enviada_se_descarta() -> None:
    # La línea está en las dos páginas: la cita se encontraría en la 2, que el modelo no vio en esa llamada.
    contenedor = _contenedor(_salida(_propuesta(pagina=2)), _salida())
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(2, LINEA))

    drenar(contenedor)

    assert _requisitos(contenedor, licitacion_id) == ([], 0)
    assert _documento(contenedor, licitacion_id).requisitos_descartados == 1


def test_un_documento_con_mas_bloques_que_un_lote_se_extrae_entero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("secopilot.servicios.extraccion.LOTE_BLOQUES", 1)
    contenedor = _contenedor(*(_salida(_propuesta(pagina=n)) for n in (1, 2, 3)))
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(3, LINEA))

    drenar(contenedor)

    assert [r.pagina for r in _requisitos(contenedor, licitacion_id)[0]] == [1, 2, 3]


def test_si_falla_una_pagina_no_se_guarda_nada_del_documento() -> None:
    contenedor = _contenedor(_salida(_propuesta()), {"requisitos": [{"pagina": 2}]}, {"requisitos": [{"pagina": 2}]})
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(2, LINEA))

    drenar(contenedor)

    assert _requisitos(contenedor, licitacion_id) == ([], 0)
    documento = _documento(contenedor, licitacion_id)
    assert documento.estado is EstadoDocumento.extraccion_fallida
    assert documento.causa_fallo == "modelo:esquema_incumplido"
    assert documento.requisitos_descartados is None
    trabajo = _trabajo(contenedor, licitacion_id, Etapa.extraccion)
    assert (trabajo.estado, trabajo.intentos) == (EstadoTrabajo.fallido, 1)


def test_una_pagina_rechazada_queda_sin_extraer_y_las_demas_se_guardan() -> None:
    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    contenedor = _contenedor(_salida(_propuesta()), RECHAZO, _salida(_propuesta(pagina=3)))
    contenedor.tracer = proveedor.get_tracer("prueba")
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(3, LINEA))
    assert _documento(contenedor, licitacion_id).paginas_sin_extraer is None  # aún no se ha extraído

    drenar(contenedor)

    requisitos, _ = _requisitos(contenedor, licitacion_id)
    assert [r.pagina for r in requisitos] == [1, 3]
    documento = _documento(contenedor, licitacion_id)
    assert (documento.estado, documento.causa_fallo) == (EstadoDocumento.procesado, None)
    assert documento.paginas_sin_extraer == (2,)
    eventos = [e for s in exportador.get_finished_spans() for e in s.events if e.name == "secopilot.pagina_sin_extraer"]
    assert [dict(e.attributes or {}) for e in eventos] == [
        {"secopilot.documento.id": str(documento_id), "secopilot.pagina": 2, "secopilot.causa": "modelo:rechazo"}
    ]


def test_si_el_modelo_rechaza_todas_las_paginas_falla_la_extraccion() -> None:
    contenedor = _contenedor(RECHAZO, RECHAZO)
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(2, LINEA))

    drenar(contenedor)

    documento = _documento(contenedor, licitacion_id)
    assert (documento.estado, documento.causa_fallo) == (EstadoDocumento.extraccion_fallida, "modelo:rechazo")
    assert documento.paginas_sin_extraer is None


def test_un_rechazo_no_salva_al_documento_de_otro_fallo_del_modelo() -> None:
    contenedor = _contenedor(_salida(_propuesta()), RECHAZO, "no es JSON", "no es JSON")
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(3, LINEA))

    drenar(contenedor)

    assert _requisitos(contenedor, licitacion_id) == ([], 0)
    documento = _documento(contenedor, licitacion_id)
    assert (documento.estado, documento.causa_fallo) == (EstadoDocumento.extraccion_fallida, "modelo:json_invalido")


def test_un_documento_retirado_falla_sin_llamar_al_modelo() -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))
    drenar(contenedor, etapas={"lectura"})
    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    drenar(contenedor)

    trabajo = _trabajo(contenedor, licitacion_id, Etapa.extraccion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "extraccion:documento_retirado")


def test_un_documento_retirado_durante_la_extraccion_no_deja_requisitos() -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))

    class Retira:
        def completar_json(self, peticion: Any) -> Any:
            contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
            simulado = ClienteSimulado([_salida(_propuesta())])
            return ClienteValidado(
                simulado, concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
            ).completar_json(peticion)

    contenedor.cliente_modelo = Retira()
    drenar(contenedor)

    trabajo = _trabajo(contenedor, licitacion_id, Etapa.extraccion)
    assert (trabajo.estado, trabajo.causa_fallo) == (EstadoTrabajo.fallido, "extraccion:documento_retirado")
    assert _requisitos(contenedor, licitacion_id) == ([], 0)


def test_el_trabajo_lleva_la_version_del_prompt_y_cada_pagina_registra_su_llamada() -> None:
    contenedor = _contenedor(_salida(), _salida())
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(2, LINEA))

    drenar(contenedor)

    trabajo = _trabajo(contenedor, licitacion_id, Etapa.extraccion)
    assert trabajo.version_prompt == "v1"
    assert _trabajo(contenedor, licitacion_id, Etapa.lectura).version_prompt == "-"
    dueno: Any = {"tipo_propietario": trabajo.tipo_propietario, "owner_id": OWNER_ADMINISTRACION}
    ejecucion = contenedor.ejecuciones.ultima(Ambito.licitacion, licitacion_id, **dueno)
    assert ejecucion is not None
    llamadas = contenedor.ejecuciones.listar_llamadas(ejecucion.id, **dueno)
    assert [(x.prompt_id, x.prompt_version) for x in llamadas] == [("extraccion", "v1")] * 2


def test_cada_descarte_deja_un_evento_sin_texto() -> None:
    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    contenedor = _contenedor(
        _salida(_propuesta(), _propuesta("SINT inventado"), _propuesta(tipo="otro")), tracer_provider=proveedor
    )
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))

    drenar(contenedor)

    (span,) = [s for s in exportador.get_finished_spans() if s.name == "validacion salida"]
    assert dict(span.attributes or {}) == {"secopilot.citas.total": 3, "secopilot.citas.descartadas": 2}
    assert [(e.name, dict(e.attributes or {})) for e in span.events] == [
        (
            "secopilot.cita_descartada",
            {
                "secopilot.documento.id": str(documento_id),
                "secopilot.pagina": 1,
                "secopilot.pagina_propuesta": 1,
                "secopilot.causa": causa,
            },
        )
        for causa in ("cita_no_verificada", "tipo_desconocido")
    ]


@pytest.mark.scenario("pruebas-pendientes-s1:evento-con-la-pagina-enviada")
def test_el_descarte_de_una_cita_de_otra_pagina_lleva_la_enviada_y_la_propuesta() -> None:
    exportador = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(exportador))
    contenedor = _contenedor(_salida(_propuesta(pagina=7)), tracer_provider=proveedor)
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))

    drenar(contenedor)

    (span,) = [s for s in exportador.get_finished_spans() if s.name == "validacion salida"]
    (evento,) = span.events
    assert dict(evento.attributes or {}) == {
        "secopilot.documento.id": str(documento_id),
        "secopilot.pagina": 1,
        "secopilot.pagina_propuesta": 7,
        "secopilot.causa": "cita_no_verificada",
    }


@pytest.mark.scenario("pruebas-pendientes-s1:requisito-sin-documento")
def test_un_requisito_cuyo_documento_ya_no_existe_no_cuenta_en_la_lista_ni_en_el_total() -> None:
    contenedor = _contenedor(_salida(_propuesta()), _salida(_propuesta()))
    licitacion_id = _licitacion(contenedor)
    retirado = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))
    queda = _adjuntar(contenedor, licitacion_id, pliego_sint(1, f"{LINEA}\nSINT otro pliego"))
    drenar(contenedor)

    contenedor.documentos.eliminar(retirado, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)

    encontrados, total = _requisitos(contenedor, licitacion_id)
    assert ([x.documento_id for x in encontrados], total) == ([queda], 1)


@pytest.mark.scenario("pruebas-pendientes-s1:requisito-sin-documento")
def test_un_documento_retirado_mientras_se_lista_no_descuadra_el_total(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _contenedor(_salida(_propuesta()))
    licitacion_id = _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, licitacion_id, pliego_sint(1, LINEA))
    drenar(contenedor)
    listar_original = contenedor.documentos.listar

    def retirar_y_listar(*args: Any, **kwargs: Any) -> Any:
        contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
        return listar_original(*args, **kwargs)

    monkeypatch.setattr(contenedor.documentos, "listar", retirar_y_listar)

    encontrados, total = _requisitos(contenedor, licitacion_id)

    assert len(encontrados) == total


def test_una_empresa_no_ve_lo_que_no_esta_validado_y_los_requisitos_se_filtran_y_paginan() -> None:
    otra = "SINT El proponente debe aportar la oferta."
    contenedor = _contenedor(_salida(_propuesta(), _propuesta(otra)), _salida(_propuesta()))
    publicada, borrador = _licitacion(contenedor), _licitacion(contenedor)
    documento_id = _adjuntar(contenedor, publicada, pliego_sint(1, f"{LINEA}\n{otra}"))
    _adjuntar(contenedor, borrador, pliego_sint(1, LINEA))
    drenar(contenedor)
    publicar_en_almacen(contenedor, publicada, AHORA)

    assert listar_requisitos(contenedor, Perfil.EMPRESA, borrador, limite=50) is None
    assert listar_requisitos(contenedor, Perfil.ADMINISTRACION, uuid4(), limite=50) is None
    assert listar_requisitos(contenedor, Perfil.EMPRESA, publicada, limite=50) == ([], 0)
    visibles = listar_requisitos(contenedor, Perfil.ADMINISTRACION, publicada, limite=1, desplazamiento=1)
    assert visibles is not None
    assert ([(x.requisito.texto_literal, x.documento_nombre) for x in visibles[0]], visibles[1]) == (
        [(otra, "SINT-a.pdf")],
        2,
    )
    assert _requisitos(contenedor, publicada, documento_id=documento_id)[1] == 2
    assert _requisitos(contenedor, publicada, documento_id=uuid4()) == ([], 0)


def test_el_modelo_recibe_los_pares_de_una_fila_y_de_la_cita_se_guarda_el_literal() -> None:
    enviados: list[str] = []

    class _Espia(ClienteSimulado):
        def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
            enviados.append(peticion.mensajes[0].contenido)
            return super().completar(peticion, intento)

    cliente = ClienteValidado(
        _Espia([_salida(_propuesta("liquidez | 1,50"), _propuesta("Minimo: 1,50"), _propuesta("Maximo: 1,50"))]),
        concurrencia_max=1,
        precios=RAIZ / "prompts" / "precios.yaml",
    )
    contenedor = Contenedor.en_memoria(etapas={"lectura", "extraccion"}, cliente_modelo=cliente)
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, pliego_sint(1, tabla=[["Indicador", "Minimo"], ["liquidez", "1,50"]]))
    drenar(contenedor)

    (enviado,) = enviados
    assert "\nIndicador | Minimo\nIndicador: liquidez | Minimo: 1,50\n" in enviado
    requisitos, _ = _requisitos(contenedor, licitacion_id)
    # `Maximo: 1,50` no estaba en la petición. Las otras dos citan la misma fila y son dos requisitos.
    assert [(r.texto_literal, r.localizador) for r in requisitos] == [("liquidez | 1,50", "p. 1, tabla 1, fila 1")] * 2
    assert len({r.huella for r in requisitos}) == 2
