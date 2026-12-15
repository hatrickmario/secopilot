"""Reglas puras de trabajos: estado de un documento, encadenado y huella (ADR-008 §3.7)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from secopilot.dominio.trabajos import (
    Ambito,
    EstadoDocumento,
    EstadoTrabajo,
    Etapa,
    NuevoTrabajo,
    TipoPropietario,
    Trabajo,
    estado_documento,
    etapa_siguiente,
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
