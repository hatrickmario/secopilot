"""G2: repositorio de documentos de la empresa en MariaDB y Versity, con dos perfiles (EBI-94, `repositorio-empresa`).

Comprueba lo que G1 no puede: la columna generada `ambito_id` y su índice único, que dos empresas no se ven en la base ni
en S3, y que la etapa `lectura` del ámbito `repositorio` escribe bloques y resumen solo para su empresa.
"""

import io
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import (
    ClaveAjena,
    Documento,
    DocumentoEmpresa,
    DocumentoExistente,
    clave_objeto_empresa,
)
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.trabajos import Cierre, EstadoDocumento, EstadoTrabajo, Etapa
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.bloques import BloqueRepositorio
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio, DocumentoFila, DocumentoRepositorio
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.lectura import leer_documento
from secopilot.servicios.repositorio import abrir_contenido, cargar, listar_documentos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a, certificado_experiencia_sint_a
from tests.integracion.test_documentos_mariadb import CONFIG_S3
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

EMPRESA_A = OwnerId(uuid4())
EMPRESA_B = OwnerId(uuid4())
AHORA = datetime(2026, 12, 16, 10, 0, 0, 123456, tzinfo=UTC)


def _documento(huella: str = "a" * 64) -> DocumentoEmpresa:
    return DocumentoEmpresa(uuid4(), "SINT-ñandú.pdf", huella, 10, AHORA)


def test_el_documento_de_empresa_vuelve_igual_y_solo_para_su_empresa(fabrica: sessionmaker[Session]) -> None:
    repositorio = DocumentoEmpresaRepositorio(fabrica)
    documento = _documento()

    repositorio.crear(documento, owner_id=EMPRESA_A)

    assert repositorio.obtener(documento.id, owner_id=EMPRESA_A) == documento
    assert repositorio.obtener_por_huella(documento.huella_sha256, owner_id=EMPRESA_A) == documento
    assert repositorio.listar(owner_id=EMPRESA_A) == [documento]
    assert repositorio.obtener(documento.id, owner_id=EMPRESA_B) is None
    assert repositorio.obtener_por_huella(documento.huella_sha256, owner_id=EMPRESA_B) is None
    assert repositorio.listar(owner_id=EMPRESA_B) == []
    repositorio.eliminar(documento.id, owner_id=EMPRESA_B)
    assert repositorio.obtener(documento.id, owner_id=EMPRESA_A) == documento
    repositorio.eliminar(documento.id, owner_id=EMPRESA_A)
    assert repositorio.obtener(documento.id, owner_id=EMPRESA_A) is None


def test_la_columna_generada_es_la_empresa_y_la_huella_es_unica_por_empresa(fabrica: sessionmaker[Session]) -> None:
    repositorio = DocumentoEmpresaRepositorio(fabrica)
    documento = _documento()
    repositorio.crear(documento, owner_id=EMPRESA_A)

    with pytest.raises(DocumentoExistente):
        repositorio.crear(_documento(documento.huella_sha256), owner_id=EMPRESA_A)
    repositorio.crear(_documento(documento.huella_sha256), owner_id=EMPRESA_B)  # otra empresa: no es duplicado

    with fabrica() as sesion:
        fila = sesion.execute(select(DocumentoFila).where(DocumentoFila.id == documento.id)).scalar_one()
        assert (fila.licitacion_id, fila.ambito_id, fila.tipo_propietario) == (None, EMPRESA_A, "empresa")


def test_la_misma_huella_en_una_licitacion_y_en_un_repositorio_no_choca(fabrica: sessionmaker[Session]) -> None:
    ficha = FichaSecop("SINT-G2-REP-001", None, None, None, None, None, None, None, "https://x/SINT-G2-REP-001")
    licitacion = Licitacion(uuid4(), "SINT-G2-REP-001", EstadoLicitacion.borrador, ficha, AHORA, None)
    LicitacionRepositorio(fabrica).crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    huella = "c" * 64
    DocumentoRepositorio(fabrica).crear(
        Documento(uuid4(), licitacion.id, "SINT-a.pdf", huella, 10, AHORA), owner_id=OWNER_ADMINISTRACION
    )

    DocumentoEmpresaRepositorio(fabrica).crear(_documento(huella), owner_id=EMPRESA_A)

    assert DocumentoRepositorio(fabrica).listar(licitacion.id, owner_id=OWNER_ADMINISTRACION) != []
    assert len(DocumentoEmpresaRepositorio(fabrica).listar(owner_id=EMPRESA_A)) == 1


def _contenedor(fabrica: sessionmaker[Session]) -> Contenedor:
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, Reloj()),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        Reloj(),
        {"lectura"},
        ejecuciones=AlmacenEjecucionesSql(fabrica),
        documentos=DocumentoRepositorio(fabrica),
        documentos_empresa=DocumentoEmpresaRepositorio(fabrica),
        bloques=BloqueRepositorio(fabrica),
        objetos=AlmacenObjetosS3.desde_config(CONFIG_S3),
    )


