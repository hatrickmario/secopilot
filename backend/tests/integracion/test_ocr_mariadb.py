"""G2: el OCR determinista como trabajo en la cola real, con los dos orígenes, sobre MariaDB y S3 (EBI-48).

Comprueba lo que G1 no puede: la caché y el avance en sus tablas (con sus `INSERT ... ON DUPLICATE KEY`), las columnas
de tiempos de `lecturas`, el borrado en cascada del avance y la 0020 arriba y abajo con datos.
"""

import io
from collections.abc import Callable
from uuid import UUID, uuid4

from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from secopilot.dominio.bloques import AvanceOcr
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.trabajos import EstadoDocumento
from secopilot.lectores import ocr
from secopilot.persistencia.base import crear_fabrica, crear_motor
from secopilot.persistencia.documentos import DocumentoEmpresaRepositorio
from secopilot.persistencia.ocr import OcrRepositorio
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, listar_documentos
from secopilot.servicios.ejecuciones import consultar_ejecucion, ultima_ejecucion_id
from secopilot.servicios.repositorio import cargar
from secopilot.servicios.repositorio import listar_documentos as listar_repositorio
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root
from tests.integracion.test_lectura_mariadb import _adjuntar, _contenedor, _licitacion
from tests.unitarias.test_almacen_trabajos_memoria import Reloj


class _Contador(ocr.MotorOcrDeterminista):
    def __init__(self) -> None:
        super().__init__()
        self.llamadas = 0

    def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
        self.llamadas += 1
        return super().reconocer(entrada)


def _con_ocr(fabrica: sessionmaker[Session], motor: ocr.MotorOcr) -> Contenedor:
    contenedor = _contenedor(fabrica, Reloj(), {"lectura"})
    contenedor.documentos_empresa = DocumentoEmpresaRepositorio(fabrica)
    contenedor.ocr = OcrRepositorio(fabrica)
    contenedor.motor_ocr = motor
    return contenedor


def _escaneado() -> bytes:
    """Una huella nueva en cada prueba: la caché no se vacía entre ellas."""
    return pliego_sint(2, paginas_sin_texto=(1, 2), texto_ocr={1: f"SINT uno {uuid4()}", 2: "SINT dos"})


def _bloques(
    contenedor: Contenedor, documento_id: UUID, ambito_id: UUID, owner_id: OwnerId
) -> list[tuple[object, ...]]:
    bloques, _ = contenedor.bloques.listar(documento_id, ambito_id=ambito_id, owner_id=owner_id, limite=200)
    return [(b.pagina, b.orden, b.tipo, b.texto, b.localizador, b.caja) for b in bloques]


def test_los_dos_origenes_leen_por_ocr_con_cache_por_propietario(fabrica_cola: sessionmaker[Session]) -> None:
    empresa = OwnerId(uuid4())
    motor = _Contador()
    contenedor = _con_ocr(fabrica_cola, motor)
    pdf = _escaneado()
    primera, segunda = _licitacion(contenedor), _licitacion(contenedor)
    (de_la_primera,) = _adjuntar(contenedor, primera, ("SINT-a.pdf", pdf))
    drenar(contenedor)
    (de_la_segunda,) = _adjuntar(contenedor, segunda, ("SINT-a.pdf", pdf))
    de_empresa = cargar(contenedor, [ArchivoSubido("SINT-a.pdf", io.BytesIO(pdf))], owner_id=empresa)
    drenar(contenedor)

    assert motor.llamadas == 4  # dos de administración, ninguna por la segunda licitación y dos de la empresa
    (propio,) = listar_repositorio(contenedor, owner_id=empresa)
    (ajeno,) = listar_documentos(contenedor, segunda, owner_id=OWNER_ADMINISTRACION)
    for listado in (propio, ajeno):
        assert listado.estado is EstadoDocumento.procesado
        assert listado.paginas_ocr == AvanceOcr(2, 2)
    bloques = _bloques(contenedor, de_la_primera, primera, OWNER_ADMINISTRACION)
    assert bloques
    assert bloques == _bloques(contenedor, de_la_segunda, segunda, OWNER_ADMINISTRACION)
    assert bloques == _bloques(contenedor, de_empresa.guardados[0].documento.id, empresa, empresa)

    registros = []
    for licitacion_id in (primera, segunda):
        ejecucion_id = ultima_ejecucion_id(contenedor, licitacion_id)
        assert ejecucion_id is not None
        registro = consultar_ejecucion(contenedor, licitacion_id, ejecucion_id)
        assert registro is not None
        registros.append(registro)
    assert registros[0].ocr_segundos_por_pagina is not None
    assert registros[0].ocr_paginas_en_paralelo == 1
    assert registros[1].ocr_segundos_por_pagina is None


