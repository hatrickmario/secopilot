"""G2: el índice de fragmentos sobre Qdrant real (puerto 16333 de `compose.test.yml`) con dos empresas (EBI-131).

Comprueba lo que el modo local de `qdrant-client` (G1) no garantiza: la colección con el vector denso y el disperso con
`modifier: idf`, el filtro por `owner_id` en el servidor y la etapa `indexacion` completa sobre MariaDB y Versity.
"""

import io
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from qdrant_client import QdrantClient, models
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import trocear
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, Etapa, TipoPropietario
from secopilot.ia.embebedor import EmbebedorDeterminista
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.bloques import BloqueRepositorio
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio, DocumentoRepositorio
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.indice import IndiceFragmentosQdrant
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.trabajos import cola
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import (
    OBJETO_SOCIAL_SINT_A,
    certificado_existencia_sint_a,
    certificado_experiencia_sint_a,
)
from tests.integracion.test_documentos_mariadb import CONFIG_S3
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

URL_QDRANT = "http://127.0.0.1:16333"
CONTRATO = "Desarrollo y mantenimiento de un sistema de información para la gestión documental"


@pytest.fixture
def cliente() -> Iterator[QdrantClient]:
    conexion = QdrantClient(url=URL_QDRANT, check_compatibility=False)
    yield conexion
    conexion.close()


@pytest.fixture
def coleccion(cliente: QdrantClient) -> Iterator[str]:
    """Una colección propia por prueba: el Qdrant de G2 no se vacía entre pruebas."""
    nombre = f"SINT-fragmentos-{uuid4()}"
    yield nombre
    cliente.delete_collection(nombre)


def _fragmentos(owner_id: OwnerId, documento_id: UUID, *lineas: str) -> list:  # type: ignore[type-arg]
    bloques = [
        Bloque(uuid4(), documento_id, 1, i, TipoBloque.fila_tabla, linea, (0.0, 0.0, 1.0, 1.0), "p. 1")
        for i, linea in enumerate(lineas)
    ]
    return trocear(bloques, tipo_propietario=TipoPropietario.empresa, owner_id=owner_id)


def test_la_coleccion_lleva_el_denso_y_el_disperso_con_idf(cliente: QdrantClient, coleccion: str) -> None:
    indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    empresa = OwnerId(uuid4())
    indice.indexar(_fragmentos(empresa, uuid4(), OBJETO_SOCIAL_SINT_A), owner_id=empresa)

    parametros = cliente.get_collection(coleccion).config.params
    assert parametros.vectors["denso"].size == 1024  # type: ignore[index]
    assert parametros.sparse_vectors is not None
    assert parametros.sparse_vectors["lexico"].modifier == models.Modifier.IDF


def test_dos_empresas_en_la_misma_coleccion_no_se_ven(cliente: QdrantClient, coleccion: str) -> None:
    indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    doc_a, doc_b, otro_a = uuid4(), uuid4(), uuid4()
    indice.indexar(_fragmentos(empresa_a, doc_a, OBJETO_SOCIAL_SINT_A), owner_id=empresa_a)
    indice.indexar(_fragmentos(empresa_a, otro_a, CONTRATO), owner_id=empresa_a)
    indice.indexar(_fragmentos(empresa_b, doc_b, OBJETO_SOCIAL_SINT_A), owner_id=empresa_b)

    de_a = indice.buscar(OBJETO_SOCIAL_SINT_A, owner_id=empresa_a)
    assert de_a.lexica[0].payload["documento_id"] == str(doc_a)
    assert {h.payload["owner_id"] for h in de_a.lexica + de_a.densa} == {str(empresa_a)}
    assert {h.payload["documento_id"] for h in de_a.densa} == {str(doc_a), str(otro_a)}
    de_b = indice.buscar(OBJETO_SOCIAL_SINT_A, owner_id=empresa_b)
    assert {h.payload["documento_id"] for h in de_b.lexica + de_b.densa} == {str(doc_b)}
    ajena = indice.buscar(OBJETO_SOCIAL_SINT_A, owner_id=OwnerId(uuid4()))
    assert (ajena.densa, ajena.lexica) == ([], [])
    solo_otro = indice.buscar("desarrollo", owner_id=empresa_a, doc_ids=[otro_a])
    assert {h.payload["documento_id"] for h in solo_otro.lexica + solo_otro.densa} == {str(otro_a)}
    assert indice.buscar("desarrollo", owner_id=empresa_b, doc_ids=[otro_a]).lexica == []


def test_indexar_es_idempotente_y_borrar_solo_toca_el_documento_de_esa_empresa(
    cliente: QdrantClient, coleccion: str
) -> None:
    indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    documento = uuid4()
    fragmentos_a = _fragmentos(empresa_a, documento, OBJETO_SOCIAL_SINT_A, CONTRATO)
    indice.indexar(fragmentos_a, owner_id=empresa_a)
    indice.indexar(fragmentos_a, owner_id=empresa_a)
    indice.indexar(_fragmentos(empresa_b, documento, OBJETO_SOCIAL_SINT_A), owner_id=empresa_b)
    assert len(indice.buscar("desarrollo", owner_id=empresa_a).lexica) == 2

    indice.borrar(documento, owner_id=empresa_a)

    assert indice.buscar("desarrollo", owner_id=empresa_a).lexica == []
    assert len(indice.buscar("desarrollo", owner_id=empresa_b).lexica) == 1


def _contenedor(fabrica: sessionmaker[Session], indice: IndiceFragmentosQdrant) -> Contenedor:
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, Reloj()),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        Reloj(),
        {"lectura", "indexacion"},
        ejecuciones=AlmacenEjecucionesSql(fabrica),
        documentos=DocumentoRepositorio(fabrica),
        documentos_empresa=DocumentoEmpresaRepositorio(fabrica),
        bloques=BloqueRepositorio(fabrica),
        objetos=AlmacenObjetosS3.desde_config(CONFIG_S3),
        indice=indice,
    )


