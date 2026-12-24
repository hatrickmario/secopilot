"""Las migraciones cubren los modelos, sin base de datos (ADR-008 §3.14: SQLite está descartado también en G1).

Alembic en modo `--sql` (sin conexión) genera el DDL de MariaDB que `alembic upgrade head` ejecutaría. Ejecutarlo de
verdad (`upgrade` → `downgrade base` → `upgrade` y `alembic check`) es G2: `backend/tests/integracion/`, base
`secopilot_test_migraciones`.
"""

import importlib.util
import io
import re
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from alembic.config import Config as AlembicConfig

from alembic import command
from secopilot.persistencia.base import Base, importar_modelos
from tests.rutas import BACKEND

URL = "mariadb+pymysql://u:p@127.0.0.1:3306/no-se-conecta"


def _ddl(rango: str, *, bajar: bool = False) -> str:
    salida = io.StringIO()
    config = AlembicConfig(str(BACKEND / "alembic.ini"), output_buffer=salida)
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", URL)
    (command.downgrade if bajar else command.upgrade)(config, rango, sql=True)
    return salida.getvalue()


def test_importar_modelos_registra_todas_las_tablas() -> None:
    importar_modelos()

    assert {"cuentas", "sesiones", "trabajos", "licitaciones"} <= set(Base.metadata.tables)


def test_toda_tabla_de_los_modelos_se_crea_en_las_migraciones() -> None:
    importar_modelos()
    creadas = set(re.findall(r"CREATE TABLE (\w+)", _ddl("head"))) - {"alembic_version"}

    assert creadas == set(Base.metadata.tables)


def test_toda_tabla_creada_se_borra_al_bajar() -> None:
    importar_modelos()
    borradas = set(re.findall(r"DROP TABLE (\w+)", _ddl("head:base", bajar=True)))

    assert borradas == set(Base.metadata.tables)


def test_el_usuario_se_compara_en_binario() -> None:
    ddl = _ddl("head")

    assert re.search(r"usuario VARCHAR\(100\) COLLATE utf8mb4_bin NOT NULL", ddl)


def test_el_perfil_y_la_empresa_son_coherentes_en_la_base() -> None:
    assert "CONSTRAINT ck_cuentas_perfil_empresa CHECK" in _ddl("head")


def test_la_migracion_y_el_modelo_dicen_lo_mismo_de_cada_columna() -> None:
    """Cada columna y cada índice del modelo está en el DDL de la migración (el `alembic check` real es de G2)."""
    importar_modelos()
    ddl = _ddl("head")
    faltan = [
        f"{tabla.name}.{columna.name}"
        for tabla in Base.metadata.sorted_tables
        for columna in tabla.columns
        if not re.search(rf"\b{columna.name} ", ddl)
    ]

    assert faltan == []
    assert "CREATE INDEX ix_sesiones_cuenta_id ON sesiones (cuenta_id)" in ddl


def test_env_py_importa_los_modelos_con_importar_modelos() -> None:
    texto = (BACKEND / "alembic" / "env.py").read_text()

    assert "importar_modelos()" in texto


def test_trabajos_tiene_la_huella_unica_y_sus_indices() -> None:
    ddl = _ddl("0001:0002")

    assert re.search(r"CREATE TABLE trabajos \(", ddl)
    assert re.search(r"huella_trabajo VARCHAR\(64\) NOT NULL", ddl)
    assert re.search(r"UNIQUE \(huella_trabajo\)", ddl)
    for indice in ("ix_trabajos_estado_creado_en", "ix_trabajos_ambito", "ix_trabajos_propietario"):
        assert f"CREATE INDEX {indice} ON trabajos" in ddl


def test_bajar_la_migracion_de_trabajos_no_toca_las_cuentas() -> None:
    ddl = _ddl("0002:0001", bajar=True)

    assert "DROP TABLE trabajos" in ddl
    assert "cuentas" not in ddl
    assert "sesiones" not in ddl


def test_licitaciones_tiene_el_codigo_unico_y_el_indice_del_propietario() -> None:
    ddl = _ddl("0002:0003")

    assert re.search(r"CREATE TABLE licitaciones \(", ddl)
    assert re.search(r"codigo VARCHAR\(64\) NOT NULL", ddl)
    assert re.search(r"UNIQUE \(codigo\)", ddl)
    assert "CREATE INDEX ix_licitaciones_propietario ON licitaciones (tipo_propietario, owner_id)" in ddl


