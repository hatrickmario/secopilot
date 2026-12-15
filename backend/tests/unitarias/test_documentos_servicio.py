"""Servicio de documentos, almacenes en memoria y S3 con un cliente simulado (change `adjuntar-pdf`)."""

import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from botocore.exceptions import ClientError

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import ClaveAjena, Documento, DocumentoExistente, clave_objeto
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.persistencia.documentos import a_documento, a_fila
from secopilot.persistencia.objetos import AlmacenObjetosS3, ConfigS3
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import (
    ArchivoSubido,
    LicitacionInexistente,
    abrir_contenido,
    adjuntar,
    listar_documentos,
)
from secopilot.servicios.memoria import AlmacenObjetosMemoria, DocumentoRepositorioMemoria
from tests.fabricas.pdf import pliego_sint

EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))
AHORA = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _contenedor() -> tuple[Contenedor, UUID]:
    contenedor = Contenedor.en_memoria()
    ficha = FichaSecop("SINT-001", None, None, None, None, None, None, None, "https://x/SINT-001")
    licitacion = Licitacion(uuid4(), "SINT-001", EstadoLicitacion.borrador, ficha, AHORA, None)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return contenedor, licitacion.id


def _archivo(texto: str, nombre: str = "SINT-a.pdf") -> ArchivoSubido:
    return ArchivoSubido(nombre, io.BytesIO(pliego_sint(texto=texto)))


def _documento(licitacion_id: UUID, huella: str = "a" * 64) -> Documento:
    return Documento(uuid4(), licitacion_id, "SINT-a.pdf", huella, 10, AHORA)


def test_la_clave_del_objeto_es_la_del_design_y_guarda_el_original() -> None:
    contenedor, licitacion_id = _contenedor()
    contenido = pliego_sint(texto="SINT original")

    resultado = adjuntar(
        contenedor, licitacion_id, [ArchivoSubido("SINT-a.pdf", io.BytesIO(contenido))], owner_id=OWNER_ADMINISTRACION
    )

    (guardado,) = resultado.guardados
    clave = f"administracion/licitaciones/{licitacion_id}/documentos/{guardado.documento.id}"
    assert clave == clave_objeto(licitacion_id, guardado.documento.id)
    assert b"".join(contenedor.objetos.abrir(clave, owner_id=OWNER_ADMINISTRACION) or []) == contenido


def test_el_tamano_es_el_real_y_no_el_que_declara_el_cliente() -> None:
    contenedor, licitacion_id = _contenedor()
    contenedor.umbrales = contenedor.umbrales.model_copy(update={"subida_max_archivo_mb": 1})
    grande = io.BytesIO(pliego_sint() + b"\x00" * (1024 * 1024))

    resultado = adjuntar(
        contenedor, licitacion_id, [ArchivoSubido("SINT-a.pdf", grande)], owner_id=OWNER_ADMINISTRACION
    )

    assert [r.causa.value for r in resultado.rechazados] == ["tamano_excedido"]
    assert listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION) == []


def test_dos_archivos_iguales_en_la_misma_peticion_guardan_uno_y_rechazan_otro() -> None:
    contenedor, licitacion_id = _contenedor()

    resultado = adjuntar(
        contenedor, licitacion_id, [_archivo("SINT x"), _archivo("SINT x", "SINT-b.pdf")], owner_id=OWNER_ADMINISTRACION
    )

    assert [g.documento.nombre for g in resultado.guardados] == ["SINT-a.pdf"]
    assert [(r.nombre, r.causa.value) for r in resultado.rechazados] == [("SINT-b.pdf", "duplicado")]


