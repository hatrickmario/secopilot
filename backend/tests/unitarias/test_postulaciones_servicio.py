"""Postulaciones con almacenes en memoria: lo que la aceptación no puede provocar por la API (EBI-96)."""

import io
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import Causa
from secopilot.dominio.postulaciones import PostulacionEnviada
from secopilot.dominio.trabajos import EstadoDocumento
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.postulaciones import (
    DocumentoNoVinculable,
    abrir_postulacion,
    asociar_evidencias,
    cargar_evidencias,
    obtener_postulacion,
)
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.servicios.requisitos import RequisitoInexistente
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a
from tests.unitarias.publicar import publicar_en_almacen
from tests.unitarias.test_extraccion_servicio import AHORA, _propuesta, _salida
from tests.unitarias.test_validacion_servicio import SI, _contenedor, _preparar

EMPRESA = OwnerId(uuid4())


def _publicada(contenedor: Contenedor) -> UUID:
    licitacion_id, _ = _preparar(contenedor)
    drenar(contenedor)
    assert publicar_en_almacen(contenedor, licitacion_id, AHORA)
    return licitacion_id


def _con_postulacion() -> tuple[Contenedor, UUID, UUID]:
    """El contenedor (sin la etapa `indexacion`), la postulación y su único requisito."""
    contenedor = _contenedor(_salida(_propuesta()), SI)
    detalle, creada = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=EMPRESA)
    assert creada
    (unico,) = detalle.requisitos
    return contenedor, detalle.postulacion.id, unico.requisito.id


def _pdf(nombre: str = "SINT-a.pdf") -> ArchivoSubido:
    return ArchivoSubido(nombre, io.BytesIO(certificado_existencia_sint_a()))


def test_si_otra_peticion_la_abre_a_la_vez_se_devuelve_la_suya(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _contenedor(_salida(_propuesta()), SI)
    licitacion_id = _publicada(contenedor)
    primera, _ = abrir_postulacion(contenedor, licitacion_id, owner_id=EMPRESA)
    original = contenedor.postulaciones.obtener_por_licitacion
    respuestas: list[Any] = [None]  # la primera consulta todavía no la ve
    monkeypatch.setattr(
        contenedor.postulaciones,
        "obtener_por_licitacion",
        lambda *a, **k: respuestas.pop() if respuestas else original(*a, **k),
    )
    # `crear` de la memoria también consulta: se fuerza el choque que daría la restricción única.
    from secopilot.dominio.postulaciones import PostulacionExistente

    def crear(*_: Any, **__: Any) -> None:
        raise PostulacionExistente

    monkeypatch.setattr(contenedor.postulaciones, "crear", crear)

    segunda, creada = abrir_postulacion(contenedor, licitacion_id, owner_id=EMPRESA)

    assert not creada
    assert segunda.postulacion == primera.postulacion


def test_un_documento_procesado_sin_indexar_no_se_puede_asociar() -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    documento_id = cargar(contenedor, [_pdf()], owner_id=EMPRESA).guardados[0].documento.id
    drenar(contenedor)

    with pytest.raises(DocumentoNoVinculable) as error:
        asociar_evidencias(contenedor, postulacion_id, requisito_id, [documento_id], owner_id=EMPRESA)

    assert error.value.estado is EstadoDocumento.procesado
    assert obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).sin_evidencia == 1


def test_un_requisito_de_otra_licitacion_no_vale_y_no_se_guarda_el_archivo() -> None:
    contenedor = _contenedor(_salida(_propuesta()), SI, _salida(_propuesta()), SI)
    una, _ = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=EMPRESA)
    otra, _ = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=EMPRESA)
    ajeno = otra.requisitos[0].requisito.id

    with pytest.raises(RequisitoInexistente):
        asociar_evidencias(contenedor, una.postulacion.id, ajeno, [], owner_id=EMPRESA)
    with pytest.raises(RequisitoInexistente):
        cargar_evidencias(contenedor, una.postulacion.id, ajeno, [_pdf()], owner_id=EMPRESA)
    assert listar_documentos(contenedor, owner_id=EMPRESA) == []


