"""Reglas puras de trabajos: estado de un documento, encadenado y huella (ADR-008 §3.7)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    causa_fallo_documento,
    causa_indexacion_fallida,
    crear_trabajo,
    estado_documento,
    etapa_siguiente,
    hora_utc_sin_zona,
    huella_trabajo,
)

UNO = UUID("00000000-0000-4000-8000-000000000001")


def _trabajo(etapa: Etapa, estado: EstadoTrabajo) -> Trabajo:
    ahora = datetime(2026, 12, 15, tzinfo=UTC)
    return Trabajo(
        id=uuid4(),
        tipo_propietario=TipoPropietario.administracion,
        owner_id=UNO,
        ambito=Ambito.licitacion,
        ambito_id=UNO,
        version_ambito=1,
        etapa=etapa,
        unidad_id=UNO,
        version_prompt="-",
        estado=estado,
        intentos=0,
        token_reclamo=None,
        latido=None,
        huella_trabajo=uuid4().hex,
        causa_fallo=None,
        traceparent=None,
        creado_en=ahora,
        actualizado_en=ahora,
    )


def test_sin_trabajos_el_documento_esta_en_cola() -> None:
    assert estado_documento([]) is EstadoDocumento.en_cola


def test_un_documento_con_todo_hecho_esta_procesado() -> None:
    trabajos = [_trabajo(Etapa.lectura, EstadoTrabajo.hecho), _trabajo(Etapa.extraccion, EstadoTrabajo.hecho)]

    assert estado_documento(trabajos) is EstadoDocumento.procesado


def test_en_curso_gana_a_pendiente() -> None:
    trabajos = [_trabajo(Etapa.lectura, EstadoTrabajo.pendiente), _trabajo(Etapa.extraccion, EstadoTrabajo.en_curso)]

    assert estado_documento(trabajos) is EstadoDocumento.en_procesamiento


def test_pendiente_sin_en_curso_esta_en_cola() -> None:
    trabajos = [_trabajo(Etapa.lectura, EstadoTrabajo.hecho), _trabajo(Etapa.extraccion, EstadoTrabajo.pendiente)]

    assert estado_documento(trabajos) is EstadoDocumento.en_cola


def test_un_fallo_gana_a_todo_y_manda_la_primera_etapa_fallida() -> None:
    trabajos = [
        _trabajo(Etapa.extraccion, EstadoTrabajo.fallido),
        _trabajo(Etapa.lectura, EstadoTrabajo.fallido),
        _trabajo(Etapa.clasificacion, EstadoTrabajo.en_curso),
    ]

    assert estado_documento(trabajos) is EstadoDocumento.error_lectura


def test_cada_etapa_fallida_tiene_su_estado() -> None:
    esperado = {
        Etapa.lectura: EstadoDocumento.error_lectura,
        Etapa.clasificacion: EstadoDocumento.sin_clasificar,
        Etapa.extraccion: EstadoDocumento.extraccion_fallida,
        Etapa.indexacion: EstadoDocumento.indexacion_fallida,
    }

    for etapa, estado in esperado.items():
        assert estado_documento([_trabajo(etapa, EstadoTrabajo.fallido)]) is estado


def test_los_trabajos_de_validacion_no_cuentan() -> None:
    trabajos = [_trabajo(Etapa.lectura, EstadoTrabajo.hecho), _trabajo(Etapa.validacion, EstadoTrabajo.fallido)]

    assert estado_documento(trabajos) is EstadoDocumento.procesado


def test_la_etapa_siguiente_salta_las_no_registradas() -> None:
    assert etapa_siguiente(Ambito.licitacion, Etapa.lectura, {Etapa.extraccion}) is Etapa.extraccion
    assert etapa_siguiente(Ambito.repositorio, Etapa.lectura, {Etapa.lectura, Etapa.indexacion}) is Etapa.indexacion


def test_sin_siguiente_registrada_no_encadena() -> None:
    assert etapa_siguiente(Ambito.licitacion, Etapa.lectura, {Etapa.lectura}) is None


def test_no_encadena_a_una_etapa_con_otra_unidad() -> None:
    # `validacion` trabaja sobre requisitos: la encola su propia historia, no la cola.
    assert etapa_siguiente(Ambito.licitacion, Etapa.extraccion, {Etapa.validacion}) is None
    assert etapa_siguiente(Ambito.postulacion, Etapa.valoracion, {Etapa.resumen}) is None


def test_una_etapa_ajena_al_ambito_no_encadena() -> None:
    assert etapa_siguiente(Ambito.licitacion, Etapa.indexacion, {Etapa.indexacion}) is None


def test_la_huella_depende_de_cada_componente() -> None:
    base = NuevoTrabajo(TipoPropietario.administracion, UNO, Ambito.licitacion, UNO, Etapa.lectura, UNO)
    iguales = NuevoTrabajo(TipoPropietario.administracion, uuid4(), Ambito.licitacion, UNO, Etapa.lectura, UNO)

    assert huella_trabajo(base) == huella_trabajo(iguales)
    for distinto in (
        NuevoTrabajo(TipoPropietario.administracion, UNO, Ambito.licitacion, UNO, Etapa.extraccion, UNO),
        NuevoTrabajo(TipoPropietario.administracion, UNO, Ambito.licitacion, UNO, Etapa.lectura, uuid4()),
        NuevoTrabajo(TipoPropietario.administracion, UNO, Ambito.licitacion, UNO, Etapa.lectura, UNO, "v2"),
        NuevoTrabajo(TipoPropietario.administracion, UNO, Ambito.licitacion, UNO, Etapa.lectura, UNO, "-", 2),
    ):
        assert huella_trabajo(distinto) != huella_trabajo(base)


def test_sin_etapas_registradas_despues_no_encadena_al_final_del_orden() -> None:
    assert etapa_siguiente(Ambito.repositorio, Etapa.lectura, {Etapa.lectura}) is None


def test_hora_utc_sin_zona_convierte_y_deja_pasar_la_que_no_tiene_zona() -> None:
    con_zona = datetime(2026, 12, 15, 5, 0, tzinfo=timezone(timedelta(hours=-5)))
    sin_zona = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001

    assert hora_utc_sin_zona(con_zona) == sin_zona
    assert hora_utc_sin_zona(sin_zona) is sin_zona


def test_crear_trabajo_nace_pendiente_y_sin_intentos() -> None:
    nuevo = NuevoTrabajo(TipoPropietario.empresa, UNO, Ambito.repositorio, UNO, Etapa.lectura, UNO, "v2", 3, "tp")
    ahora = datetime(2026, 12, 15, 10, 0)  # noqa: DTZ001

    trabajo = crear_trabajo(nuevo, UNO, ahora)

    assert (trabajo.id, trabajo.estado, trabajo.intentos, trabajo.token_reclamo, trabajo.latido) == (
        UNO,
        EstadoTrabajo.pendiente,
        0,
        None,
        None,
    )
    assert (trabajo.version_prompt, trabajo.version_ambito, trabajo.traceparent) == ("v2", 3, "tp")
    assert trabajo.huella_trabajo == huella_trabajo(nuevo)
    assert trabajo.creado_en == trabajo.actualizado_en == ahora


def test_la_causa_del_documento_es_la_de_la_primera_etapa_fallida() -> None:
    lectura = replace(_trabajo(Etapa.lectura, EstadoTrabajo.fallido), causa_fallo="lectura:pdf_cifrado")
    extraccion = replace(_trabajo(Etapa.extraccion, EstadoTrabajo.fallido), causa_fallo="modelo:json_invalido")

    assert causa_fallo_documento([extraccion, lectura]) == "lectura:pdf_cifrado"
    assert causa_fallo_documento([_trabajo(Etapa.lectura, EstadoTrabajo.hecho), extraccion]) == "modelo:json_invalido"


def test_sin_etapa_de_documento_fallida_no_hay_causa() -> None:
    validacion = replace(_trabajo(Etapa.validacion, EstadoTrabajo.fallido), causa_fallo="modelo:api")

    assert causa_fallo_documento([_trabajo(Etapa.lectura, EstadoTrabajo.hecho), validacion]) is None
    assert causa_fallo_documento([]) is None


def _trabajo_fallido(etapa: Etapa, causa: str | None) -> Trabajo:
    nuevo = NuevoTrabajo(TipoPropietario.empresa, uuid4(), Ambito.repositorio, uuid4(), etapa, uuid4())
    base = crear_trabajo(nuevo, uuid4(), datetime(2026, 12, 16, tzinfo=UTC))
    return replace(base, estado=EstadoTrabajo.fallido, causa_fallo=causa)


def test_la_causa_de_indexacion_fallida_lleva_siempre_el_prefijo() -> None:
    lectura = _trabajo_fallido(Etapa.lectura, "lectura:pdf_ilegible")
    propia = _trabajo_fallido(Etapa.indexacion, "indexacion:documento_retirado")
    infra = _trabajo_fallido(Etapa.indexacion, "infraestructura:RuntimeError")
    assert causa_indexacion_fallida([lectura, propia]) == "indexacion:documento_retirado"
    assert causa_indexacion_fallida([infra]) == "indexacion:infraestructura:RuntimeError"
    assert causa_indexacion_fallida([lectura]) is None
    assert causa_indexacion_fallida([_trabajo_fallido(Etapa.indexacion, None)]) is None
