"""Lo que de `requisitos` y `extracciones` se comprueba sin base de datos (G1). El contrato real es G2."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect
from sqlalchemy.orm import sessionmaker

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import LicitacionPublicada
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    Decision,
    EstadoRevision,
    Requisito,
    ResultadoExtraccion,
    TipoRequisito,
)
from secopilot.dominio.trabajos import TipoPropietario
from secopilot.persistencia.base import Base
from secopilot.persistencia.documentos import DocumentoFila
from secopilot.persistencia.requisitos import (
    RequisitoFila,
    RequisitoRepositorio,
    a_requisito,
    escribir_extraccion,
    valores_de_requisitos,
)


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
            localizador="p. 1",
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


def test_decidir_bloquea_solo_la_licitacion_del_propietario() -> None:
    """`SELECT ... FOR UPDATE` filtrado por `owner_id` (ADR-008 §3.4); sin fila, no se guarda nada."""

    class _SesionSinLicitacion(_Sesion):
        def __init__(self) -> None:
            super().__init__()
            self.anadidas: list[Any] = []

        def execute(self, consulta: Any, valores: Any = None) -> Any:
            super().execute(consulta, valores)
            return type("_R", (), {"scalar_one_or_none": lambda self: None})()

        def add_all(self, filas: list[Any]) -> None:
            self.anadidas.extend(filas)

    sesion = _SesionSinLicitacion()
    contexto = type("_C", (), {"__enter__": lambda self: sesion, "__exit__": lambda self, *a: False})
    fabrica = type("_F", (), {"begin": lambda self: contexto()})()
    decision = Decision(uuid4(), "a" * 64, EstadoRevision.confirmado, None, uuid4(), datetime.now(UTC))

    with pytest.raises(LicitacionPublicada):
        RequisitoRepositorio(fabrica).decidir([decision], owner_id=OWNER_ADMINISTRACION)

    (bloqueo,) = sesion.sentencias
    compilada = bloqueo.compile(dialect=MariaDBDialect())
    sql = str(compilada)
    assert "FOR UPDATE" in sql
    assert "licitaciones.owner_id = " in sql
    assert OWNER_ADMINISTRACION in compilada.params.values()
    assert sesion.anadidas == []


@pytest.mark.scenario("pruebas-pendientes-s1:requisito-sin-documento")
def test_listar_cuenta_y_pagina_solo_los_requisitos_con_documento_y_trae_su_nombre() -> None:
    """Sobre SQLite, que no aplica las claves foráneas y deja montar el requisito huérfano."""
    motor = create_engine("sqlite://")
    Base.metadata.create_all(
        motor, tables=[Base.metadata.tables[t] for t in ("documentos", "requisitos", "decisiones_requisito")]
    )
    fabrica = sessionmaker(motor)
    resultado = _resultado(3)
    huerfano = _resultado(1)
    with fabrica.begin() as sesion:
        sesion.add(
            DocumentoFila(
                id=resultado.documento_id,
                tipo_propietario=TipoPropietario.administracion.value,
                owner_id=OWNER_ADMINISTRACION,
                licitacion_id=resultado.ambito_id,
                nombre="SINT-a.pdf",
                huella_sha256="a" * 64,
                tamano_bytes=1,
                creado_en=datetime(2026, 12, 19, tzinfo=UTC).replace(tzinfo=None),
            )
        )
        sesion.add_all([RequisitoFila(**v) for v in valores_de_requisitos(resultado)])
        (valores,) = valores_de_requisitos(huerfano)
        sesion.add(RequisitoFila(**valores | {"ambito_id": resultado.ambito_id}))
    repositorio = RequisitoRepositorio(fabrica)

    def listar(**filtro: Any) -> tuple[list[tuple[str, str]], int]:
        filas, total = repositorio.listar(resultado.ambito_id, owner_id=OWNER_ADMINISTRACION, **filtro)
        return [(x.requisito.texto_literal, x.documento_nombre) for x in filas], total

    assert listar(limite=2) == ([("SINT 0", "SINT-a.pdf"), ("SINT 1", "SINT-a.pdf")], 3)
    assert listar(limite=2, desplazamiento=2) == ([("SINT 2", "SINT-a.pdf")], 3)
    assert listar(limite=2, desplazamiento=9) == ([], 3)
    assert listar(limite=None, documento_id=huerfano.documento_id) == ([], 0)
