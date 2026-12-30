"""G2: retirar, reemplazar y reintentar con la cola y la precedencia en MariaDB, y la migración del linaje (EBI-84).

El modelo es siempre un `ClienteSimulado`.
"""

import io
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId, Perfil
from secopilot.dominio.documentos import Documento
from secopilot.dominio.requisitos import EtapaOmitida, huella_requisito
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.ocr import OcrRepositorio
from secopilot.persistencia.requisitos import RequisitoRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, reemplazar_documento, retirar_documento
from secopilot.servicios.requisitos import listar_requisitos
from secopilot.servicios.trabajos import reintentar_trabajo
from secopilot.trabajos.cola import cerrar, reconciliar_documentos_sin_trabajo
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pdf_cifrado, pliego_sint
from tests.fabricas.zip import zip_sint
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


def _documentos(contenedor: Contenedor, licitacion_id: UUID) -> list[Documento]:
    return contenedor.documentos.listar(licitacion_id, owner_id=ADMIN)


def _con_zip(fabrica: sessionmaker[Session], extracciones: int) -> tuple[Contenedor, UUID, UUID, bytes]:
    """Un ZIP con `a` y `b`, que citan la misma línea, expandido y extraído; devuelve también el contenido de `a`."""
    contenedor, licitacion_id, _ = _montaje(fabrica, pliego_sint(1, "SINT suelto"), *([REQUISITOS] * extracciones))
    with fabrica.begin() as sesion:  # solo interesa el ZIP
        sesion.execute(text("DELETE FROM trabajos"))
    a = pliego_sint(1, f"{LINEA}\nSINT a")
    contenido = zip_sint({"SINT-a.pdf": a, "SINT-b.pdf": pliego_sint(1, f"{LINEA}\nSINT b")})
    (zip_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-v1.zip", contenido))
    drenar(contenedor)
    return contenedor, licitacion_id, zip_id, a


def test_retirar_un_zip_retira_sus_hijos_con_la_misma_hora(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, zip_id, _ = _con_zip(fabrica_cola, 2)

    retirar_documento(contenedor, licitacion_id, zip_id, owner_id=ADMIN)

    del_zip = [d for d in _documentos(contenedor, licitacion_id) if zip_id in (d.id, d.origen_zip_id)]
    assert len(del_zip) == 3
    assert len({d.retirado_en for d in del_zip}) == 1
    assert del_zip[0].retirado_en is not None


def test_reemplazar_un_zip_pasa_la_fila_del_archivo_igual_al_nuevo(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, v1, a = _con_zip(fabrica_cola, 3)
    antes = {d.ruta_interna: d for d in _documentos(contenedor, licitacion_id) if d.origen_zip_id == v1}
    propuestas = {x.requisito.documento_id: x.requisito for x in _requisitos(contenedor, licitacion_id)}

    contenido = zip_sint({"SINT-a.pdf": a, "SINT-b.pdf": pliego_sint(1, f"{LINEA}\nSINT otro b")})
    archivo = ArchivoSubido("SINT-v2.zip", io.BytesIO(contenido))
    v2 = reemplazar_documento(contenedor, licitacion_id, v1, archivo, owner_id=ADMIN).documento
    drenar(contenedor)

    documentos = {d.id: d for d in _documentos(contenedor, licitacion_id)}
    recuperado = documentos[antes["SINT-a.pdf"].id]
    assert (recuperado.origen_zip_id, recuperado.retirado_en) == (v2.id, None)
    assert recuperado.nombre == "SINT-v2.zip/SINT-a.pdf"
    assert recuperado.linaje == antes["SINT-a.pdf"].linaje
    assert documentos[antes["SINT-b.pdf"].id].retirado_en is not None
    despues = {x.requisito.documento_id: x.requisito for x in _requisitos(contenedor, licitacion_id)}
    assert despues[recuperado.id].id == propuestas[recuperado.id].id
    assert contenedor.documentos.obtener(v2.id, licitacion_id=licitacion_id, owner_id=ADMIN) is not None


def test_un_zip_recupera_el_archivo_suelto_que_reemplaza(fabrica_cola: sessionmaker[Session]) -> None:
    contenido = pliego_sint(1, LINEA)
    contenedor, licitacion_id, suelto = _montaje(fabrica_cola, contenido, REQUISITOS)
    drenar(contenedor)

    archivo = ArchivoSubido("SINT.zip", io.BytesIO(zip_sint({"SINT-a.pdf": contenido})))
    zip_adjunto = reemplazar_documento(contenedor, licitacion_id, suelto, archivo, owner_id=ADMIN).documento
    drenar(contenedor)

    recuperado = contenedor.documentos.obtener(suelto, licitacion_id=licitacion_id, owner_id=ADMIN)
    assert recuperado is not None
    assert (recuperado.origen_zip_id, recuperado.retirado_en, recuperado.reemplazado_por) == (
        zip_adjunto.id,
        None,
        None,
    )


def test_una_etapa_omitida_de_un_documento_sin_retirar_queda_pendiente(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, LINEA))
    trabajo = contenedor.trabajos.reclamar({Etapa.lectura})
    assert trabajo is not None
    assert trabajo.token_reclamo is not None
    omitida = EtapaOmitida(TipoPropietario.administracion, ADMIN, licitacion_id, documento_id)

    cerrar(contenedor, trabajo, EstadoTrabajo.hecho, resultado=omitida)

    (quedado,) = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert (quedado.id, quedado.estado, quedado.intentos) == (trabajo.id, EstadoTrabajo.pendiente, 0)
    assert (quedado.token_reclamo, quedado.latido) == (None, None)


def test_si_no_se_puede_encolar_el_reemplazo_se_deshace(
    fabrica_cola: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor, licitacion_id, v1, _ = _con_zip(fabrica_cola, 2)
    antes = sorted(_documentos(contenedor, licitacion_id), key=lambda d: d.id)

    def fallar(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("SINT")

    monkeypatch.setattr(contenedor.trabajos, "encolar", fallar)
    archivo = ArchivoSubido("SINT-v2.zip", io.BytesIO(zip_sint({"SINT-c.pdf": pliego_sint(1, "SINT c")})))

    with pytest.raises(RuntimeError):
        reemplazar_documento(contenedor, licitacion_id, v1, archivo, owner_id=ADMIN)

    assert sorted(_documentos(contenedor, licitacion_id), key=lambda d: d.id) == antes


def test_la_cache_de_ocr_y_las_huellas_en_uso_son_de_cada_propietario(fabrica_cola: sessionmaker[Session]) -> None:
    contenedor, licitacion_id, documento_id = _montaje(fabrica_cola, pliego_sint(1, f"SINT {uuid4()}"))
    documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN)
    assert documento is not None
    huella, otro = documento.huella_sha256, OwnerId(uuid4())
    ocr = OcrRepositorio(fabrica_cola)
    for propietario in (ADMIN, otro):
        ocr.guardar_cache(huella, "v", 1, {"SINT": 1}, owner_id=propietario)

    assert contenedor.documentos.huellas_en_uso({huella}, owner_id=ADMIN) == {huella}
    assert contenedor.documentos.huellas_en_uso({huella}, owner_id=otro) == set()
    ocr.purgar_cache({huella}, owner_id=ADMIN)

    assert ocr.cache(huella, "v", 1, owner_id=ADMIN) is None
    assert ocr.cache(huella, "v", 1, owner_id=otro) == {"SINT": 1}


def test_la_migracion_del_linaje_no_cambia_la_huella_de_lo_que_ya_existia(
    recrear_base: Callable[[str], None],
) -> None:
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        contenedor, licitacion_id, documento_id = _montaje(crear_fabrica(motor), pliego_sint(1, LINEA), REQUISITOS)
        drenar(contenedor)
        (propuesta,) = _requisitos(contenedor, licitacion_id)

        command.downgrade(config, "0023")  # las filas quedan como antes de EBI-84
        command.upgrade(config, "head")

        documento = contenedor.documentos.obtener(documento_id, licitacion_id=licitacion_id, owner_id=ADMIN)
        assert documento is not None
        assert (documento.linaje, documento.retirado_en) == (documento_id, None)
        requisito = propuesta.requisito
        assert huella_requisito(documento.linaje, requisito.pagina, requisito.texto_literal) == requisito.huella
    finally:
        motor.dispose()
