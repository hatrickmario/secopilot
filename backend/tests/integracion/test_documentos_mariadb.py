"""G2: documentos en MariaDB (huella única por licitación) y originales en Versity S3 (change `adjuntar-pdf`)."""

import hashlib
import io
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Documento, DocumentoExistente, clave_objeto
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.persistencia.documentos import DocumentoRepositorio
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from tests.fabricas.pdf import pliego_sint
from tests.integracion.conftest import HOST

EMPRESA = OwnerId(uuid4())
AHORA = datetime(2026, 12, 15, 10, 0, 0, 123456, tzinfo=UTC)
# Credenciales fijas de `compose.test.yml`; el puerto de Versity es el de pruebas.
CONFIG_S3 = Config(
    s3_endpoint=f"http://{HOST}:17070",
    s3_clave_acceso="secopilot_test",
    s3_clave_secreta=SecretStr("secopilot_test_secreto"),
    s3_bucket="secopilot-test",
)


def _licitacion(fabrica: sessionmaker[Session], codigo: str) -> UUID:
    ficha = FichaSecop(codigo, None, None, None, None, None, None, None, f"https://x/{codigo}")
    licitacion = Licitacion(uuid4(), codigo, EstadoLicitacion.borrador, ficha, AHORA, None)
    LicitacionRepositorio(fabrica).crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _documento(licitacion_id: UUID, contenido: bytes, nombre: str = "SINT-pliego.pdf") -> Documento:
    return Documento(uuid4(), licitacion_id, nombre, hashlib.sha256(contenido).hexdigest(), len(contenido), AHORA)


def test_el_documento_guardado_vuelve_igual_y_la_licitacion_trae_su_version(fabrica: sessionmaker[Session]) -> None:
    licitacion_id = _licitacion(fabrica, "SINT-G2-DOC-001")
    repositorio = DocumentoRepositorio(fabrica)
    documento = _documento(licitacion_id, pliego_sint())

    repositorio.crear(documento, owner_id=OWNER_ADMINISTRACION)

    assert repositorio.obtener(documento.id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION) == documento
    assert repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION) == [documento]
    licitacion = LicitacionRepositorio(fabrica).obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert licitacion is not None
    assert licitacion.version_extraccion == 1


def test_la_misma_huella_en_la_misma_licitacion_es_un_duplicado(fabrica: sessionmaker[Session]) -> None:
    licitacion_id = _licitacion(fabrica, "SINT-G2-DOC-002")
    otra = _licitacion(fabrica, "SINT-G2-DOC-003")
    repositorio = DocumentoRepositorio(fabrica)
    contenido = pliego_sint(texto="SINT duplicado")
    repositorio.crear(_documento(licitacion_id, contenido), owner_id=OWNER_ADMINISTRACION)

    with pytest.raises(DocumentoExistente):
        repositorio.crear(_documento(licitacion_id, contenido, "SINT-copia.pdf"), owner_id=OWNER_ADMINISTRACION)
    repositorio.crear(_documento(otra, contenido), owner_id=OWNER_ADMINISTRACION)  # en otra licitación sí vale

    assert len(repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION)) == 1


def test_una_licitacion_inexistente_es_un_error_de_integridad_y_no_un_duplicado(fabrica: sessionmaker[Session]) -> None:
    repositorio = DocumentoRepositorio(fabrica)

    with pytest.raises(IntegrityError):  # la FK, no `uq_documentos_licitacion_huella`
        repositorio.crear(_documento(uuid4(), pliego_sint(texto="SINT fk")), owner_id=OWNER_ADMINISTRACION)


def test_se_busca_por_huella_y_se_elimina_con_licitacion_y_propietario(fabrica: sessionmaker[Session]) -> None:
    licitacion_id = _licitacion(fabrica, "SINT-G2-DOC-005")
    repositorio = DocumentoRepositorio(fabrica)
    documento = _documento(licitacion_id, pliego_sint(texto="SINT huella"))
    repositorio.crear(documento, owner_id=OWNER_ADMINISTRACION)

    assert (
        repositorio.obtener_por_huella(licitacion_id, documento.huella_sha256, owner_id=OWNER_ADMINISTRACION)
        == documento
    )
    assert repositorio.obtener_por_huella(licitacion_id, documento.huella_sha256, owner_id=EMPRESA) is None
    repositorio.eliminar(documento.id, licitacion_id=licitacion_id, owner_id=EMPRESA)
    assert repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION) == [documento]
    repositorio.eliminar(documento.id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION) == []
    repositorio.crear(_documento(licitacion_id, pliego_sint(texto="SINT huella")), owner_id=OWNER_ADMINISTRACION)


def test_un_documento_no_se_lee_con_otro_propietario(fabrica: sessionmaker[Session]) -> None:
    licitacion_id = _licitacion(fabrica, "SINT-G2-DOC-004")
    repositorio = DocumentoRepositorio(fabrica)
    documento = _documento(licitacion_id, pliego_sint(texto="SINT propio"))
    repositorio.crear(documento, owner_id=OWNER_ADMINISTRACION)

    assert repositorio.listar(licitacion_id, owner_id=EMPRESA) == []
    assert repositorio.obtener(documento.id, licitacion_id=licitacion_id, owner_id=EMPRESA) is None


@pytest.fixture
def almacen() -> AlmacenObjetosS3:
    return AlmacenObjetosS3.desde_config(CONFIG_S3)


def test_el_original_se_guarda_y_se_recupera_con_el_mismo_sha256(almacen: AlmacenObjetosS3) -> None:
    licitacion_id, documento_id = uuid4(), uuid4()
    clave = clave_objeto(licitacion_id, documento_id)
    contenido = pliego_sint(paginas=3, texto="SINT versity")
    try:
        almacen.guardar(clave, io.BytesIO(contenido), owner_id=OWNER_ADMINISTRACION)

        trozos = almacen.abrir(clave, owner_id=OWNER_ADMINISTRACION)
        assert trozos is not None
        recuperado = b"".join(trozos)
        assert recuperado == contenido
        assert hashlib.sha256(recuperado).hexdigest() == hashlib.sha256(contenido).hexdigest()
    finally:
        almacen.eliminar(clave, owner_id=OWNER_ADMINISTRACION)
    assert almacen.abrir(clave, owner_id=OWNER_ADMINISTRACION) is None