def test_si_otra_peticion_gana_la_huella_el_objeto_no_queda_huerfano(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, licitacion_id = _contenedor()

    def perder(documento: Documento, *, owner_id: OwnerId) -> None:
        raise DocumentoExistente(documento.huella_sha256)

    monkeypatch.setattr(contenedor.documentos, "crear", perder)

    resultado = adjuntar(contenedor, licitacion_id, [_archivo("SINT carrera")], owner_id=OWNER_ADMINISTRACION)

    assert resultado.guardados == []
    assert [r.causa.value for r in resultado.rechazados] == ["duplicado"]
    assert isinstance(contenedor.objetos, AlmacenObjetosMemoria)
    assert contenedor.objetos.claves() == set()


def test_si_falla_la_base_el_objeto_no_queda_huerfano_y_el_error_sale(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor, licitacion_id = _contenedor()

    def romper(documento: Documento, *, owner_id: OwnerId) -> None:
        raise RuntimeError("base caida")

    monkeypatch.setattr(contenedor.documentos, "crear", romper)

    with pytest.raises(RuntimeError, match="base caida"):
        adjuntar(contenedor, licitacion_id, [_archivo("SINT falla")], owner_id=OWNER_ADMINISTRACION)

    assert isinstance(contenedor.objetos, AlmacenObjetosMemoria)
    assert contenedor.objetos.claves() == set()


def test_una_licitacion_de_otro_propietario_no_existe() -> None:
    contenedor, licitacion_id = _contenedor()

    with pytest.raises(LicitacionInexistente):
        adjuntar(contenedor, licitacion_id, [_archivo("SINT x")], owner_id=EMPRESA)
    with pytest.raises(LicitacionInexistente):
        listar_documentos(contenedor, licitacion_id, owner_id=EMPRESA)


def test_el_contenido_ausente_en_el_almacen_es_none() -> None:
    contenedor, licitacion_id = _contenedor()
    documento = _documento(licitacion_id)
    contenedor.documentos.crear(documento, owner_id=OWNER_ADMINISTRACION)

    assert abrir_contenido(contenedor, licitacion_id, documento.id, owner_id=OWNER_ADMINISTRACION) is None
    assert abrir_contenido(contenedor, licitacion_id, documento.id, owner_id=EMPRESA) is None


def test_el_repositorio_en_memoria_filtra_por_propietario_y_licitacion_y_repite_la_unicidad() -> None:
    repositorio = DocumentoRepositorioMemoria()
    licitacion_id, otra = uuid4(), uuid4()
    uno = _documento(licitacion_id)
    repositorio.crear(uno, owner_id=OWNER_ADMINISTRACION)
    repositorio.crear(_documento(otra), owner_id=OWNER_ADMINISTRACION)  # misma huella en otra licitación: vale

    with pytest.raises(DocumentoExistente):
        repositorio.crear(_documento(licitacion_id), owner_id=OWNER_ADMINISTRACION)
    assert repositorio.listar(licitacion_id, owner_id=OWNER_ADMINISTRACION) == [uno]
    assert repositorio.listar(licitacion_id, owner_id=EMPRESA) == []
    assert repositorio.obtener(uno.id, licitacion_id=licitacion_id, owner_id=EMPRESA) is None
    assert repositorio.obtener(uno.id, licitacion_id=otra, owner_id=OWNER_ADMINISTRACION) is None


def test_el_almacen_en_memoria_rechaza_una_clave_de_otro_propietario() -> None:
    almacen = AlmacenObjetosMemoria()
    clave = clave_objeto(uuid4(), uuid4())

    with pytest.raises(ClaveAjena):
        almacen.guardar(clave, io.BytesIO(b"x"), owner_id=EMPRESA)
    with pytest.raises(ClaveAjena):
        almacen.abrir(clave, owner_id=EMPRESA)
    with pytest.raises(ClaveAjena):
        almacen.eliminar(clave, owner_id=EMPRESA)
    almacen.eliminar(clave, owner_id=OWNER_ADMINISTRACION)  # borrar lo que no existe no es un error


def test_la_fila_ida_y_vuelta_no_cambia_el_documento() -> None:
    documento = _documento(uuid4())

    fila = a_fila(documento, OWNER_ADMINISTRACION)

    assert (fila.tipo_propietario, fila.owner_id) == ("administracion", OWNER_ADMINISTRACION)
    assert fila.creado_en.tzinfo is None
    assert a_documento(fila) == documento
    assert a_fila(documento, EMPRESA).tipo_propietario == "empresa"


class _ClienteS3:
    """Un cliente de boto3 mínimo, con buckets y objetos en diccionarios."""

    def __init__(self, buckets: set[str] | None = None) -> None:
        self.buckets = buckets if buckets is not None else set()
        self.objetos: dict[str, bytes] = {}
        self.llamadas: list[str] = []

    def list_buckets(self) -> dict[str, Any]:
        self.llamadas.append("list_buckets")
        return {"Buckets": [{"Name": b} for b in sorted(self.buckets)]}

    def create_bucket(self, Bucket: str) -> None:
        self.llamadas.append("create_bucket")
        self.buckets.add(Bucket)

    def upload_fileobj(self, contenido: Any, bucket: str, clave: str) -> None:
        assert bucket in self.buckets
        self.objetos[clave] = contenido.read()

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if Key not in self.objetos:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        if Key == "administracion/roto":
            raise ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
        cuerpo = _Cuerpo(self.objetos[Key])
        return {"Body": cuerpo}

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.objetos.pop(Key, None)


class _Cuerpo:
    def __init__(self, datos: bytes) -> None:
        self._datos = datos
        self.cerrado = False

    def iter_chunks(self, tamano: int) -> Any:
        for inicio in range(0, len(self._datos), tamano):
            yield self._datos[inicio : inicio + tamano]

    def close(self) -> None:
        self.cerrado = True


def test_s3_crea_el_bucket_una_sola_vez_y_guarda_y_recupera_el_objeto() -> None:
    cliente = _ClienteS3()
    almacen = AlmacenObjetosS3(cliente, "secopilot")
    clave = clave_objeto(uuid4(), uuid4())

    almacen.guardar(clave, io.BytesIO(b"uno"), owner_id=OWNER_ADMINISTRACION)
    almacen.guardar(clave, io.BytesIO(b"dos"), owner_id=OWNER_ADMINISTRACION)

    assert cliente.llamadas == ["list_buckets", "create_bucket"]
    trozos = almacen.abrir(clave, owner_id=OWNER_ADMINISTRACION)
    assert trozos is not None
    assert b"".join(trozos) == b"dos"
    almacen.eliminar(clave, owner_id=OWNER_ADMINISTRACION)
    assert almacen.abrir(clave, owner_id=OWNER_ADMINISTRACION) is None


def test_s3_con_el_bucket_existente_no_lo_crea() -> None:
    cliente = _ClienteS3({"secopilot"})

    AlmacenObjetosS3(cliente, "secopilot").guardar(
        clave_objeto(uuid4(), uuid4()), io.BytesIO(b"x"), owner_id=OWNER_ADMINISTRACION
    )

    assert cliente.llamadas == ["list_buckets"]


def test_s3_rechaza_una_clave_ajena_y_deja_pasar_los_demas_errores() -> None:
    cliente = _ClienteS3({"secopilot"})
    almacen = AlmacenObjetosS3(cliente, "secopilot")

    with pytest.raises(ClaveAjena):
        almacen.guardar(clave_objeto(uuid4(), uuid4()), io.BytesIO(b"x"), owner_id=EMPRESA)
    cliente.objetos["administracion/roto"] = b"x"
    with pytest.raises(ClientError):
        almacen.abrir("administracion/roto", owner_id=OWNER_ADMINISTRACION)


def test_s3_cierra_el_cuerpo_al_terminar_de_leer() -> None:
    cliente = _ClienteS3({"secopilot"})
    cliente.objetos["administracion/x"] = b"abc"
    cuerpos: list[_Cuerpo] = []
    original = cliente.get_object

    def espiar(Bucket: str, Key: str) -> dict[str, Any]:
        respuesta = original(Bucket, Key)
        cuerpos.append(respuesta["Body"])
        return respuesta

    cliente.get_object = espiar  # type: ignore[method-assign]

    trozos = AlmacenObjetosS3(cliente, "secopilot").abrir("administracion/x", owner_id=OWNER_ADMINISTRACION)
    assert trozos is not None
    assert list(trozos) == [b"abc"]
    assert cuerpos[0].cerrado


def test_desde_config_no_conecta_y_usa_el_bucket_de_la_configuracion() -> None:
    config = ConfigS3(endpoint="http://127.0.0.1:1", clave_acceso="a", clave_secreta="b", bucket="otro")

    almacen = AlmacenObjetosS3.desde_config(config)

    assert almacen._bucket == "otro"