def test_bajar_la_migracion_de_licitaciones_no_toca_la_cola() -> None:
    ddl = _ddl("0003:0002", bajar=True)

    assert "DROP TABLE licitaciones" in ddl
    assert "trabajos" not in ddl


def test_las_horas_de_trabajos_son_datetime_6() -> None:
    ddl = _ddl("0001:0002")

    for columna in ("latido DATETIME(6)", "creado_en DATETIME(6) NOT NULL", "actualizado_en DATETIME(6) NOT NULL"):
        assert columna in ddl


def test_al_bajar_no_se_borra_el_indice_de_la_clave_foranea_antes_de_la_tabla() -> None:
    """MariaDB rechaza `DROP INDEX` si lo necesita una clave foránea (error 1553): el índice cae con la tabla."""
    ddl = _ddl("0001:base", bajar=True)

    assert "DROP INDEX ix_sesiones_cuenta_id" not in ddl
    assert ddl.index("DROP TABLE sesiones") < ddl.index("DROP TABLE cuentas")


def test_ejecuciones_tiene_una_por_ambito_y_version_y_las_llamadas_cuelgan_de_ella() -> None:
    ddl = _ddl("0003:0004")

    assert re.search(r"CREATE TABLE ejecuciones \(", ddl)
    assert "CONSTRAINT uq_ejecuciones_ambito_version UNIQUE (ambito, ambito_id, version_ambito)" in ddl
    assert "CREATE INDEX ix_ejecuciones_propietario ON ejecuciones (tipo_propietario, owner_id)" in ddl
    assert re.search(r"CREATE TABLE llamadas_modelo \(", ddl)
    assert "FOREIGN KEY(ejecucion_id) REFERENCES ejecuciones (id)" in ddl
    assert "coste_usd FLOAT," in ddl or "coste_usd DOUBLE" in ddl or "coste_usd FLOAT(53)" in ddl
    for columna in ("iniciada_en DATETIME(6) NOT NULL", "creada_en DATETIME(6) NOT NULL", "parametros TEXT"):
        assert columna in ddl
    # El resumen por etapa y el término se derivan de `trabajos` al leer: una columna escrita al cerrar se perdía
    # cuando dos workers cerraban a la vez.
    assert "terminada_en" not in ddl
    assert not re.search(r"\betapas\b", ddl)


def test_bajar_la_migracion_de_ejecuciones_borra_primero_las_llamadas() -> None:
    ddl = _ddl("0004:0003", bajar=True)

    assert ddl.index("DROP TABLE llamadas_modelo") < ddl.index("DROP TABLE ejecuciones")
    assert "DROP INDEX ix_llamadas_modelo_ejecucion" not in ddl
    assert "licitaciones" not in ddl


def test_las_horas_de_licitaciones_son_datetime_6_en_la_migracion() -> None:
    ddl = _ddl("0002:0003")

    for columna in (
        "fecha_cierre DATETIME(6)",
        "creada_en DATETIME(6) NOT NULL",
        "publicada_en DATETIME(6)",
    ):
        assert columna in ddl


def test_las_horas_de_licitaciones_son_datetime_6_en_el_modelo() -> None:
    from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

    from secopilot.persistencia.licitaciones import LicitacionFila

    dialecto = MariaDBDialect()
    tipos = {
        nombre: LicitacionFila.__table__.c[nombre].type.compile(dialect=dialecto)
        for nombre in ("fecha_cierre", "creada_en", "publicada_en")
    }

    assert tipos == dict.fromkeys(tipos, "DATETIME(6)")


def test_entidad_y_fase_no_tienen_limite_de_longitud() -> None:
    """Un `VARCHAR` corto da error (o trunca) con un nombre largo de entidad: son `TEXT`, como el resto de la ficha."""
    ddl = _ddl("0002:0003")

    assert re.search(r"\bentidad TEXT\b", ddl)
    assert re.search(r"\bfase TEXT\b", ddl)


def test_documentos_tiene_la_huella_unica_por_licitacion_y_cuelga_de_ella() -> None:
    ddl = _ddl("0004:0005")

    assert re.search(r"CREATE TABLE documentos \(", ddl)
    assert "CONSTRAINT uq_documentos_licitacion_huella UNIQUE (licitacion_id, huella_sha256)" in ddl
    assert "FOREIGN KEY(licitacion_id) REFERENCES licitaciones (id)" in ddl
    assert "CREATE INDEX ix_documentos_propietario ON documentos (tipo_propietario, owner_id)" in ddl
    assert "creado_en DATETIME(6) NOT NULL" in ddl
    assert re.search(r"tamano_bytes BIGINT NOT NULL", ddl)


