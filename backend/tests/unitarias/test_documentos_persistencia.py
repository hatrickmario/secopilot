"""Lo que de la tabla `documentos` y del almacén S3 se comprueba sin servicios (G1). El contrato real es G2."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.exc import IntegrityError

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.documentos import Documento, DocumentoExistente
from secopilot.persistencia.documentos import DocumentoRepositorio
from secopilot.persistencia.objetos import ConfigS3


def _documento(licitacion_id: UUID) -> Documento:
    return Documento(uuid4(), licitacion_id, "SINT-a.pdf", "a" * 64, 10, datetime(2026, 12, 15, tzinfo=UTC))


class _Sesion:
    def __init__(self, error: Exception | None = None) -> None:
        self.consultas: list[Any] = []
        self.error = error

    def add(self, fila: Any) -> None:
        pass

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(consulta)
        return type("_R", (), {"scalars": lambda self: type("_S", (), {"first": lambda self: None})()})()


class _Fabrica:
    def __init__(self, sesion: _Sesion) -> None:
        self.sesion = sesion

    def __call__(self) -> Any:
        sesion = self.sesion
        return type("_C", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})()

    def begin(self) -> Any:
        sesion = self.sesion

        def salir(self: Any, *a: Any) -> bool:
            if sesion.error is not None:
                raise sesion.error
            return False

        return type("_T", (), {"__enter__": lambda self: sesion, "__exit__": salir})()


def _integridad(mensaje: str, codigo: int = 1062) -> IntegrityError:
    return IntegrityError("INSERT", {}, Exception(codigo, mensaje))


def _crear(error: Exception) -> None:
    repositorio = DocumentoRepositorio(_Fabrica(_Sesion(error)))  # type: ignore[arg-type]
    repositorio.crear(_documento(uuid4()), owner_id=OWNER_ADMINISTRACION)


def test_la_violacion_de_la_huella_unica_es_documento_existente() -> None:
    with pytest.raises(DocumentoExistente):
        _crear(_integridad("Duplicate entry 'x-y' for key 'uq_documentos_licitacion_huella'"))


def test_el_codigo_1062_con_la_columna_de_la_huella_tambien_es_documento_existente() -> None:
    with pytest.raises(DocumentoExistente):
        _crear(_integridad("Duplicate entry for documentos.licitacion_id, documentos.huella_sha256"))


def test_cualquier_otra_violacion_de_integridad_sale_tal_cual() -> None:
    fk = _integridad(
        "Cannot add or update a child row: a foreign key constraint fails (`fk_documentos_licitacion`)", 1452
    )
    pk = _integridad("Duplicate entry 'x' for key 'PRIMARY'")

    for error in (fk, pk):
        with pytest.raises(IntegrityError) as capturado:
            _crear(error)
        assert capturado.value is error


def test_eliminar_borra_solo_el_documento_de_esa_licitacion_y_ese_propietario() -> None:
    sesion = _Sesion()
    licitacion_id, documento_id = uuid4(), uuid4()

    DocumentoRepositorio(_Fabrica(sesion)).eliminar(  # type: ignore[arg-type]
        documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION
    )

    sql = str(sesion.consultas[-1].compile(dialect=MariaDBDialect())).replace("\n", " ")
    assert sql.startswith("DELETE FROM documentos WHERE")
    for condicion in ("documentos.id = ", "documentos.licitacion_id = ", "documentos.owner_id = "):
        assert condicion in sql


def test_obtener_por_huella_filtra_por_licitacion_huella_y_propietario() -> None:
    sesion = _Sesion()

    resultado = DocumentoRepositorio(_Fabrica(sesion)).obtener_por_huella(  # type: ignore[arg-type]
        uuid4(), "a" * 64, owner_id=OWNER_ADMINISTRACION
    )

    sql = str(sesion.consultas[-1].compile(dialect=MariaDBDialect())).replace("\n", " ")
    assert resultado is None
    for condicion in ("documentos.licitacion_id = ", "documentos.huella_sha256 = ", "documentos.owner_id = "):
        assert condicion in sql


def test_la_clave_secreta_de_s3_es_un_secreto_y_no_sale_en_la_representacion() -> None:
    valor = "SINT-valor-opaco"
    config = ConfigS3(clave_secreta=SecretStr(valor))

    assert isinstance(config.clave_secreta, SecretStr)
    assert config.clave_secreta.get_secret_value() == valor
    assert valor not in repr(config)
    assert valor not in str(config)
