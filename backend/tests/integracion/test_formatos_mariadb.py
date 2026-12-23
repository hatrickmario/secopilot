"""G2: DOCX, XLSX y la página HTML en los dos orígenes contra MariaDB, S3, la cola y Qdrant (EBI-47).

Comprueba lo que G1 no puede: las columnas nuevas (caja nula, `localizador`, `seccion`, `formato`), la ida y vuelta por
MariaDB, la bajada de la 0019 con documentos de los formatos nuevos y su subida con PDF y ZIP guardados.
"""

import io
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from qdrant_client import QdrantClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.documentos import Formato
from secopilot.dominio.trabajos import EstadoDocumento
from secopilot.ia.embebedor import EmbebedorDeterminista
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio
from secopilot.persistencia.indice import IndiceFragmentosQdrant
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, listar_documentos
from secopilot.servicios.postulaciones import abrir_postulacion, cargar_evidencias, confirmar_postulacion
from secopilot.servicios.repositorio import cargar
from secopilot.servicios.repositorio import listar_documentos as listar_repositorio
from secopilot.trabajos.worker import drenar
from tests.fabricas.docx import docx_sint
from tests.fabricas.html import pagina_proceso_sint
from tests.fabricas.pdf import certificado_existencia_sint_a, pliego_sint
from tests.fabricas.xlsx import xlsx_sint
from tests.fabricas.zip import zip_sint
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root
from tests.integracion.test_extraccion_mariadb import LINEA, _salida
from tests.integracion.test_extraccion_mariadb import _contenedor as _contenedor_extraccion
from tests.integracion.test_indexacion_qdrant import cliente, coleccion
from tests.integracion.test_lectura_mariadb import _adjuntar, _contenedor, _licitacion
from tests.integracion.test_postulaciones_mariadb import _contenedor as _contenedor_postulaciones
from tests.integracion.test_postulaciones_mariadb import _publicada
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

__all__ = ["cliente", "coleccion"]  # fixtures de Qdrant


def _archivos() -> list[tuple[str, bytes]]:
    return [("SINT-a.docx", docx_sint()), ("SINT-b.xlsx", xlsx_sint()), ("SINT-Index.html", pagina_proceso_sint())]


def _bloques(
    contenedor: Contenedor, documento_id: UUID, ambito_id: UUID, owner_id: OwnerId
) -> list[tuple[object, ...]]:
    bloques, _ = contenedor.bloques.listar(documento_id, ambito_id=ambito_id, owner_id=owner_id, limite=200)
    return [(b.pagina, b.orden, b.tipo, b.texto, b.localizador, b.seccion, b.caja) for b in bloques]


def test_los_dos_origenes_guardan_los_mismos_bloques_y_se_indexan(
    fabrica_cola: sessionmaker[Session], cliente: QdrantClient, coleccion: str
) -> None:
    empresa = OwnerId(uuid4())  # la base de la cola no se revierte entre pruebas
    contenedor = _contenedor(fabrica_cola, Reloj(), {"lectura", "indexacion"})
    contenedor.documentos_empresa = DocumentoEmpresaRepositorio(fabrica_cola)
    contenedor.indice = IndiceFragmentosQdrant(cliente, coleccion, EmbebedorDeterminista())
    licitacion_id = _licitacion(contenedor)
    de_licitacion = _adjuntar(contenedor, licitacion_id, *_archivos())
    cargados = cargar(contenedor, [ArchivoSubido(n, io.BytesIO(c)) for n, c in _archivos()[:2]], owner_id=empresa)
    assert cargados.rechazados == []

    drenar(contenedor)

    licitacion = {
        x.documento.id: x for x in listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    }
    assert [licitacion[i].documento.formato for i in de_licitacion] == [Formato.docx, Formato.xlsx, Formato.html]
    assert {x.estado for x in licitacion.values()} == {EstadoDocumento.procesado}
    repositorio = {x.documento.id: x for x in listar_repositorio(contenedor, owner_id=empresa)}
    for propio, ajeno in zip((g.documento.id for g in cargados.guardados), de_licitacion, strict=False):
        assert repositorio[propio].estado is EstadoDocumento.procesado
        lectura = repositorio[propio].lectura
        assert lectura is not None
        assert (lectura.fragmentos or 0) > 0
        bloques = _bloques(contenedor, propio, empresa, empresa)
        assert bloques
        assert bloques == _bloques(contenedor, ajeno, licitacion_id, OWNER_ADMINISTRACION)
        assert all(b[4] and b[6] is None for b in bloques)