def test_la_licitacion_gana_la_version_de_extraccion_con_valor_1() -> None:
    ddl = _ddl("0004:0005")

    assert re.search(r"ALTER TABLE licitaciones ADD COLUMN version_extraccion INTEGER NOT NULL DEFAULT '1'", ddl)


def test_bajar_la_migracion_de_documentos_quita_la_tabla_y_la_columna() -> None:
    ddl = _ddl("0005:0004", bajar=True)

    assert "DROP TABLE documentos" in ddl
    assert "DROP INDEX uq_documentos_licitacion_huella" not in ddl
    assert ddl.index("DROP TABLE documentos") < ddl.index("DROP COLUMN version_extraccion")


def test_bloques_tiene_texto_largo_y_se_borra_con_su_documento() -> None:
    ddl = _ddl("0005:0006")

    assert "texto MEDIUMTEXT NOT NULL" in ddl
    assert ddl.count("FOREIGN KEY(documento_id) REFERENCES documentos (id) ON DELETE CASCADE") == 2
    assert "CONSTRAINT uq_bloques_documento_pagina_orden UNIQUE (documento_id, pagina, orden)" in ddl


def test_documentos_de_empresa_licitacion_nula_ambito_generado_e_indice_unico_nuevo() -> None:
    ddl = _ddl("0006:0007")

    assert "CREATE INDEX ix_documentos_licitacion ON documentos (licitacion_id)" in ddl
    assert ddl.index("CREATE INDEX ix_documentos_licitacion") < ddl.index("DROP INDEX uq_documentos_licitacion_huella")
    assert "MODIFY licitacion_id UUID NULL" in ddl
    assert "ambito_id UUID GENERATED ALWAYS AS (coalesce(licitacion_id, owner_id)) STORED" in ddl
    assert "STORED NOT NULL" not in ddl  # MariaDB no admite NOT NULL en una columna generada (error 1064)
    assert "CONSTRAINT uq_documentos_ambito_huella UNIQUE (tipo_propietario, ambito_id, huella_sha256)" in ddl


def test_bajar_documentos_de_empresa_borra_los_de_empresa_y_restaura_la_unicidad_por_licitacion() -> None:
    ddl = _ddl("0007:0006", bajar=True)

    assert ddl.index("DELETE FROM trabajos WHERE ambito = 'repositorio'") < ddl.index(
        "DELETE FROM documentos WHERE licitacion_id IS NULL"
    )
    assert ddl.index("DELETE FROM documentos WHERE licitacion_id IS NULL") < ddl.index(
        "MODIFY licitacion_id UUID NOT NULL"
    )
    assert "DROP COLUMN ambito_id" in ddl
    assert "CONSTRAINT uq_documentos_licitacion_huella UNIQUE (licitacion_id, huella_sha256)" in ddl
    assert ddl.index("CONSTRAINT uq_documentos_licitacion_huella") < ddl.index("DROP INDEX ix_documentos_licitacion")


def test_requisitos_tiene_texto_largo_huella_unica_y_se_borra_con_su_documento() -> None:
    ddl = _ddl("0008:0009")

    assert "texto_literal MEDIUMTEXT NOT NULL" in ddl
    assert "estado_revision VARCHAR(30)," in ddl  # nula hasta la etapa `validacion`
    assert ddl.count("FOREIGN KEY(documento_id) REFERENCES documentos (id) ON DELETE CASCADE") == 2
    assert "CONSTRAINT uq_requisitos_documento_huella UNIQUE (documento_id, huella)" in ddl


def test_la_revision_de_requisitos_anade_columnas_sin_romper_las_filas_que_existan() -> None:
    ddl = _ddl("0009:0010")

    assert "ADD COLUMN fragmento_citado MEDIUMTEXT NOT NULL DEFAULT ''" in ddl
    assert "ADD COLUMN motivo_revision MEDIUMTEXT" in ddl


def test_las_decisiones_son_unicas_por_licitacion_y_huella_y_se_borran_con_la_licitacion() -> None:
    ddl = _ddl("0010:0011")

    assert "CONSTRAINT uq_decisiones_requisito_licitacion_huella UNIQUE (licitacion_id, huella)" in ddl
    assert "FOREIGN KEY(licitacion_id) REFERENCES licitaciones (id) ON DELETE CASCADE" in ddl
    assert "decidido_en DATETIME(6) NOT NULL" in ddl
    assert "DROP TABLE decisiones_requisito" in _ddl("0011:0010", bajar=True)


