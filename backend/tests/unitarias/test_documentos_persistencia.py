"""Lo que de la tabla `documentos` y del almacén S3 se comprueba sin servicios (G1). El contrato real es G2."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.exc import IntegrityError

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import (
    Clasificacion,
    Documento,
    DocumentoEmpresa,
    DocumentoExistente,
    ResultadoClasificacion,
    RolDocumento,
    VersionDocumento,
    Vigencia,
)
from secopilot.dominio.licitaciones import LicitacionPublicada
from secopilot.dominio.requisitos import CategoriaRequisito
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.documentos import (
    DocumentoEmpresaRepositorio,
    DocumentoRepositorio,
    a_documento,
    a_fila,
    a_fila_empresa,
    con_rol_del_usuario,
    escribir_clasificacion,
)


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
        _crear(_integridad("Duplicate entry 'x-y' for key 'uq_documentos_ambito_huella'"))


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


EMPRESA = OwnerId(uuid4())


def _sql(sesion: _Sesion) -> str:
    return str(sesion.consultas[-1].compile(dialect=MariaDBDialect())).replace("\n", " ")


def test_la_fila_de_un_documento_de_empresa_no_lleva_licitacion_y_es_de_la_empresa() -> None:
    documento = DocumentoEmpresa(uuid4(), "SINT-a.pdf", "a" * 64, 10, datetime(2026, 12, 16, tzinfo=UTC))

    fila = a_fila_empresa(documento, EMPRESA)

    assert (fila.tipo_propietario, fila.owner_id, fila.licitacion_id) == ("empresa", EMPRESA, None)


def test_la_huella_repetida_en_el_repositorio_es_documento_existente_y_otro_error_sale_tal_cual() -> None:
    documento = DocumentoEmpresa(uuid4(), "SINT-a.pdf", "a" * 64, 10, datetime(2026, 12, 16, tzinfo=UTC))
    repetida = _integridad("Duplicate entry 'x' for key 'uq_documentos_ambito_huella'")
    fk = _integridad("a foreign key constraint fails", 1452)

    with pytest.raises(DocumentoExistente):
        DocumentoEmpresaRepositorio(_Fabrica(_Sesion(repetida))).crear(documento, owner_id=EMPRESA)  # type: ignore[arg-type]
    with pytest.raises(IntegrityError) as capturado:
        DocumentoEmpresaRepositorio(_Fabrica(_Sesion(fk))).crear(documento, owner_id=EMPRESA)  # type: ignore[arg-type]
    assert capturado.value is fk


def test_toda_consulta_del_repositorio_filtra_por_empresa_y_sin_licitacion() -> None:
    sesion = _Sesion()
    repositorio = DocumentoEmpresaRepositorio(_Fabrica(sesion))  # type: ignore[arg-type]

    assert repositorio.obtener(uuid4(), owner_id=EMPRESA) is None
    obtener = _sql(sesion)
    assert repositorio.obtener_por_huella("a" * 64, owner_id=EMPRESA) is None
    por_huella = _sql(sesion)
    repositorio.eliminar(uuid4(), owner_id=EMPRESA)
    eliminar = _sql(sesion)

    for sql in (obtener, por_huella, eliminar):
        for condicion in (
            "documentos.tipo_propietario = ",
            "documentos.owner_id = ",
            "documentos.licitacion_id IS NULL",
        ):
            assert condicion in sql
    assert eliminar.startswith("DELETE FROM documentos WHERE")


def test_el_listado_del_repositorio_filtra_por_empresa_y_ordena() -> None:
    class _Listado(_Sesion):
        def execute(self, consulta: Any) -> Any:
            self.consultas.append(consulta)
            return type("_R", (), {"scalars": lambda self: []})()

    sesion = _Listado()

    assert DocumentoEmpresaRepositorio(_Fabrica(sesion)).listar(owner_id=EMPRESA) == []  # type: ignore[arg-type]

    sql = _sql(sesion)
    assert "documentos.tipo_propietario = " in sql
    assert "documentos.owner_id = " in sql
    assert "documentos.licitacion_id IS NULL" in sql
    assert "ORDER BY documentos.creado_en" in sql


def test_la_clave_secreta_de_s3_es_un_secreto_y_no_sale_en_la_representacion() -> None:
    valor = "SINT-valor-opaco"
    config = Config(s3_clave_secreta=SecretStr(valor))

    assert isinstance(config.s3_clave_secreta, SecretStr)
    assert config.s3_clave_secreta.get_secret_value() == valor
    assert valor not in repr(config)
    assert valor not in str(config)


class _Fila:
    def __init__(self, valor: Any) -> None:
        self.valor = valor

    def scalar_one_or_none(self) -> Any:
        return self.valor


class _SesionEnOrden:
    """Devuelve en orden lo que se le da y guarda las consultas."""

    def __init__(self, *valores: Any) -> None:
        self.valores = list(valores)
        self.consultas: list[Any] = []

    def execute(self, consulta: Any) -> _Fila:
        self.consultas.append(consulta)
        return _Fila(self.valores.pop(0) if self.valores else None)


def _sql_de(consulta: Any) -> str:
    return str(consulta.compile(dialect=MariaDBDialect()))


def _corregir(sesion: _SesionEnOrden) -> None:
    repositorio = DocumentoRepositorio(_Fabrica(sesion))  # type: ignore[arg-type]
    sesion.error = None  # type: ignore[attr-defined]
    repositorio.corregir(uuid4(), {"rol": RolDocumento.pliego}, licitacion_id=uuid4(), owner_id=OWNER_ADMINISTRACION)


def test_corregir_bloquea_la_licitacion_antes_que_el_documento_y_anota_el_cambio() -> None:
    fila = a_fila(_documento(uuid4()), OWNER_ADMINISTRACION)
    fila.categorias_sistema = ["tecnica"]
    sesion = _SesionEnOrden("borrador", fila)

    _corregir(sesion)

    licitacion, documento, cambio = (_sql_de(c) for c in sesion.consultas)
    assert "FROM licitaciones" in licitacion
    assert licitacion.endswith("FOR UPDATE")
    assert "FROM documentos" in documento
    assert documento.endswith("FOR UPDATE")
    assert cambio.startswith("UPDATE licitaciones SET version_cambios")
    assert (fila.rol_usuario, fila.categorias_sistema, fila.categorias_usuario) == ("pliego", ["tecnica"], None)


def test_corregir_en_una_publicada_no_toca_el_documento() -> None:
    sesion = _SesionEnOrden("publicada")

    with pytest.raises(LicitacionPublicada):
        _corregir(sesion)

    assert len(sesion.consultas) == 1


def test_corregir_un_documento_que_ya_no_esta_solo_anota_el_cambio() -> None:
    sesion = _SesionEnOrden("borrador", None)

    _corregir(sesion)

    assert len(sesion.consultas) == 3


def test_la_clasificacion_de_una_fila_va_y_vuelve() -> None:
    clasificacion = Clasificacion(
        rol_sistema=RolDocumento.pliego,
        rol_usuario=RolDocumento.otro,
        version_sistema=VersionDocumento.proyecto,
        version_usuario=VersionDocumento.unica,
        categorias_sistema=(CategoriaRequisito.tecnica,),
        categorias_usuario=(),
        vigencia_usuario=Vigencia.sustituido,
    )
    documento = replace(_documento(uuid4()), clasificacion=clasificacion)

    assert a_documento(a_fila(documento, OWNER_ADMINISTRACION)).clasificacion == clasificacion
    sin_clasificar = a_fila(_documento(uuid4()), OWNER_ADMINISTRACION)
    assert a_documento(sin_clasificar).clasificacion == Clasificacion()


@pytest.mark.parametrize("version", [VersionDocumento.definitivo, None])
def test_escribir_la_clasificacion_solo_toca_los_valores_del_sistema(version: VersionDocumento | None) -> None:
    sesion = _SesionEnOrden()
    resultado = ResultadoClasificacion(
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        uuid4(),
        uuid4(),
        RolDocumento.adenda,
        version,
        (CategoriaRequisito.juridica,),
    )

    escribir_clasificacion(sesion, resultado)  # type: ignore[arg-type]

    (consulta,) = sesion.consultas
    sql = _sql_de(consulta)
    assert "rol_sistema" in sql
    assert "usuario" not in sql


@pytest.mark.parametrize("rol", ["pliego", None])
def test_mirar_el_rol_del_usuario_bloquea_la_fila(rol: str | None) -> None:
    sesion = _SesionEnOrden(rol)

    tiene = con_rol_del_usuario(sesion, uuid4(), owner_id=OWNER_ADMINISTRACION)  # type: ignore[arg-type]

    assert tiene is (rol is not None)
    assert _sql_de(sesion.consultas[0]).endswith("FOR UPDATE")


def test_escribir_la_clasificacion_solo_toca_su_documento_y_su_propietario() -> None:
    sesion = _Sesion()
    resultado = ResultadoClasificacion(
        tipo_propietario=TipoPropietario.administracion,
        owner_id=OWNER_ADMINISTRACION,
        ambito_id=uuid4(),
        documento_id=uuid4(),
        rol=RolDocumento.pliego,
        version=None,
        categorias=(),
    )

    escribir_clasificacion(sesion, resultado)  # type: ignore[arg-type]

    (consulta,) = sesion.consultas
    condiciones = str(consulta.compile(dialect=MariaDBDialect())).split("WHERE")[1]
    assert "documentos.id = " in condiciones
    assert "documentos.owner_id = " in condiciones
    assert resultado.documento_id in consulta.compile(dialect=MariaDBDialect()).params.values()
