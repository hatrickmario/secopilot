"""Lo que de `postulaciones` y `vinculos` se comprueba sin base de datos (G1). El contrato real es G2."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.postulaciones import EstadoPostulacion
from secopilot.persistencia.postulaciones import PostulacionFila, PostulacionRepositorio

EMPRESA = OwnerId(uuid4())


class _Filas:
    def __init__(self, filas: list[Any]) -> None:
        self._filas = filas

    def scalars(self) -> "_Filas":
        return self

    def first(self) -> Any:
        return self._filas[0] if self._filas else None

    def all(self) -> list[Any]:
        return self._filas

    def __iter__(self) -> Any:
        return iter(self._filas)


class _Sesion:
    """La primera consulta devuelve una postulación en borrador; las demás, nada."""

    def __init__(self) -> None:
        self.sentencias: list[Any] = []

    def execute(self, consulta: Any, valores: Any = None) -> _Filas:
        self.sentencias.append(consulta)
        fila = PostulacionFila(estado=EstadoPostulacion.borrador.value)
        return _Filas([fila] if len(self.sentencias) == 1 else [])

    def __enter__(self) -> "_Sesion":
        return self

    def __exit__(self, *_: object) -> None:
        return None


def _reemplazar(repositorio: PostulacionRepositorio) -> None:
    repositorio.reemplazar(uuid4(), uuid4(), [uuid4()], owner_id=EMPRESA, creado_en=datetime.now(UTC))


def _confirmar(repositorio: PostulacionRepositorio) -> None:
    repositorio.confirmar(uuid4(), [], [], [], owner_id=EMPRESA, version_analisis=1, confirmada_en=datetime.now(UTC))


@pytest.mark.parametrize("operacion", [_reemplazar, _confirmar])
def test_lo_primero_es_bloquear_la_postulacion_de_la_empresa(operacion: Any) -> None:
    """`SELECT ... FOR UPDATE` filtrado por `owner_id` (ADR-008 §3.4)."""
    sesion = _Sesion()
    fabrica = type("_F", (), {"begin": lambda self: sesion})()

    operacion(PostulacionRepositorio(fabrica))

    compilada = sesion.sentencias[0].compile(dialect=MariaDBDialect())
    assert "FOR UPDATE" in str(compilada)
    assert "postulaciones.owner_id = " in str(compilada)
    assert EMPRESA in compilada.params.values()
