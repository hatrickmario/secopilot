"""G2: un ZIP en los dos orígenes contra MariaDB, Versity y la cola real, expandido por el worker (EBI-46)."""

import hashlib
import io
from typing import BinaryIO
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from secopilot.config import Config
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Causa, clave_objeto
from secopilot.dominio.trabajos import Ambito, EstadoDocumento, EstadoTrabajo, Etapa, Trabajo
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.persistencia.bloques import BloqueRepositorio
from secopilot.persistencia.cuentas import AlmacenCuentasSql
from secopilot.persistencia.documentos import (
    DocumentoEmpresaRepositorio,
    DocumentoRepositorio,
    RechazoZipFila,
)
from secopilot.persistencia.ejecuciones import AlmacenEjecucionesSql
from secopilot.persistencia.licitaciones import LicitacionRepositorio
from secopilot.persistencia.objetos import AlmacenObjetosS3
from secopilot.persistencia.secop import ClienteSecopReproductor
from secopilot.persistencia.trabajos import AlmacenTrabajosSql
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar, listar_documentos
from secopilot.servicios.lectura import etapa_lectura
from secopilot.servicios.repositorio import cargar
from secopilot.servicios.repositorio import listar_documentos as listar_repositorio
from secopilot.trabajos.etapas import Contexto, registrar_etapa
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint
from tests.integracion.test_documentos_mariadb import CONFIG_S3
from tests.integracion.test_lectura_mariadb import _licitacion
from tests.unitarias.test_almacen_trabajos_memoria import Reloj


def _contenedor(fabrica: sessionmaker[Session]) -> Contenedor:
    reloj = Reloj()
    return Contenedor(
        AlmacenCuentasSql(fabrica),
        AlmacenTrabajosSql(fabrica, reloj),
        LicitacionRepositorio(fabrica),
        ClienteSecopReproductor(Config().grabaciones_secop_dir),
        cargar_umbrales(),
        reloj,
        {"lectura"},
        ejecuciones=AlmacenEjecucionesSql(fabrica),
        documentos=DocumentoRepositorio(fabrica),
        documentos_empresa=DocumentoEmpresaRepositorio(fabrica),
        bloques=BloqueRepositorio(fabrica),
        objetos=AlmacenObjetosS3.desde_config(CONFIG_S3),
    )


def _pdf(marca: str) -> bytes:
    return pliego_sint(1, f"SINT G2 zip {marca} {uuid4()}")


def _adjuntar(contenedor: Contenedor, licitacion_id: UUID, nombre: str, contenido: bytes) -> UUID:
    resultado = adjuntar(
        contenedor,
        licitacion_id,
        [ArchivoSubido(nombre, io.BytesIO(contenido))],
        owner_id=OWNER_ADMINISTRACION,
    )
    return resultado.guardados[0].documento.id


def _objeto(contenedor: Contenedor, clave: str, owner_id: OwnerId) -> bytes | None:
    trozos = contenedor.objetos.abrir(clave, owner_id=owner_id)
    return None if trozos is None else b"".join(trozos)