def _subir(contenedor: Contenedor, empresa: OwnerId, contenido: bytes, nombre: str) -> UUID:
    resultado = cargar(contenedor, [ArchivoSubido(nombre, io.BytesIO(contenido))], owner_id=empresa)
    assert resultado.rechazados == []
    return resultado.guardados[0].documento.id


def test_la_indexacion_del_repositorio_escribe_en_qdrant_y_el_recuento_en_la_cola(
    fabrica_cola: sessionmaker[Session], cliente: QdrantClient, coleccion: str
) -> None:
    # La base de la cola no se revierte entre pruebas: empresas propias.
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    contenedor = _contenedor(fabrica_cola, indice)
    de_a = _subir(contenedor, empresa_a, certificado_existencia_sint_a(), "SINT-existencia.pdf")
    de_b = _subir(contenedor, empresa_b, certificado_experiencia_sint_a(), "SINT-experiencia.pdf")

    assert drenar(contenedor) >= 4  # dos lecturas y dos indexaciones, más lo que dejaron otras pruebas

    (a,) = listar_documentos(contenedor, owner_id=empresa_a)
    (b,) = listar_documentos(contenedor, owner_id=empresa_b)
    assert (a.documento.id, a.estado) == (de_a, EstadoDocumento.procesado)
    assert (b.documento.id, b.estado) == (de_b, EstadoDocumento.procesado)
    assert a.lectura is not None
    assert b.lectura is not None
    assert a.lectura.fragmentos is not None
    assert b.lectura.fragmentos is not None
    assert a.lectura.fragmentos >= 1
    assert b.lectura.fragmentos >= 1
    # el recuento de la cola es el del índice, y cada empresa solo ve lo suyo
    en_a = indice.buscar(OBJETO_SOCIAL_SINT_A, owner_id=empresa_a, limite=100)
    assert len(en_a.densa) == a.lectura.fragmentos
    assert en_a.lexica[0].payload["documento_id"] == str(de_a)
    # «sint» está en los dos documentos: la empresa A puede puntuar el suyo, nunca el de B
    ajenos = {h.payload["documento_id"] for h in indice.buscar("SINT-C-001", owner_id=empresa_a, limite=100).lexica}
    assert ajenos <= {str(de_a)}
    en_b = indice.buscar("SINT-C-001", owner_id=empresa_b, limite=100)
    assert en_b.lexica
    assert {h.payload["pagina"] for h in en_b.densa} == {1, 3}  # la página 2 no tiene texto
    assert len(en_b.densa) == b.lectura.fragmentos


def test_un_embebedor_roto_deja_indexacion_fallida_y_no_toca_a_la_otra_empresa(
    fabrica_cola: sessionmaker[Session], cliente: QdrantClient, coleccion: str
) -> None:
    class Roto:
        dimension = 1024

        def embeber(self, textos: list[str]) -> list[list[float]]:
            if any("SINT-C-001" in t for t in textos):
                raise RuntimeError("SINT-fallo")
            return EmbebedorDeterminista().embeber(textos)

    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola, IndiceFragmentosQdrant(cliente, coleccion, Roto()))
    _subir(contenedor, empresa_a, certificado_existencia_sint_a(), "SINT-existencia.pdf")
    _subir(contenedor, empresa_b, certificado_experiencia_sint_a(), "SINT-experiencia.pdf")

    drenar(contenedor)

    (a,) = listar_documentos(contenedor, owner_id=empresa_a)
    (b,) = listar_documentos(contenedor, owner_id=empresa_b)
    assert a.estado is EstadoDocumento.procesado
    assert b.estado is EstadoDocumento.indexacion_fallida
    assert b.causa_fallo == "indexacion:infraestructura:RuntimeError"
    assert b.lectura is not None
    assert b.lectura.fragmentos is None


def test_volver_a_leer_borra_el_recuento_y_reindexar_lo_repone(
    fabrica_cola: sessionmaker[Session], cliente: QdrantClient, coleccion: str
) -> None:
    empresa = OwnerId(uuid4())
    indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    contenedor = _contenedor(fabrica_cola, indice)
    documento = _subir(contenedor, empresa, certificado_existencia_sint_a(), "SINT-existencia.pdf")
    drenar(contenedor)
    resumen = contenedor.bloques.resumen(documento, ambito_id=empresa, owner_id=empresa)
    assert resumen is not None
    assert resumen.fragmentos is not None
    primero = resumen.fragmentos
    assert primero >= 1

    cola.encolar(  # una versión nueva del ámbito: se lee otra vez y `cerrar` reemplaza la lectura
        contenedor,
        tipo_propietario=TipoPropietario.empresa,
        owner_id=empresa,
        ambito=Ambito.repositorio,
        ambito_id=empresa,
        etapa=Etapa.lectura,
        unidad_id=documento,
        version_ambito=2,
    )
    drenar(contenedor, etapas={"lectura"})
    releido = contenedor.bloques.resumen(documento, ambito_id=empresa, owner_id=empresa)
    assert releido is not None
    assert releido.fragmentos is None  # la lectura nueva no trae recuento hasta que se indexe

    drenar(contenedor)
    reindexado = contenedor.bloques.resumen(documento, ambito_id=empresa, owner_id=empresa)
    assert reindexado is not None
    assert reindexado.fragmentos == primero
    assert len(indice.buscar(OBJETO_SOCIAL_SINT_A, owner_id=empresa, limite=100).densa) == primero  # sin duplicados
