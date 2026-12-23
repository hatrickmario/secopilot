"""G2: DOCX, XLSX y la página HTML en los dos orígenes contra MariaDB, S3, la cola y Qdrant (EBI-47).

Comprueba lo que G1 no puede: las columnas nuevas (caja nula, `localizador`, `seccion`, `formato`), la ida y vuelta por
MariaDB y la bajada de la 0019 con documentos de los formatos nuevos.
"""

import io
from collections.abc import Callable
from uuid import UUID, uuid4

from qdrant_client import QdrantClient
from sqlalchemy import text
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
from secopilot.servicios.repositorio import cargar
from secopilot.servicios.repositorio import listar_documentos as listar_repositorio
from secopilot.trabajos.worker import drenar
from tests.fabricas.docx import docx_sint
from tests.fabricas.html import pagina_proceso_sint
from tests.fabricas.xlsx import xlsx_sint
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root
from tests.integracion.test_indexacion_qdrant import cliente, coleccion
from tests.integracion.test_lectura_mariadb import _adjuntar, _contenedor, _licitacion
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


def test_bajar_la_0019_con_documentos_de_los_formatos_nuevos(recrear_base: Callable[[str], None]) -> None:
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        contenedor = _contenedor(crear_fabrica(motor), Reloj())
        _adjuntar(contenedor, _licitacion(contenedor), *_archivos())
        drenar(contenedor)

        command.downgrade(config, "0018")

        with motor.connect() as conexion:
            for tabla in ("documentos", "bloques", "trabajos"):
                assert conexion.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar_one() == 0  # noqa: S608
        command.upgrade(config, "head")
    finally:
        motor.dispose()