def test_el_zip_de_una_licitacion_se_expande_con_sus_rechazos(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    uno, dos = _pdf("uno"), _pdf("dos")
    interno = zip_sint({"SINT-dos.pdf": dos, "SINT-copia.pdf": uno})
    contenido = zip_sint({"SINT-uno.pdf": uno, "SINT-n.zip": interno, "SINT-x.rar": b"SINT"})
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", contenido)

    drenar(contenedor)

    documentos = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert all(d.estado is EstadoDocumento.procesado for d in documentos)
    hijos = [d for d in documentos if d.documento.origen_zip_id == zip_id]
    assert sorted(h.documento.nombre for h in hijos) == [
        "SINT-a.zip/SINT-n.zip/SINT-dos.pdf",
        "SINT-a.zip/SINT-uno.pdf",
    ]
    for hijo in hijos:
        original = _objeto(contenedor, clave_objeto(licitacion_id, hijo.documento.id), OWNER_ADMINISTRACION)
        assert original is not None
        assert hashlib.sha256(original).hexdigest() == hijo.documento.huella_sha256
    (el_zip,) = [d for d in documentos if d.documento.id == zip_id]
    assert el_zip.rechazados is not None
    assert [(r.ruta_interna, r.causa) for r in el_zip.rechazados] == [
        ("SINT-n.zip/SINT-copia.pdf", Causa.duplicado),
        ("SINT-x.rar", Causa.formato_no_admitido),
    ]
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert len(trabajos) == 3
    assert {(t.etapa, t.estado) for t in trabajos} == {(Etapa.lectura, EstadoTrabajo.hecho)}


def test_el_zip_del_repositorio_se_expande_para_su_empresa(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor = _contenedor(fabrica_cola)
    empresa = OwnerId(uuid4())
    contenido = zip_sint({"SINT-uno.pdf": _pdf("uno"), "SINT-x.rar": b"SINT"})
    cargar(contenedor, [ArchivoSubido("SINT-a.zip", io.BytesIO(contenido))], owner_id=empresa)

    drenar(contenedor)

    documentos = listar_repositorio(contenedor, owner_id=empresa)
    assert sorted(d.documento.nombre for d in documentos) == ["SINT-a.zip", "SINT-a.zip/SINT-uno.pdf"]
    assert all(d.estado is EstadoDocumento.procesado for d in documentos)
    (el_zip,) = [d for d in documentos if d.rechazados is not None]
    assert el_zip.rechazados is not None
    assert [r.causa for r in el_zip.rechazados] == [Causa.formato_no_admitido]
    assert listar_repositorio(contenedor, owner_id=OwnerId(uuid4())) == []


@pytest.mark.parametrize("caso", ["publicada", "duplicado"])
def test_lo_que_cambia_entre_la_expansion_y_el_cierre(
    caso: str, fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor = _contenedor(fabrica_cola)
    licitacion_id = _licitacion(contenedor)
    uno, dos = _pdf("uno"), _pdf("dos")
    zip_id = _adjuntar(contenedor, licitacion_id, "SINT-a.zip", zip_sint({"SINT-uno.pdf": uno, "SINT-dos.pdf": dos}))
    hechas: list[bool] = []

    def etapa(contexto: Contexto, trabajo: Trabajo) -> object:
        resultado = etapa_lectura(contexto, trabajo)
        if hechas:
            return resultado
        hechas.append(True)
        if caso == "duplicado":
            _adjuntar(contenedor, licitacion_id, "SINT-suelto.pdf", uno)
            return resultado
        borrador = contenedor.licitaciones.obtener(licitacion_id, owner_id=OWNER_ADMINISTRACION)
        assert borrador is not None
        contenedor.licitaciones.publicar(
            licitacion_id,
            owner_id=OWNER_ADMINISTRACION,
            publicada_en=contenedor.reloj(),
            version_cambios=borrador.version_cambios,
        )
        return resultado

    subidas: list[str] = []
    guardar = contenedor.objetos.guardar

    def anotar(clave: str, contenido: BinaryIO, *, owner_id: OwnerId) -> None:
        subidas.append(clave)
        guardar(clave, contenido, owner_id=owner_id)

    monkeypatch.setattr(contenedor.objetos, "guardar", anotar)
    registrar_etapa(contenedor.etapas, Etapa.lectura, etapa)  # type: ignore[arg-type]
    drenar(contenedor)

    documentos = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    nombres = sorted(d.documento.nombre for d in documentos)
    with fabrica_cola() as sesion:
        consulta = select(func.count()).select_from(RechazoZipFila).where(RechazoZipFila.documento_id == zip_id)
        rechazos = sesion.execute(consulta).scalar_one()
        existentes = sesion.execute(
            select(RechazoZipFila.existente_id).where(RechazoZipFila.documento_id == zip_id)
        ).scalars()
        ids_existentes = list(existentes)
    ids = {d.documento.nombre: d.documento.id for d in documentos}
    escritas = {clave_objeto(licitacion_id, i) for i in ids.values()}
    # Cada objeto subido durante la expansión queda solo si su documento se escribió.
    for clave in subidas:
        assert (_objeto(contenedor, clave, OWNER_ADMINISTRACION) is not None) == (clave in escritas), clave
    assert any(clave not in escritas for clave in subidas)
    if caso == "publicada":
        assert nombres == ["SINT-a.zip"]
        assert rechazos == 0
    else:
        assert nombres == ["SINT-a.zip", "SINT-a.zip/SINT-dos.pdf", "SINT-suelto.pdf"]
        assert rechazos == 1
        assert ids_existentes == [ids["SINT-suelto.pdf"]]
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert {t.estado for t in trabajos} == {EstadoTrabajo.hecho}
