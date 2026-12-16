"""G2: dos empresas sobre la misma licitación publicada, contra MariaDB y S3 (EBI-96)."""

import io
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.postulaciones import EstadoPostulacion, Postulacion, PostulacionExistente
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio
from secopilot.persistencia.postulaciones import PostulacionRepositorio, VinculoFila
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.postulaciones import (
    DocumentoInexistente,
    PostulacionInexistente,
    abrir_postulacion,
    asociar_evidencias,
    cargar_evidencias,
    listar_postulaciones,
    obtener_postulacion,
)
from secopilot.servicios.publicacion import publicar_licitacion
from secopilot.servicios.repositorio import abrir_contenido
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a, pliego_sint
from tests.integracion.test_extraccion_mariadb import LINEA, _salida
from tests.integracion.test_lectura_mariadb import AHORA, _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

OTRA = "SINT El proponente debe aportar la oferta."


def _contenedor(fabrica: sessionmaker[Session]) -> Contenedor:
    from secopilot.ia.modelo import ClienteSimulado, ClienteValidado

    contenedor = _contenedor_lectura(fabrica, Reloj(), {"lectura", "extraccion", "validacion", "indexacion"})
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.documentos_empresa = DocumentoEmpresaRepositorio(fabrica)
    contenedor.postulaciones = PostulacionRepositorio(fabrica)
    si = {"respalda": True, "motivo": "SINT si"}
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado([_salida(LINEA, OTRA), si, si]),
        concurrencia_max=1,
        precios=RAIZ / "prompts" / "precios.yaml",
    )
    return contenedor


def _publicada(contenedor: Contenedor) -> UUID:
    licitacion_id = _licitacion(contenedor)
    _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", pliego_sint(1, f"{LINEA}\n{OTRA}")))
    drenar(contenedor)
    publicar_licitacion(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    return licitacion_id


def test_dos_empresas_en_la_misma_licitacion(fabrica_cola: sessionmaker[Session]) -> None:
    # La base de la cola no se revierte entre pruebas: empresas propias.
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _publicada(contenedor)
    de_a, creada = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa_a)
    de_b, _ = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa_b)
    repetida, otra_vez = abrir_postulacion(contenedor, licitacion_id, owner_id=empresa_a)
    assert (creada, otra_vez, repetida) == (True, False, de_a)
    postulacion_id = de_a.postulacion.id
    primero, segundo = (x.requisito.id for x in de_a.requisitos)

    cargadas = cargar_evidencias(
        contenedor,
        postulacion_id,
        primero,
        [
            ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a())),
            ArchivoSubido("SINT-experiencia.pdf", io.BytesIO(certificado_experiencia_sint_a())),
        ],
        owner_id=empresa_a,
    )
    documentos = [x.documento.documento.id for x in cargadas.guardadas]
    drenar(contenedor)
    assert asociar_evidencias(contenedor, postulacion_id, segundo, documentos[:1], owner_id=empresa_a) == documentos[:1]
    asociar_evidencias(contenedor, postulacion_id, segundo, documentos[:1], owner_id=empresa_a)  # no se repite

    leida = obtener_postulacion(contenedor, postulacion_id, owner_id=empresa_a)
    assert [x.evidencias for x in leida.requisitos] == [documentos, documentos[:1]]
    assert leida.sin_evidencia == 0
    with pytest.raises(PostulacionInexistente):
        obtener_postulacion(contenedor, postulacion_id, owner_id=empresa_b)
    with pytest.raises(DocumentoInexistente):
        asociar_evidencias(contenedor, de_b.postulacion.id, primero, documentos, owner_id=empresa_b)
    assert listar_postulaciones(contenedor, owner_id=empresa_b) == [de_b]
    assert de_b.sin_evidencia == 2
    assert contenedor.postulaciones.vinculos(postulacion_id, owner_id=empresa_b) == []
    assert abrir_contenido(contenedor, documentos[0], owner_id=empresa_b) is None
    with fabrica_cola() as sesion:
        de_b_en_base = sesion.execute(
            select(func.count()).select_from(VinculoFila).where(VinculoFila.owner_id == empresa_b)
        ).scalar_one()
    assert de_b_en_base == 0


def test_una_sola_postulacion_por_empresa_y_licitacion(fabrica_cola: sessionmaker[Session]) -> None:
    empresa = OwnerId(uuid4())
    licitacion_id = _licitacion(_contenedor(fabrica_cola))
    repositorio = PostulacionRepositorio(fabrica_cola)
    postulacion = Postulacion(uuid4(), licitacion_id, EstadoPostulacion.borrador, AHORA)
    repositorio.crear(postulacion, owner_id=empresa)

    with pytest.raises(PostulacionExistente):
        repositorio.crear(Postulacion(uuid4(), licitacion_id, EstadoPostulacion.borrador, AHORA), owner_id=empresa)
    assert repositorio.listar(owner_id=empresa) == [postulacion]
