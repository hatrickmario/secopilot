"""Unitarias de `harness.emparejamiento`, `harness.metricas` y `harness.gold` (EBI-114)."""

import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from secopilot.harness.emparejamiento import Elemento, Par, emparejar, solape
from secopilot.harness.gold import GoldInvalido, leer_gold, traducir_categoria, traducir_tipo
from secopilot.harness.informe import Repeticion, metricas_gold
from secopilot.harness.metricas import coincidencia, exactitud, precision, razon, recall


def _e(id: str, pagina: int, texto: str, orden: int = 0, tipo: str | None = None, cat: str | None = None) -> Elemento:
    return Elemento(id=id, pagina=pagina, texto=texto, orden=orden, tipo=tipo, categoria=cat)


def test_solape_con_anotado_vacio_es_cero() -> None:
    assert solape("algo", "   ") == 0.0


@given(st.text(max_size=40), st.text(min_size=1, max_size=40))
def test_solape_esta_entre_cero_y_uno(a: str, b: str) -> None:
    assert 0.0 <= solape(a, b) <= 1.0


@given(st.text(min_size=1, max_size=40))
def test_un_texto_se_solapa_del_todo_consigo_mismo(a: str) -> None:
    if a.split():
        assert solape(a, a) == pytest.approx(1.0)


def test_emparejar_sin_elementos() -> None:
    resultado = emparejar([], [])
    assert (resultado.pares, resultado.sin_anotado, resultado.sin_propuesta) == ([], [], [])


def test_un_extraido_solo_empareja_con_un_anotado() -> None:
    resultado = emparejar([_e("e", 1, "0123456789")], [_e("a1", 1, "0123456789"), _e("a2", 1, "0123456789", orden=1)])
    assert [(p.extraido.id, p.anotado.id) for p in resultado.pares] == [("e", "a1")]
    assert [a.id for a in resultado.sin_propuesta] == ["a2"]


def test_razon_y_derivadas() -> None:
    assert razon(1, 0) is None
    assert razon(0, 4) == 0.0
    assert precision(3, 4) == 0.75
    assert recall(3, 5) == pytest.approx(0.6)
    assert precision(0, 0) is None
    assert recall(0, 0) is None


def _par(tipo_e: str, cat_e: str, tipo_a: str, cat_a: str) -> Par:
    return Par(_e("e", 1, "x", tipo=tipo_e, cat=cat_e), _e("a", 1, "x", tipo=tipo_a, cat=cat_a), 1.0)


def test_exactitud_de_tipo_y_categoria() -> None:
    pares = [_par("t", "c", "t", "c"), _par("t", "c", "u", "c"), _par("t", "c", "t", "d")]
    assert exactitud(pares, "tipo") == pytest.approx(2 / 3)
    assert exactitud(pares, "categoria") == pytest.approx(2 / 3)
    assert exactitud([], "tipo") is None


def test_coincidencia_cuenta_tipo_y_categoria_a_la_vez() -> None:
    resultado = coincidencia([_par("t", "c", "t", "c"), _par("t", "c", "u", "c"), _par("t", "c", "t", "d")])
    assert (resultado.emparejadas, resultado.coinciden) == (3, 1)
    assert resultado.proporcion == pytest.approx(1 / 3)
    assert coincidencia([]).proporcion is None


def test_traduccion_del_vocabulario() -> None:
    assert traducir_tipo("ponderable") == "criterio_ponderable"
    assert traducir_tipo("especificacion") == "especificacion_tecnica"
    assert traducir_tipo("documento") == "documento_obligatorio"
    assert traducir_tipo("habilitante") == "habilitante"
    assert traducir_tipo("criterio_ponderable") == "criterio_ponderable"
    assert traducir_categoria("equipo") == "equipo_de_trabajo"
    assert traducir_categoria("equipo_de_trabajo") == "equipo_de_trabajo"
    assert traducir_categoria("juridica") == "juridica"
    with pytest.raises(GoldInvalido, match="tipo desconocido"):
        traducir_tipo("otro")
    with pytest.raises(GoldInvalido, match="categoría desconocida"):
        traducir_categoria("otra")


def test_leer_gold(tmp_path: Path) -> None:
    fila = {"id": "G1", "pagina": 2, "texto": "SINT t", "tipo": "documento", "categoria": "equipo"}
    ruta = tmp_path / "gold.json"
    ruta.write_text(json.dumps({"anotador": "acordado", "requisitos": [fila, {**fila, "id": "G2"}]}), encoding="utf-8")
    elementos = leer_gold(ruta)
    assert [(e.id, e.pagina, e.orden, e.tipo, e.categoria) for e in elementos] == [
        ("G1", 2, 0, "documento_obligatorio", "equipo_de_trabajo"),
        ("G2", 2, 1, "documento_obligatorio", "equipo_de_trabajo"),
    ]


def test_otra_pagina_y_bajo_umbral_no_empareja() -> None:
    resultado = emparejar([_e("e1", 2, "0123456789"), _e("e2", 1, "zzzzzzzzzz")], [_e("a1", 1, "0123456789")])
    assert resultado.pares == []
    assert [e.id for e in resultado.sin_anotado] == ["e1", "e2"]


def _repeticion(guardadas: list[Elemento], estados: dict[str, str]) -> Repeticion:
    return Repeticion(1, 0, None, guardadas, estados, None)  # type: ignore[arg-type]  # las métricas no leen la ejecución


@pytest.mark.scenario("pruebas-pendientes-s1:propuestas-confirmadas-en-las-metricas-del-gold")
def test_las_confirmadas_cuentan_como_validadas() -> None:
    estados = {
        "confirmada": "confirmado",
        "automatica": "validado_automaticamente",
        "sobrante": "confirmado",
        "descartada": "descartado",
        "pendiente": "pendiente_revision",
    }
    textos = {
        "confirmada": "aaaaaaaaaa",
        "automatica": "bbbbbbbbbb",
        "sobrante": "cccccccccc",
        "descartada": "dddddddddd",
        "pendiente": "eeeeeeeeee",
    }
    anotados = [_e(f"a-{i}", 1, textos[i]) for i in ("confirmada", "automatica")]

    metricas = metricas_gold(_repeticion([_e(i, 1, t) for i, t in textos.items()], estados), anotados, (1, 1))

    assert (metricas["validadas"], metricas["pendientes"], metricas["validadas_sin_anotado"]) == (3, 1, 1)


@pytest.mark.scenario("pruebas-pendientes-s1:desempate-por-orden")
def test_a_igual_solape_se_empareja_la_propuesta_de_menor_orden() -> None:
    texto = "0123456789"
    despues, antes = _e("despues", 1, texto, orden=2), _e("antes", 1, texto, orden=1)

    resultado = emparejar([despues, antes], [_e("a1", 1, texto)])

    assert [p.extraido.id for p in resultado.pares] == ["antes"]
    assert [e.id for e in resultado.sin_anotado] == ["despues"]
    estados = {"antes": "pendiente_revision", "despues": "confirmado"}
    metricas = metricas_gold(_repeticion([despues, antes], estados), [_e("a1", 1, texto)], (1, 1))
    assert (metricas["validadas"], metricas["validadas_sin_anotado"]) == (1, 1)