_BLOQUES = (
    "SELECT d.nombre, b.pagina, b.orden, b.tipo, b.texto, b.caja_x0, b.caja_top, b.caja_x1, b.caja_bottom "
    "FROM bloques b JOIN documentos d ON d.id = b.documento_id ORDER BY d.nombre, b.pagina, b.orden"
)
_REQUISITOS = (
    "SELECT d.nombre, r.pagina, r.texto_literal FROM requisitos r JOIN documentos d ON d.id = r.documento_id "
    "ORDER BY d.nombre, r.orden"
)
_DOCUMENTOS = "SELECT nombre, tipo_contenido, huella_sha256, tamano_bytes FROM documentos ORDER BY nombre"


def _consultar(motor: Engine, consulta: str) -> list[tuple[Any, ...]]:
    """Las filas, con la conexión ya cerrada: el DDL de la migración que sigue no debe esperar por ella."""
    with motor.connect() as conexion:
        return [tuple(fila) for fila in conexion.execute(text(consulta)).all()]


@contextmanager
def _base_al_dia(recrear_base: Callable[[str], None]) -> Iterator[tuple[Any, Engine]]:
    """La base de migraciones recién creada en `head`, con su configuración de Alembic."""
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        yield config, motor
    finally:
        motor.dispose()


def _guardar_pdf_con_requisito(motor: Engine) -> None:
    """Un PDF de una página, leído y con su requisito extraído."""
    contenedor = _contenedor_extraccion(crear_fabrica(motor), _salida(LINEA))
    _adjuntar(contenedor, _licitacion(contenedor), ("SINT-p.pdf", pliego_sint(1, LINEA)))
    drenar(contenedor)


def test_bajar_la_0019_borra_los_formatos_nuevos_y_conserva_el_pdf(recrear_base: Callable[[str], None]) -> None:
    with _base_al_dia(recrear_base) as (config, motor):
        _guardar_pdf_con_requisito(motor)
        documentos, bloques = _consultar(motor, _DOCUMENTOS), _consultar(motor, _BLOQUES)
        requisitos = _consultar(motor, _REQUISITOS)
        contenedor = _contenedor(crear_fabrica(motor), Reloj())
        _adjuntar(contenedor, _licitacion(contenedor), *_archivos())
        drenar(contenedor)
        assert len(_consultar(motor, _DOCUMENTOS)) == 4

        command.downgrade(config, "0018")

        assert _consultar(motor, _DOCUMENTOS) == documentos
        assert _consultar(motor, _BLOQUES) == bloques
        assert any(LINEA in fila[4] and fila[5] is not None for fila in bloques)
        assert _consultar(motor, _REQUISITOS) == requisitos == [("SINT-p.pdf", 1, LINEA)]
        for tabla in ("lecturas", "extracciones"):
            assert _consultar(motor, f"SELECT COUNT(*) FROM {tabla}") == [(1,)]  # noqa: S608
        assert _consultar(motor, "SELECT etapa FROM trabajos ORDER BY etapa") == [("extraccion",), ("lectura",)]
        command.upgrade(config, "head")


_EVIDENCIAS = (
    "SELECT d.nombre FROM {} v JOIN documentos d ON d.id = v.documento_id ORDER BY d.nombre"  # vínculos y fijados
)


