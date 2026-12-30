"""G2: retirar, reemplazar y reintentar con la cola y la precedencia en MariaDB, y la migración del linaje (EBI-84).

El modelo es siempre un `ClienteSimulado`.
"""

import io
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, Perfil
from secopilot.dominio.documentos import Documento
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.base import crear_motor
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, reemplazar_documento, retirar_documento
from secopilot.servicios.requisitos import listar_requisitos
from secopilot.servicios.trabajos import reintentar_trabajo
from secopilot.trabajos.cola import reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pdf_cifrado, pliego_sint
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root
from tests.integracion.test_lectura_mariadb import _adjuntar, _licitacion
from tests.integracion.test_lectura_mariadb import _contenedor as _contenedor_lectura
from tests.rutas import RAIZ
from tests.unitarias.test_almacen_trabajos_memoria import Reloj

ADMIN = OWNER_ADMINISTRACION
LINEA = "SINT El proponente puede presentarse como consorcio."
REQUISITOS: dict[str, Any] = {
    "requisitos": [{"texto_literal": LINEA, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}]
}


def _montaje(
    fabrica: sessionmaker[Session], contenido: bytes, *respuestas: dict[str, Any]
) -> tuple[Contenedor, UUID, UUID]:
    contenedor = _contenedor_lectura(fabrica, Reloj(), {"lectura", "extraccion"})
    contenedor.requisitos = RequisitoRepositorio(fabrica)
    contenedor.cliente_modelo = ClienteValidado(
        ClienteSimulado(list(respuestas)), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", contenido))
    return contenedor, licitacion_id, documento_id


def _requisitos(contenedor: Contenedor, licitacion_id: UUID) -> list[Any]:
    listado = listar_requisitos(contenedor, Perfil.ADMINISTRACION, licitacion_id, limite=50)
    assert listado is not None
    return listado[0]


def test_retirar_conserva_las_propuestas_y_omite_lo_pendiente(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA))
    drenar(contenedor, etapas={"lectura"})

    retirado = retirar_documento(contenedor, licitacion_id, documento_id, owner_id=ADMIN)
    drenar(contenedor)

    assert isinstance(retirado.documento, Documento)
    assert retirado.documento.retirado_en is not None
    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert [t.etapa for t in trabajos] == [Etapa.lectura], "la extracción omitida se borra sin llamar al modelo"


def test_reemplazar_hereda_el_linaje_y_la_decision_de_la_huella(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA), REQUISITOS, REQUISITOS)
    drenar(contenedor)
    (antes,) = _requisitos(contenedor, licitacion_id)

    archivo = ArchivoSubido("SINT-b.pdf", io.BytesIO(pliego_sint(1, f"{LINEA}\nSINT version nueva")))
    nuevo = reemplazar_documento(contenedor, licitacion_id, documento_id, archivo, owner_id=ADMIN).documento
    drenar(contenedor)

    anterior = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN)
    assert anterior is not None
    assert anterior.reemplazado_por == nuevo.id
    requisitos = {x.requisito.documento_id: x for x in _requisitos(contenedor, licitacion_id)}
    assert requisitos[nuevo.id].requisito.huella == antes.requisito.huella
    assert requisitos[nuevo.id].documento_vigente
    assert not requisitos[documento_id].documento_vigente


def test_reintentar_reabre_la_misma_fila(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, _ = _montaje(fabrica_cola, pdf_cifrado())
    drenar(contenedor)
    (fallido,) = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert fallido.estado is EstadoTrabajo.fallido

    reabierto = reintentar_trabajo(contenedor, licitacion_id, fallido.id, owner_id=ADMIN)

    assert (reabierto.id, reabierto.estado, reabierto.intentos) == (fallido.id, EstadoTrabajo.pendiente, 0)
    assert (reabierto.causa_fallo, reabierto.token_reclamo, reabierto.latido) == (None, None, None)


def test_reconciliar_encola_la_lectura_del_documento_sin_trabajo(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA))
    with fabrica_cola.begin() as sesion:
        sesion.execute(text("DELETE FROM trabajos"))

    assert reconciliar_documentos_sin_trabajo(contenedor) >= 1

    trabajos = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert [(t.etapa, t.unidad_id) for t in trabajos] == [(Etapa.lectura, documento_id)]


def test_la_migracion_del_linaje_rellena_las_filas_que_ya_existian(recrear_base: Callable[[str], None]) -> None:
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "0023")
        documento_id, empresa = uuid4(), uuid4()
        with motor.begin() as conexion:
            conexion.execute(
                text(
                    "INSERT INTO documentos (id, tipo_propietario, owner_id, nombre, huella_sha256, tamano_bytes, "
                    "creado_en) VALUES (:id, 'empresa', :empresa, 'SINT.pdf', :huella, 1, NOW())"
                ),
                {"id": str(documento_id), "empresa": str(empresa), "huella": "0" * 64},
            )

        command.upgrade(config, "head")

        with motor.connect() as conexion:
            linaje, retirado = conexion.execute(text("SELECT linaje_id, retirado_en FROM documentos")).one()
        assert UUID(str(linaje)) == documento_id
        assert retirado is None
    finally:
        motor.dispose()
