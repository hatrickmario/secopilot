"""`escribir_expansion`: orden de inserción de los hijos y búsqueda del que ya existía (sin base de datos)."""

from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.exc import IntegrityError

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.documentos import Causa, DocumentoEmpresa
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.dominio.zip import HijoDeZip, ResultadoExpansion
from secopilot.persistencia.documentos import HUELLA_UNICA, escribir_expansion

EMPRESA = OwnerId(uuid4())


class _Sesion:
    """Todo lo insertado choca con la restricción de huella si `repetidas`."""

    def __init__(self, repetidas: bool) -> None:
        self.repetidas = repetidas
        self.intentadas: list[str] = []
        self.rechazos: list[Any] = []
        self.consultas: list[str] = []

    def begin_nested(self) -> Any:
        return nullcontext()

    def add(self, fila: Any) -> None:
        self.intentadas.append(fila.huella_sha256)
        if self.repetidas:
            raise IntegrityError("INSERT", {}, Exception(1062, HUELLA_UNICA))

    def execute(self, consulta: Any) -> Any:
        self.consultas.append(str(consulta.compile(dialect=MariaDBDialect())))
        return type("_R", (), {"scalar_one_or_none": lambda self: None})()

    def add_all(self, filas: Any) -> None:
        self.rechazos = list(filas)

    def flush(self) -> None:
        return None


def _resultado(*huellas: str) -> ResultadoExpansion:
    hijos = tuple(
        HijoDeZip(
            DocumentoEmpresa(uuid4(), h, h * 64, 1, datetime(2026, 12, 23, tzinfo=UTC), ruta_interna=f"SINT-{h}"), h
        )
        for h in huellas
    )
    return ResultadoExpansion(TipoPropietario.empresa, EMPRESA, EMPRESA, uuid4(), hijos, ())


def test_los_hijos_se_insertan_por_huella_para_que_dos_zip_no_se_interbloqueen() -> None:
    sesion = _Sesion(repetidas=False)

    escribir_expansion(sesion, _resultado("c", "a", "b"))  # type: ignore[arg-type]

    assert sesion.intentadas == [h * 64 for h in "abc"]


def test_los_duplicados_salen_en_el_orden_del_zip_y_se_buscan_entre_los_del_propietario() -> None:
    sesion = _Sesion(repetidas=True)
    resultado = _resultado("c", "a", "b")

    omitidos = escribir_expansion(sesion, resultado)  # type: ignore[arg-type]

    assert omitidos == {h.documento.id for h in resultado.hijos}
    assert [(r.ruta_interna, r.causa) for r in sesion.rechazos] == [(f"SINT-{h}", Causa.duplicado.value) for h in "cab"]
    assert all("documentos.owner_id =" in consulta for consulta in sesion.consultas)