def test_fragmentos_es_una_columna_nula_de_lecturas_y_se_quita_al_bajar() -> None:
    subir = _ddl("0007:0008")
    bajar = _ddl("0008:0007", bajar=True)

    assert re.search(r"ALTER TABLE lecturas ADD COLUMN fragmentos INTEGER", subir)
    assert "NOT NULL" not in subir.split("fragmentos")[1].split(";")[0]
    assert "ALTER TABLE lecturas DROP COLUMN fragmentos" in bajar


def test_postulaciones_una_por_empresa_y_licitacion_y_vinculos_sin_repetir() -> None:
    ddl = _ddl("0011:0012")

    assert "CONSTRAINT uq_postulaciones_empresa_licitacion UNIQUE (owner_id, licitacion_id)" in ddl
    assert "FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE" in ddl
    assert (
        "CONSTRAINT uq_vinculos_postulacion_requisito_documento UNIQUE (postulacion_id, requisito_id, documento_id)"
        in ddl
    )
    bajar = _ddl("0012:0011", bajar=True)
    assert bajar.index("DROP TABLE vinculos") < bajar.index("DROP TABLE postulaciones")


def test_resultados_por_version_y_requisito_y_vinculos_fijados_que_caen_con_su_resultado() -> None:
    ddl = _ddl("0012:0013")

    assert "UNIQUE (postulacion_id, version_analisis, requisito_id)" in ddl
    assert "FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE" in ddl
    assert "FOREIGN KEY(resultado_id) REFERENCES resultados (id) ON DELETE CASCADE" in ddl
    bajar = _ddl("0013:0012", bajar=True)
    assert bajar.index("DROP TABLE vinculos_fijados") < bajar.index("DROP TABLE resultados")


def test_las_extracciones_anteriores_nacen_sin_paginas_sin_extraer() -> None:
    ddl = _ddl("0013:0014")

    assert re.search(r"ALTER TABLE extracciones ADD COLUMN paginas_sin_extraer \w+ NOT NULL DEFAULT '\[\]'", ddl)
    assert "DROP COLUMN paginas_sin_extraer" in _ddl("0014:0013", bajar=True)


def test_la_publicacion_atomica_anade_la_version_y_la_clave_foranea_del_vinculo() -> None:
    subir = _ddl("0014:0015")
    bajar = _ddl("0015:0014", bajar=True)

    assert re.search(r"ALTER TABLE licitaciones ADD COLUMN version_cambios INTEGER NOT NULL DEFAULT '0'", subir)
    assert "FOREIGN KEY(requisito_id) REFERENCES requisitos (id) ON DELETE RESTRICT" in subir
    assert subir.index("CREATE INDEX ix_vinculos_requisito") < subir.index("FOREIGN KEY(requisito_id)")
    assert bajar.index("DROP FOREIGN KEY fk_vinculos_requisito") < bajar.index("DROP INDEX ix_vinculos_requisito")


class _Op:
    """`alembic.op` sobre una base con `huerfanos` vínculos sin requisito; guarda el DDL que se le pide."""

    def __init__(self, huerfanos: int) -> None:
        self.ddl: list[str] = []
        self.consultas: list[str] = []
        self._huerfanos = huerfanos

    def get_context(self) -> Any:
        return SimpleNamespace(as_sql=False)

    def get_bind(self) -> Any:
        def execute(consulta: Any) -> Any:
            self.consultas.append(str(consulta))
            return SimpleNamespace(scalar_one=lambda: self._huerfanos)

        return SimpleNamespace(execute=execute)

    def __getattr__(self, nombre: str) -> Any:
        return lambda *_, **__: self.ddl.append(nombre)


def _migracion_0015() -> ModuleType:
    ruta = BACKEND / "alembic" / "versions" / "0015_publicacion_atomica.py"
    especificacion = importlib.util.spec_from_file_location("migracion_0015", ruta)
    assert especificacion is not None
    assert especificacion.loader is not None
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


def test_con_vinculos_huerfanos_la_migracion_para_antes_del_primer_ddl(monkeypatch: pytest.MonkeyPatch) -> None:
    modulo, op = _migracion_0015(), _Op(3)
    monkeypatch.setattr(modulo, "op", op)

    with pytest.raises(RuntimeError, match=r"3 vinculos(.|\n)*LEFT JOIN requisitos"):
        modulo.upgrade()

    assert op.ddl == []


