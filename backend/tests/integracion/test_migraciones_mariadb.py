"""Las migraciones contra MariaDB real: `upgrade head` → `downgrade base` → `upgrade head` y modelos al día (G2).

Base `secopilot_test_migraciones` (ADR-008 §3.14): nadie más la usa, así que se puede bajar del todo.
"""

import io
from collections.abc import Callable
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from alembic import command
from secopilot.dominio.cuentas import OwnerId
from secopilot.persistencia.base import Base, crear_fabrica, crear_motor, importar_modelos
from secopilot.servicios.documentos import ArchivoSubido
from secopilot.servicios.postulaciones import abrir_postulacion, asociar_evidencias, confirmar_postulacion
from secopilot.servicios.repositorio import cargar, listar_documentos
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import certificado_existencia_sint_a
from tests.fabricas.zip import zip_sint
from tests.integracion.conftest import BASE_MIGRACIONES, configuracion_alembic, url_de_root
from tests.integracion.test_postulaciones_mariadb import _contenedor, _publicada


def _tablas(motor: Engine) -> set[str]:
    return set(inspect(motor).get_table_names()) - {"alembic_version"}


def test_subir_bajar_y_volver_a_subir_deja_el_esquema_de_los_modelos(recrear_base: Callable[[str], None]) -> None:
    importar_modelos()
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        assert _tablas(motor) == set(Base.metadata.tables)

        command.downgrade(config, "base")
        assert _tablas(motor) == set()

        command.upgrade(config, "head")
        assert _tablas(motor) == set(Base.metadata.tables)

        # Equivale a `alembic check`: ninguna tabla, columna, índice o restricción de los modelos sin migración. Los
        # tipos no se comparan (MariaDB devuelve `TINYINT(1)` por `Boolean`); su ida y vuelta la cubren los contratos.
        with motor.connect() as conexion:
            contexto = MigrationContext.configure(conexion, opts={"compare_type": False})
            assert compare_metadata(contexto, Base.metadata) == []

        with motor.connect() as conexion:
            filas = conexion.execute(
                text(
                    "SELECT COLUMN_NAME, DATETIME_PRECISION FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = :base AND TABLE_NAME = 'trabajos' "
                    "AND COLUMN_NAME IN ('latido', 'creado_en', 'actualizado_en')"
                ),
                {"base": BASE_MIGRACIONES},
            ).all()
            precision = {str(fila[0]): int(fila[1]) for fila in filas}
        assert precision == {"latido": 6, "creado_en": 6, "actualizado_en": 6}
    finally:
        motor.dispose()


def test_bajar_la_0017_con_un_archivo_de_un_zip_fijado_como_evidencia(recrear_base: Callable[[str], None]) -> None:
    """`vinculos` y `vinculos_fijados` no caen en cascada: la bajada los borra antes que los documentos."""
    recrear_base(BASE_MIGRACIONES)
    destino = url_de_root(BASE_MIGRACIONES)
    config = configuracion_alembic(destino)
    motor = crear_motor(destino.render_as_string(hide_password=False))
    try:
        command.upgrade(config, "head")
        contenedor = _contenedor(crear_fabrica(motor))
        empresa = OwnerId(uuid4())
        detalle, _ = abrir_postulacion(contenedor, _publicada(contenedor), owner_id=empresa)
        contenido = zip_sint({"SINT-existencia.pdf": certificado_existencia_sint_a()})
        cargar(contenedor, [ArchivoSubido("SINT-a.zip", io.BytesIO(contenido))], owner_id=empresa)
        drenar(contenedor)
        (hijo,) = [d for d in listar_documentos(contenedor, owner_id=empresa) if d.documento.origen_zip_id]
        asociar_evidencias(
            contenedor,
            detalle.postulacion.id,
            detalle.requisitos[0].requisito.id,
            [hijo.documento.id],
            owner_id=empresa,
        )
        confirmar_postulacion(contenedor, detalle.postulacion.id, owner_id=empresa)

        command.downgrade(config, "0016")

        with motor.connect() as conexion:
            for tabla in ("vinculos", "vinculos_fijados"):
                assert conexion.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar_one() == 0  # noqa: S608
            nombres = conexion.execute(text("SELECT nombre FROM documentos")).scalars().all()
        assert nombres == ["SINT-a.pdf"]
        command.upgrade(config, "head")
    finally:
        motor.dispose()
