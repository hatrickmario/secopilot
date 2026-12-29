"""Lo que de `bloques` y `lecturas` se comprueba sin base de datos (G1). El contrato real es G2."""

from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

from secopilot.dominio.bloques import Bloque, ResultadoLectura, ResumenLectura, TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.fragmentos import ResultadoIndexacion
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia import bloques as modulo
from secopilot.persistencia.bloques import (
    BloqueFila,
    LecturaFila,
    a_bloque,
    a_resumen,
    escribir_indexacion,
    escribir_lectura,
    escribir_resultado,
    valores_de_bloques,
)


def _resultado(cuantos: int) -> ResultadoLectura:
    documento = uuid4()
    bloques = tuple(
        Bloque(uuid4(), documento, 1, i, TipoBloque.fila_tabla, f"SINT {i}", (1.5, 2.5, 3.5, 4.5), "p. 1")
        for i in range(cuantos)
    )
    return ResultadoLectura(
        TipoPropietario.administracion, OWNER_ADMINISTRACION, uuid4(), documento, ResumenLectura(1, ()), bloques
    )


class _Sesion:
    def __init__(self) -> None:
        self.consultas: list[Any] = []

    def execute(self, consulta: Any, valores: Any = None) -> None:
        self.consultas.append((consulta, valores))


def _sql(consulta: Any) -> str:
    return str(consulta.compile(dialect=MariaDBDialect()))


def test_los_valores_llevan_el_propietario_y_la_caja_desplegada() -> None:
    resultado = _resultado(2)

    primera, _ = valores_de_bloques(resultado)

    assert primera["owner_id"] == OWNER_ADMINISTRACION
    assert primera["tipo_propietario"] == "administracion"
    assert primera["ambito_id"] == resultado.ambito_id
    assert (primera["caja_x0"], primera["caja_top"], primera["caja_x1"], primera["caja_bottom"]) == (1.5, 2.5, 3.5, 4.5)
    assert primera["tipo"] == "fila_tabla"


def test_la_fila_vuelve_a_ser_el_bloque_y_el_resumen() -> None:
    resultado = _resultado(1)
    fila = BloqueFila(**valores_de_bloques(resultado)[0])
    assert a_bloque(fila) == resultado.bloques[0]
    lectura = LecturaFila(documento_id=uuid4(), paginas=4, paginas_requieren_ocr=[2, 3])
    assert a_resumen(lectura) == ResumenLectura(4, (2, 3), None)
    assert (
        a_resumen(LecturaFila(documento_id=uuid4(), paginas=1, paginas_requieren_ocr=[], fragmentos=7)).fragmentos == 7
    )


def test_escribir_borra_lo_anterior_con_propietario_y_luego_inserta_en_lotes(monkeypatch: Any) -> None:
    monkeypatch.setattr(modulo, "LOTE", 2)
    sesion = _Sesion()

    escribir_lectura(sesion, _resultado(5))  # type: ignore[arg-type]

    sentencias = [_sql(c).split()[0:3] for c, _ in sesion.consultas]
    assert sentencias[:2] == [["DELETE", "FROM", "bloques"], ["DELETE", "FROM", "lecturas"]]
    assert sentencias[2] == ["INSERT", "INTO", "lecturas"]
    assert [len(v) for c, v in sesion.consultas[3:]] == [2, 2, 1]
    assert all("owner_id" in _sql(c) for c, _ in sesion.consultas[:2])


def _indexacion() -> ResultadoIndexacion:
    return ResultadoIndexacion(TipoPropietario.empresa, OWNER_ADMINISTRACION, uuid4(), uuid4(), 7)


def test_escribir_indexacion_actualiza_solo_el_recuento_del_documento_de_ese_propietario() -> None:
    sesion = _Sesion()

    escribir_indexacion(sesion, _indexacion())  # type: ignore[arg-type]

    ((consulta, _),) = sesion.consultas
    sql = _sql(consulta)
    assert sql.startswith("UPDATE lecturas SET fragmentos=")
    assert "documento_id" in sql
    assert "owner_id" in sql


def test_escribir_resultado_despacha_por_tipo() -> None:
    lectura, indexacion = _Sesion(), _Sesion()

    escribir_resultado(lectura, _resultado(1))  # type: ignore[arg-type]
    escribir_resultado(indexacion, _indexacion())  # type: ignore[arg-type]

    assert [_sql(c).split()[0] for c, _ in lectura.consultas][:2] == ["DELETE", "DELETE"]
    assert [_sql(c).split()[0] for c, _ in indexacion.consultas] == ["UPDATE"]


def test_escribir_resultado_rechaza_un_tipo_desconocido() -> None:
    with pytest.raises(AssertionError):
        escribir_resultado(_Sesion(), object())  # type: ignore[arg-type]


def test_el_texto_de_extraccion_de_una_fila_de_tabla_va_y_vuelve() -> None:
    documento = uuid4()
    fila = Bloque(
        uuid4(),
        documento,
        1,
        0,
        TipoBloque.fila_tabla,
        "a | b",
        None,
        "p. 1, tabla 1, fila 1",
        texto_extraccion="x: a | b",
    )
    resultado = ResultadoLectura(
        TipoPropietario.administracion, OWNER_ADMINISTRACION, uuid4(), documento, ResumenLectura(1, ()), (fila,)
    )

    assert a_bloque(BloqueFila(**valores_de_bloques(resultado)[0])) == fila