def test_la_cache_y_el_avance_admiten_escribir_dos_veces_y_el_avance_cae_con_su_documento(
    fabrica_cola: sessionmaker[Session],
) -> None:
    contenedor = _con_ocr(fabrica_cola, _Contador())
    repositorio = contenedor.ocr
    huella, ajeno = uuid4().hex * 2, OwnerId(uuid4())
    for resultado in ({"n": 1}, {"n": 2}):
        repositorio.guardar_cache(huella, "sint-1", 1, resultado, owner_id=OWNER_ADMINISTRACION)
    assert repositorio.cache(huella, "sint-1", 1, owner_id=OWNER_ADMINISTRACION) == {"n": 2}
    assert repositorio.cache(huella, "sint-2", 1, owner_id=OWNER_ADMINISTRACION) is None
    assert repositorio.cache(huella, "sint-1", 1, owner_id=ajeno) is None

    licitacion_id = _licitacion(contenedor)
    (documento_id,) = _adjuntar(contenedor, licitacion_id, ("SINT-a.pdf", _escaneado()))
    repositorio.empezar(documento_id, 2, owner_id=OWNER_ADMINISTRACION)
    repositorio.avanzar(documento_id, 2, owner_id=OWNER_ADMINISTRACION)
    repositorio.empezar(documento_id, 3, owner_id=OWNER_ADMINISTRACION)
    repositorio.avanzar(documento_id, 1, owner_id=ajeno)
    assert repositorio.progresos([documento_id], owner_id=OWNER_ADMINISTRACION) == {documento_id: AvanceOcr(0, 3)}

    contenedor.documentos.eliminar(documento_id, licitacion_id=licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert repositorio.progresos([documento_id], owner_id=OWNER_ADMINISTRACION) == {}


def _tablas(motor: Engine) -> set[str]:
    return set(inspect(motor).get_table_names())


def test_la_0020_baja_y_sube_con_datos_y_conserva_los_bloques(recrear_base: Callable[[str], None]) -> None:
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        contenedor = _con_ocr(crear_fabrica(motor), ocr.MotorOcrDeterminista())
        _adjuntar(contenedor, _licitacion(contenedor), ("SINT-a.pdf", _escaneado()))
        drenar(contenedor)
        with motor.connect() as conexion:
            for tabla in ("ocr_paginas", "progreso_ocr", "bloques"):
                assert conexion.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar_one() > 0  # noqa: S608
            assert conexion.execute(text("SELECT ocr_paginas FROM lecturas")).scalar_one() == 2

        command.downgrade(config, "0019")

        assert not {"ocr_paginas", "progreso_ocr"} & _tablas(motor)
        assert "ocr_paginas" not in {c["name"] for c in inspect(motor).get_columns("lecturas")}
        with motor.connect() as conexion:
            assert conexion.execute(text("SELECT COUNT(*) FROM bloques")).scalar_one() == 2
        command.upgrade(config, "head")
        with motor.connect() as conexion:
            assert conexion.execute(text("SELECT ocr_paginas FROM lecturas")).scalar_one() is None
    finally:
        motor.dispose()