def test_bajar_la_0019_quita_una_evidencia_docx_asociada_y_fijada(recrear_base: Callable[[str], None]) -> None:
    with _base_al_dia(recrear_base) as (config, motor):
        empresa = OwnerId(uuid4())
        contenedor = _contenedor_postulaciones(crear_fabrica(motor))
        postulacion, _ = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=empresa)
        postulacion_id, requisito_id = postulacion.postulacion.id, postulacion.requisitos[0].requisito.id
        cargar_evidencias(
            contenedor,
            postulacion_id,
            requisito_id,
            [
                ArchivoSubido("SINT-evidencia.docx", io.BytesIO(docx_sint())),
                ArchivoSubido("SINT-existencia.pdf", io.BytesIO(certificado_existencia_sint_a())),
            ],
            owner_id=empresa,
        )
        drenar(contenedor)
        confirmar_postulacion(contenedor, postulacion_id, owner_id=empresa)
        tablas = ("vinculos", "vinculos_fijados")
        for tabla in tablas:
            assert _consultar(motor, _EVIDENCIAS.format(tabla)) == [("SINT-evidencia.docx",), ("SINT-existencia.pdf",)]

        command.downgrade(config, "0018")

        for tabla in tablas:
            assert _consultar(motor, _EVIDENCIAS.format(tabla)) == [("SINT-existencia.pdf",)]
        assert _consultar(motor, "SELECT COUNT(*) FROM documentos WHERE nombre = 'SINT-evidencia.docx'") == [(0,)]
        command.upgrade(config, "head")


def test_subir_de_la_0018_a_la_0019_con_pdf_y_zip_guardados(recrear_base: Callable[[str], None]) -> None:
    with _base_al_dia(recrear_base) as (config, motor):
        _guardar_pdf_con_requisito(motor)
        contenedor = _contenedor(crear_fabrica(motor), Reloj())
        zip_con_pdf = zip_sint({"SINT-hijo.pdf": pliego_sint(2, "SINT dentro del zip")})
        _adjuntar(contenedor, _licitacion(contenedor), ("SINT-z.zip", zip_con_pdf))
        drenar(contenedor)
        command.downgrade(config, "0018")  # deja las filas con la forma que tienen en la 0018
        documentos, bloques = _consultar(motor, _DOCUMENTOS), _consultar(motor, _BLOQUES)
        requisitos = _consultar(motor, _REQUISITOS)
        assert [fila[:2] for fila in documentos] == [
            ("SINT-p.pdf", "archivo"),
            ("SINT-z.zip", "zip"),
            ("SINT-z.zip/SINT-hijo.pdf", "archivo"),
        ]
        assert {(fila[0], fila[1]) for fila in bloques} == {
            ("SINT-p.pdf", 1),
            ("SINT-z.zip/SINT-hijo.pdf", 1),
            ("SINT-z.zip/SINT-hijo.pdf", 2),
        }
        assert requisitos == [("SINT-p.pdf", 1, LINEA)]

        command.upgrade(config, "0019")

        assert _consultar(motor, _DOCUMENTOS) == documentos
        assert _consultar(motor, _BLOQUES) == bloques
        assert _consultar(motor, _REQUISITOS) == requisitos
        assert _consultar(motor, "SELECT nombre, formato FROM documentos ORDER BY nombre") == [
            ("SINT-p.pdf", "pdf"),
            ("SINT-z.zip", "zip"),
            ("SINT-z.zip/SINT-hijo.pdf", "pdf"),
        ]
        localizadores = _consultar(motor, "SELECT pagina, localizador, seccion FROM bloques")
        assert localizadores
        assert all(localizador == f"p. {pagina}" and seccion is None for pagina, localizador, seccion in localizadores)
        assert _consultar(motor, "SELECT localizador FROM requisitos") == [("p. 1",)]
