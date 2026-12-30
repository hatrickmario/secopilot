"""Lo que de `requisitos` y `extracciones` se comprueba sin base de datos (G1). El contrato real es G2."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, NamedTuple
from uuid import UUID, uuid4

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
    def __init__(self, *filas: tuple[str, UUID, int]) -> None:
        """`filas` son las que ya tiene el documento: huella, id y revisión de la extracción."""
        self.consultas: list[tuple[str, Any]] = []
        self.sentencias: list[Any] = []
        self.filas = [_Previa(*fila) for fila in filas]

    def execute(self, consulta: Any, valores: Any = None) -> Any:
        self.sentencias.append(consulta)
        self.consultas.append((str(consulta), valores))
        return SimpleNamespace(all=lambda: self.filas)


class _Previa(NamedTuple):
    huella: str
    id: UUID
    revision_extraccion: int


def _inicios(sesion: _Sesion) -> list[str]:
    return [consulta.split(" (")[0].split(" WHERE")[0].split(" SET")[0].strip() for consulta, _ in sesion.consultas]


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


def test_escribir_sustituye_el_resumen_y_sin_requisitos_solo_guarda_el_resumen() -> None:
    con, sin = _Sesion(), _Sesion()

    escribir_extraccion(con, _resultado(2))  # type: ignore[arg-type]
    escribir_extraccion(sin, _resultado(0))  # type: ignore[arg-type]

    lectura, *escrituras = _inicios(con)
    assert lectura.startswith("SELECT requisitos.huella")
    assert escrituras == [
        "DELETE FROM extracciones",
        "INSERT INTO extracciones",
        "INSERT INTO requisitos",
    ]
    assert len(con.consultas[-1][1]) == 2
    resumen = con.sentencias[2].compile().params
    assert (resumen["requisitos_descartados"], resumen["paginas_sin_extraer"]) == (2, [3, 7])
    assert len(sin.consultas) == 3


def test_escribir_conserva_por_huella_y_no_borra_las_de_una_revision_anterior() -> None:
    resultado = replace(_resultado(2), revision=2)
    repetida = (resultado.requisitos[0].huella, uuid4(), 1)
    anterior, sustituida = ("a" * 64, uuid4(), 1), ("b" * 64, uuid4(), 2)
    sesion = _Sesion(repetida, anterior, sustituida)

    escribir_extraccion(sesion, resultado)  # type: ignore[arg-type]

    assert _inicios(sesion)[1:] == [
        "DELETE FROM requisitos",  # solo la de esta misma revisión que ya no aparece
        "DELETE FROM extracciones",
        "INSERT INTO extracciones",
        "UPDATE requisitos",  # la de la misma huella conserva su fila
        "UPDATE requisitos",  # la anterior queda detrás
        "INSERT INTO requisitos",
    ]
    assert [sustituida[1]] in sesion.sentencias[1].compile().params.values()
    conservada, apartada = (sesion.sentencias[i].compile().params for i in (4, 5))
    assert repetida[1] in conservada.values()
    assert (conservada["revision_extraccion"], conservada["estado_revision"]) == (2, None)
    assert (anterior[1] in apartada.values(), apartada["orden"]) == (True, 2)
    assert [v["huella"] for v in sesion.consultas[-1][1]] == [resultado.requisitos[1].huella]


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
        motor,
        tables=[Base.metadata.tables[t] for t in ("documentos", "requisitos", "decisiones_requisito", "extracciones")],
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
