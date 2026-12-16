"""Fusión de las ramas de búsqueda y reordenadores (change `valorar-requisitos`)."""

import sys
from types import ModuleType
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.fragmentos import Hit, ResultadoBusqueda
from secopilot.dominio.recuperacion import CANDIDATOS_FUSIONADOS, FragmentoRecuperado, fusionar
from secopilot.ia.reordenador import ReordenadorBge, ReordenadorDeterminista

DOC_A, DOC_B = uuid4(), uuid4()


def _hit(identificador: str, puntuacion: float, documento_id: UUID = DOC_A, pagina: int = 1) -> Hit:
    payload = {"documento_id": str(documento_id), "pagina": pagina, "texto": f"SINT {identificador}"}
    return Hit(identificador, puntuacion, payload)


def _textos(fragmentos: list[FragmentoRecuperado]) -> list[str]:
    return [f.texto.removeprefix("SINT ") for f in fragmentos]


def _fragmento(texto: str) -> FragmentoRecuperado:
    return FragmentoRecuperado(DOC_A, 1, texto)


def test_la_rama_lexica_pesa_mas_que_la_densa() -> None:
    densa = [_hit("a", 0.9), _hit("b", 0.5), _hit("c", 0.1)]
    lexica = [_hit("b", 12.0), _hit("c", 7.0), _hit("a", 2.0)]

    # a: 0,2·1 + 0,8·0 = 0,2; b: 0,2·0,5 + 0,8·1 = 0,9; c: 0,2·0 + 0,8·0,5 = 0,4
    assert _textos(fusionar(ResultadoBusqueda(densa, lexica), [DOC_A])) == ["b", "c", "a"]


def test_un_fragmento_de_una_sola_rama_suma_cero_en_la_otra() -> None:
    busqueda = ResultadoBusqueda([_hit("densa", 0.4)], [_hit("lexica", 3.0)])

    assert _textos(fusionar(busqueda, [DOC_A])) == ["lexica", "densa"]


def test_a_igual_puntuacion_manda_la_asociacion_la_pagina_y_el_texto() -> None:
    densa = [_hit("z", 0.5, DOC_A, 1), _hit("y", 0.5, DOC_B, 2), _hit("x", 0.5, DOC_B, 1), _hit("w", 0.5, DOC_B, 1)]

    assert _textos(fusionar(ResultadoBusqueda(densa, []), [DOC_B, DOC_A])) == ["w", "x", "y", "z"]


def test_se_quedan_los_mejores_candidatos() -> None:
    densa = [_hit(str(i), float(i)) for i in range(CANDIDATOS_FUSIONADOS + 5)]

    fusionados = fusionar(ResultadoBusqueda(densa, []), [DOC_A])

    assert len(fusionados) == CANDIDATOS_FUSIONADOS
    assert fusionados[0].texto == f"SINT {CANDIDATOS_FUSIONADOS + 4}"


def test_sin_resultados_no_hay_fragmentos() -> None:
    assert fusionar(ResultadoBusqueda([], []), [DOC_A]) == []


def test_el_determinista_ordena_por_palabras_compartidas_y_conserva_el_orden_en_los_empates() -> None:
    fragmentos = [_fragmento("otra cosa"), _fragmento("nada"), _fragmento("Certificado de Existencia")]

    ordenados = ReordenadorDeterminista().reordenar("certificado de existencia", fragmentos)

    assert ordenados == [fragmentos[2], fragmentos[0], fragmentos[1]]
    assert ReordenadorDeterminista().reordenar("", fragmentos) == fragmentos


def test_bge_ordena_por_la_puntuacion_del_modelo_y_lo_carga_una_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    cargas: list[str] = []

    class CrossEncoderFalso:
        def __init__(self, nombre: str) -> None:
            cargas.append(nombre)

        def predict(self, pares: list[tuple[str, str]]) -> list[float]:
            assert all(consulta == "consulta" for consulta, _ in pares)
            return [float(len(texto)) for _, texto in pares]

    falso: Any = ModuleType("sentence_transformers")
    falso.CrossEncoder = CrossEncoderFalso
    monkeypatch.setitem(sys.modules, "sentence_transformers", falso)
    reordenador = ReordenadorBge("modelo/falso")
    corto, largo = _fragmento("a"), _fragmento("aaa")

    assert reordenador.reordenar("consulta", []) == []
    assert cargas == []  # sin fragmentos no se carga nada
    assert reordenador.reordenar("consulta", [corto, largo]) == [largo, corto]
    reordenador.reordenar("consulta", [corto])
    assert cargas == ["modelo/falso"]


def test_bge_sin_el_extra_dice_como_instalarlo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    with pytest.raises(RuntimeError, match="uv sync --extra modelos"):
        ReordenadorBge().reordenar("consulta", [_fragmento("a")])