def test_el_mismo_archivo_dos_veces_en_una_peticion_se_asocia_una_vez() -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()

    resultado = cargar_evidencias(
        contenedor,
        postulacion_id,
        requisito_id,
        [_pdf(), _pdf("SINT-b.pdf"), ArchivoSubido("SINT-c.txt", io.BytesIO(b"SINT"))],
        owner_id=EMPRESA,
    )

    (guardada,) = resultado.guardadas
    assert not guardada.existente
    assert [(x.nombre, x.causa) for x in resultado.rechazadas] == [("SINT-c.txt", Causa.formato_no_admitido)]
    (requisito,) = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).requisitos
    assert requisito.evidencias == [guardada.documento.documento.id]


def test_un_put_quita_un_documento_y_anade_otro_a_la_vez() -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    contenedor.etapas._activas = None  # con `indexacion`: el documento nuevo tiene que ser vinculable
    (viejo,) = cargar_evidencias(contenedor, postulacion_id, requisito_id, [_pdf()], owner_id=EMPRESA).guardadas
    archivo = ArchivoSubido("SINT-b.pdf", io.BytesIO(certificado_experiencia_sint_a()))
    nuevo = cargar(contenedor, [archivo], owner_id=EMPRESA).guardados[0].documento.id
    drenar(contenedor)

    assert asociar_evidencias(contenedor, postulacion_id, requisito_id, [nuevo], owner_id=EMPRESA) == [nuevo]

    (requisito,) = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).requisitos
    assert requisito.evidencias == [nuevo]
    assert viejo.documento.documento.id in {x.documento.id for x in listar_documentos(contenedor, owner_id=EMPRESA)}


def test_un_put_no_vuelve_a_vincular_sin_validar_lo_que_otro_put_quito(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    archivos = [_pdf(), ArchivoSubido("SINT-b.pdf", io.BytesIO(certificado_experiencia_sint_a()))]
    cargadas = cargar_evidencias(contenedor, postulacion_id, requisito_id, archivos, owner_id=EMPRESA)
    uno, sin_indexar = [x.documento.documento.id for x in cargadas.guardadas]  # aquí no hay `indexacion`
    drenar(contenedor)
    original = contenedor.postulaciones.reemplazar
    pendientes = [lambda: asociar_evidencias(contenedor, postulacion_id, requisito_id, [uno], owner_id=EMPRESA)]

    def reemplazar(*a: Any, **k: Any) -> None:
        if pendientes:  # otra petición lo quita entre la lectura y la escritura
            pendientes.pop()()
        original(*a, **k)

    monkeypatch.setattr(contenedor.postulaciones, "reemplazar", reemplazar)

    with pytest.raises(DocumentoNoVinculable):
        asociar_evidencias(contenedor, postulacion_id, requisito_id, [uno, sin_indexar], owner_id=EMPRESA)

    (requisito,) = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).requisitos
    assert requisito.evidencias == [uno]


def test_reemplazar_no_toca_las_evidencias_de_otra_empresa() -> None:
    contenedor, postulacion_id, requisito_id = _con_postulacion()
    documento_id = (
        cargar_evidencias(contenedor, postulacion_id, requisito_id, [_pdf()], owner_id=EMPRESA)
        .guardadas[0]
        .documento.documento.id
    )

    with pytest.raises(PostulacionEnviada):  # para otra empresa no hay borrador que reemplazar
        contenedor.postulaciones.reemplazar(
            postulacion_id, requisito_id, [], owner_id=OwnerId(uuid4()), creado_en=contenedor.reloj()
        )

    (requisito,) = obtener_postulacion(contenedor, postulacion_id, owner_id=EMPRESA).requisitos
    assert requisito.evidencias == [documento_id]
