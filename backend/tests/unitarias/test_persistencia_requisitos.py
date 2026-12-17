"""Lo que de `requisitos` y `extracciones` se comprueba sin base de datos (G1). El contrato real es G2."""

from typing import Any
from uuid import uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    EstadoRevision,
    Requisito,
    ResultadoExtraccion,
    TipoRequisito,
)
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.requisitos import RequisitoFila, a_requisito, escribir_extraccion, valores_de_requisitos


def _resultado(cuantos: int, estado: EstadoRevision | None = None) -> ResultadoExtraccion:
    documento = uuid4()
    requisitos = tuple(
        Requisito(
            id=uuid4(),
            documento_id=documento,
            texto_literal=f"SINT {i}",
            pagina=1,
            bloque_id=uuid4(),
            tipo=TipoRequisito.habilitante,
            categoria=CategoriaRequisito.juridica,
            huella=f"{i:064d}",
            fragmento_citado=f"SINT {i}\nSINT siguiente",
            estado_revision=estado,
            motivo_revision="SINT motivo" if estado else None,
        )
        for i in range(cuantos)
    )
    return ResultadoExtraccion(
        TipoPropietario.administracion,
        OWNER_ADMINISTRACION,
        uuid4(),
        documento,
        requisitos,
        descartados=2,
        paginas_sin_extraer=(3, 7),
    )


class _Sesion:
    def __init__(self) -> None:
        self.consultas: list[tuple[str, Any]] = []
        self.sentencias: list[Any] = []

    def execute(self, consulta: Any, valores: Any = None) -> None:
        self.sentencias.append(consulta)
        self.consultas.append((str(consulta), valores))


@pytest.mark.parametrize("estado", [None, EstadoRevision.pendiente_revision])
def test_la_fila_vuelve_a_ser_el_requisito(estado: EstadoRevision | None) -> None:
    resultado = _resultado(1, estado)

    (valores,) = valores_de_requisitos(resultado)

    assert (valores["owner_id"], valores["ambito_id"], valores["orden"]) == (
        OWNER_ADMINISTRACION,
        resultado.ambito_id,
        0,
    )
    assert a_requisito(RequisitoFila(**valores)) == resultado.requisitos[0]


def test_escribir_sustituye_lo_anterior_y_sin_requisitos_solo_guarda_el_resumen() -> None:
    con, sin = _Sesion(), _Sesion()

    escribir_extraccion(con, _resultado(2))  # type: ignore[arg-type]
    escribir_extraccion(sin, _resultado(0))  # type: ignore[arg-type]

    inicios = [consulta.split(" (")[0].split(" WHERE")[0].strip() for consulta, _ in con.consultas]
    assert inicios == [
        "DELETE FROM requisitos",
        "DELETE FROM extracciones",
        "INSERT INTO extracciones",
        "INSERT INTO requisitos",
    ]
    assert len(con.consultas[-1][1]) == 2
    resumen = con.sentencias[2].compile().params
    assert (resumen["requisitos_descartados"], resumen["paginas_sin_extraer"]) == (2, [3, 7])
    assert len(sin.consultas) == 3