def _subir(contenedor: Contenedor, empresa: OwnerId, contenido: bytes, nombre: str = "SINT-a.pdf") -> UUID:
    resultado = cargar(contenedor, [ArchivoSubido(nombre, io.BytesIO(contenido))], owner_id=empresa)
    assert resultado.rechazados == []
    return resultado.guardados[0].documento.id


def test_dos_empresas_no_se_ven_ni_en_la_base_ni_en_s3(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    contenido = certificado_existencia_sint_a()
    de_a = _subir(contenedor, EMPRESA_A, contenido)
    de_b = _subir(contenedor, EMPRESA_B, contenido)  # el mismo PDF en otro repositorio no es un duplicado

    duplicado = cargar(contenedor, [ArchivoSubido("SINT-a.pdf", io.BytesIO(contenido))], owner_id=EMPRESA_A)

    assert [r.causa.value for r in duplicado.rechazados] == ["duplicado"]
    assert [d.documento.id for d in listar_documentos(contenedor, owner_id=EMPRESA_A)] == [de_a]
    assert [d.documento.id for d in listar_documentos(contenedor, owner_id=EMPRESA_B)] == [de_b]
    assert abrir_contenido(contenedor, de_a, owner_id=EMPRESA_B) is None
    propio = abrir_contenido(contenedor, de_a, owner_id=EMPRESA_A)
    assert propio is not None
    assert b"".join(propio[1]) == contenido
    with pytest.raises(ClaveAjena):  # S3 rechaza la clave de una empresa con el propietario de otra
        contenedor.objetos.abrir(clave_objeto_empresa(EMPRESA_A, de_a), owner_id=EMPRESA_B)


def test_la_lectura_del_repositorio_escribe_el_resumen_solo_para_su_empresa(
    fabrica_cola: sessionmaker[Session],
) -> None:
    # La base de la cola no se revierte entre pruebas: empresas propias para no chocar con las huellas de otra prueba.
    empresa_a, empresa_b = OwnerId(uuid4()), OwnerId(uuid4())
    contenedor = _contenedor(fabrica_cola)
    de_a = _subir(contenedor, empresa_a, certificado_experiencia_sint_a(), "SINT-experiencia.pdf")
    de_b = _subir(contenedor, empresa_b, certificado_existencia_sint_a(), "SINT-existencia.pdf")

    assert drenar(contenedor) >= 2

    (a,) = listar_documentos(contenedor, owner_id=empresa_a)
    (b,) = listar_documentos(contenedor, owner_id=empresa_b)
    assert (a.documento.id, a.estado) == (de_a, EstadoDocumento.procesado)
    assert a.lectura is not None
    assert (a.lectura.paginas, a.lectura.paginas_requieren_ocr) == (3, (2,))
    assert (b.documento.id, b.estado) == (de_b, EstadoDocumento.procesado)
    assert b.lectura is not None
    assert (b.lectura.paginas, b.lectura.paginas_requieren_ocr) == (1, ())
    propios, total = contenedor.bloques.listar(de_a, ambito_id=empresa_a, owner_id=empresa_a, limite=50)
    assert propios
    assert total > 0
    assert contenedor.bloques.listar(de_a, ambito_id=empresa_b, owner_id=empresa_b, limite=50) == ([], 0)


def test_un_documento_de_empresa_borrado_entre_reclamar_y_cerrar_falla_sin_bloques(
    fabrica_cola: sessionmaker[Session],
) -> None:
    empresa = OwnerId(uuid4())  # la base de la cola no se revierte entre pruebas
    contenedor = _contenedor(fabrica_cola)
    drenar(contenedor)  # trabajos que dejaron otras pruebas: el siguiente reclamo ha de ser el de este documento
    documento = _subir(contenedor, empresa, certificado_existencia_sint_a())
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.unidad_id == documento
    assert trabajo.token_reclamo is not None
    resultado = leer_documento(contenedor, trabajo)
    contenedor.documentos_empresa.eliminar(documento, owner_id=empresa)

    assert (
        contenedor.trabajos.cerrar(trabajo.id, trabajo.token_reclamo, EstadoTrabajo.hecho, resultado=resultado)
        is Cierre.escrito
    )

    cerrado = contenedor.trabajos.obtener(trabajo.id)
    assert cerrado is not None
    assert (cerrado.estado, cerrado.causa_fallo) == (EstadoTrabajo.fallido, "lectura:documento_retirado")
    assert contenedor.bloques.listar(documento, ambito_id=empresa, owner_id=empresa, limite=50) == ([], 0)
    assert contenedor.bloques.resumen(documento, ambito_id=empresa, owner_id=empresa) is None