def test_sin_vinculos_huerfanos_la_migracion_sigue(monkeypatch: pytest.MonkeyPatch) -> None:
    modulo, op = _migracion_0015(), _Op(0)
    monkeypatch.setattr(modulo, "op", op)

    modulo.upgrade()

    assert op.ddl == ["add_column", "create_index", "create_foreign_key"]
    assert len(op.consultas) == 1


def test_descomprimir_zip_anade_columnas_nulas_o_con_valor_y_los_rechazos_caen_con_su_zip() -> None:
    subir = _ddl("0016:0017")
    bajar = _ddl("0017:0016", bajar=True)

    assert re.search(r"ADD COLUMN tipo_contenido VARCHAR\(10\) NOT NULL DEFAULT 'archivo'", subir)
    assert "ADD COLUMN ruta_interna VARCHAR(1000)" in subir
    assert "MODIFY nombre VARCHAR(1000) NOT NULL" in subir
    assert "FOREIGN KEY(documento_id) REFERENCES documentos (id) ON DELETE CASCADE" in subir
    assert bajar.index("DELETE FROM trabajos") < bajar.index("DELETE FROM documentos")
    assert bajar.index("DELETE FROM documentos") < bajar.index("MODIFY nombre VARCHAR(255) NOT NULL")
    for borrado in ("vinculos_fijados", "vinculos"):
        assert bajar.index(f"DELETE FROM {borrado} WHERE") < bajar.index("DELETE FROM documentos")  # noqa: S608
    assert bajar.index("DELETE FROM documentos") < bajar.index("DROP TABLE rechazos_zip")


def test_la_calidad_de_lectura_anade_columnas_que_no_piden_nada_a_las_filas_que_hay() -> None:
    subir = _ddl("0017:0018")
    bajar = _ddl("0018:0017", bajar=True)

    assert re.search(r"ALTER TABLE lecturas ADD COLUMN calidades JSON\b(?! NOT NULL)", subir)
    assert re.search(r"ALTER TABLE requisitos ADD COLUMN lectura_deficiente BOOL NOT NULL DEFAULT false", subir)
    assert "ALTER TABLE lecturas DROP COLUMN calidades" in bajar
    assert "ALTER TABLE requisitos DROP COLUMN lectura_deficiente" in bajar


def test_leer_otros_formatos_rellena_lo_que_habia_y_baja_borrando_antes_los_datos() -> None:
    subir = _ddl("0018:0019")
    bajar = _ddl("0019:0018", bajar=True)

    assert re.search(r"ADD COLUMN formato VARCHAR\(10\) NOT NULL DEFAULT 'pdf'", subir)
    assert re.search(r"ADD COLUMN localizador VARCHAR\(255\) NOT NULL DEFAULT ''", subir)
    assert re.search(r"MODIFY caja_x0 DOUBLE NULL", subir)
    assert "UPDATE bloques SET localizador = concat('p. ', pagina)" in subir
    assert "UPDATE requisitos SET localizador = concat('p. ', pagina)" in subir
    assert "UPDATE documentos SET formato = 'zip' WHERE tipo_contenido = 'zip'" in subir
    for borrado in ("vinculos_fijados", "vinculos", "trabajos"):
        assert bajar.index(f"DELETE FROM {borrado} WHERE") < bajar.index("DELETE FROM documentos")  # noqa: S608
    assert bajar.index("DELETE FROM documentos") < bajar.index("MODIFY caja_x0 DOUBLE NOT NULL")


def test_el_ocr_anade_dos_tablas_y_columnas_nulas_en_lecturas() -> None:
    subir = _ddl("0019:0020")
    bajar = _ddl("0020:0019", bajar=True)

    assert "CREATE TABLE ocr_paginas" in subir
    assert "PRIMARY KEY (owner_id, huella_sha256, pagina, version_motor)" in subir
    assert "FOREIGN KEY(documento_id) REFERENCES documentos (id) ON DELETE CASCADE" in subir
    for columna in ("ocr_segundos", "ocr_paginas", "ocr_paralelo"):
        assert re.search(rf"ADD COLUMN {columna} \w+(?! NOT NULL)\b", subir)
        assert f"DROP COLUMN {columna}" in bajar
    assert "DROP TABLE ocr_paginas" in bajar
    assert "DROP TABLE progreso_ocr" in bajar
