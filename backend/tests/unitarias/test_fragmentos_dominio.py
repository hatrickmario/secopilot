"""Troceado parent-child y reglas de búsqueda léxica del dominio (EBI-131, tarea 1.3)."""

from uuid import UUID, uuid4, uuid5

import pytest

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.fragmentos import (
    TAMANO_MAX_HIJO,
    Fragmento,
    id_de_termino,
    puntuar_bm25,
    terminos,
    trocear,
    vector_disperso,
)
from secopilot.dominio.trabajos import TipoPropietario

DOC = UUID("11111111-1111-4111-8111-111111111111")
EMPRESA = OwnerId(UUID("00000000-0000-4000-8000-00000000000a"))


def _bloque(pagina: int, orden: int, texto: str, tipo: TipoBloque = TipoBloque.texto, doc: UUID = DOC) -> Bloque:
    return Bloque(uuid4(), doc, pagina, orden, tipo, texto, (0.0, 0.0, 1.0, 1.0))


def _trocear(*bloques: Bloque) -> list[Fragmento]:
    return trocear(bloques, tipo_propietario=TipoPropietario.empresa, owner_id=EMPRESA)


def test_las_lineas_consecutivas_de_una_pagina_forman_un_hijo() -> None:
    (hijo,) = _trocear(_bloque(1, 0, "uno"), _bloque(1, 1, "dos"))
    assert hijo.texto == "uno\ndos"
    assert (hijo.pagina, hijo.orden) == (1, 0)
    assert hijo.id == uuid5(DOC, f"{EMPRESA}:1:0")
    assert hijo.padre_id == f"{DOC}:1"


def test_el_payload_lleva_el_propietario_y_el_padre() -> None:
    (hijo,) = _trocear(_bloque(2, 0, "texto"))
    assert hijo.payload == {
        "owner_id": str(EMPRESA),
        "owner_type": "empresa",
        "documento_id": str(DOC),
        "pagina": 2,
        "level": "hijo",
        "padre_id": f"{DOC}:2",
        "texto": "texto",
    }


def test_cada_fila_de_tabla_es_un_hijo_y_corta_el_grupo() -> None:
    hijos = _trocear(
        _bloque(1, 0, "antes"),
        _bloque(1, 1, "a | b", TipoBloque.fila_tabla),
        _bloque(1, 2, "c | d", TipoBloque.fila_tabla),
        _bloque(1, 3, "despues"),
    )
    assert [h.texto for h in hijos] == ["antes", "a | b", "c | d", "despues"]
    assert [h.orden for h in hijos] == [0, 1, 2, 3]


def test_un_grupo_no_pasa_de_800_caracteres_ni_solapa() -> None:
    lineas = ["x" * 500, "y" * 300, "z" * 10]  # 500 + 1 + 300 = 801: no cabe
    hijos = _trocear(*[_bloque(1, i, t) for i, t in enumerate(lineas)])
    assert [h.texto for h in hijos] == ["x" * 500, "y" * 300 + "\n" + "z" * 10]
    assert all(len(h.texto) <= TAMANO_MAX_HIJO for h in hijos)


def test_un_grupo_de_exactamente_800_caracteres_cabe() -> None:
    (hijo,) = _trocear(_bloque(1, 0, "x" * 399), _bloque(1, 1, "y" * 400))
    assert len(hijo.texto) == 800


def test_una_linea_de_mas_de_800_se_corta_en_palabras() -> None:
    palabras = ["palabra"] * 200  # 1.399 caracteres
    hijos = _trocear(_bloque(1, 0, " ".join(palabras)))
    assert len(hijos) == 2
    assert all(len(h.texto) <= TAMANO_MAX_HIJO for h in hijos)
    assert " ".join(h.texto for h in hijos).split() == palabras


def test_una_palabra_de_mas_de_800_se_corta_por_caracteres() -> None:
    hijos = _trocear(_bloque(1, 0, "ab " + "x" * 1700 + " fin"))
    assert [len(h.texto) for h in hijos] == [2, 800, 800, 100 + 1 + 3]
    assert hijos[-1].texto == "x" * 100 + " fin"


def test_una_pagina_sin_bloques_o_con_texto_en_blanco_no_da_hijos() -> None:
    hijos = _trocear(_bloque(1, 0, "texto"), _bloque(2, 0, "   "), _bloque(3, 0, "otro"))
    assert [h.pagina for h in hijos] == [1, 3]
    assert _trocear() == []


def test_el_troceado_ordena_paginas_y_ordenes_y_es_estable() -> None:
    desordenados = [_bloque(2, 0, "p2"), _bloque(1, 1, "b"), _bloque(1, 0, "a")]
    primero = _trocear(*desordenados)
    segundo = _trocear(*reversed(desordenados))
    assert [h.texto for h in primero] == ["a\nb", "p2"]
    assert primero == segundo


def test_los_ids_dependen_del_documento() -> None:
    otro = UUID("22222222-2222-4222-8222-222222222222")
    (a,) = _trocear(_bloque(1, 0, "x"))
    (b,) = _trocear(_bloque(1, 0, "x", doc=otro))
    assert a.id != b.id


def test_los_terminos_van_en_minusculas_y_sin_tildes() -> None:
    assert terminos("Consultoría en TECNOLOGÍAS, año 2026: ¡SINT-C-001!") == [
        "consultoria",
        "en",
        "tecnologias",
        "ano",
        "2026",
        "sint",
        "c",
        "001",
    ]


def test_el_id_de_termino_es_estable_y_de_32_bits() -> None:
    assert id_de_termino("software") == id_de_termino("software")
    assert 0 <= id_de_termino("software") < 2**32
    assert id_de_termino("software") != id_de_termino("hardware")


def test_el_vector_disperso_cuenta_las_apariciones() -> None:
    vector = vector_disperso("Software y software, sin tildes")
    assert vector[id_de_termino("software")] == 2.0
    assert vector[id_de_termino("y")] == 1.0
    assert vector_disperso("") == {}


def test_bm25_ordena_por_relevancia_y_da_cero_sin_coincidencias() -> None:
    textos = ["contrato de obra civil", "desarrollo de software y soporte", "otra cosa distinta"]
    puntos = puntuar_bm25("soporte de software", textos)
    assert puntos[1] > puntos[0] > 0
    assert puntos[2] == 0.0


def test_bm25_sin_textos_o_sin_terminos_no_puntua() -> None:
    assert puntuar_bm25("software", []) == []
    assert puntuar_bm25("", ["algo"]) == [0.0]
    assert puntuar_bm25("algo", [""]) == [0.0]


def test_bm25_prefiere_el_texto_mas_corto_a_igual_frecuencia() -> None:
    puntos = puntuar_bm25("software", ["software", "software " + "relleno " * 30])
    assert puntos[0] > puntos[1]


def test_una_pagina_que_empieza_y_acaba_en_fila_de_tabla_no_deja_grupos_vacios() -> None:
    hijos = _trocear(_bloque(1, 0, "a | b", TipoBloque.fila_tabla), _bloque(1, 1, "c | d", TipoBloque.fila_tabla))
    assert [h.texto for h in hijos] == ["a | b", "c | d"]


def test_la_causa_de_documento_retirado_depende_de_la_etapa() -> None:
    from secopilot.dominio.bloques import ResultadoLectura, ResumenLectura
    from secopilot.dominio.fragmentos import ResultadoIndexacion
    from secopilot.dominio.resultados import causa_documento_retirado

    lectura = ResultadoLectura(TipoPropietario.empresa, EMPRESA, EMPRESA, DOC, ResumenLectura(1, ()), ())
    indexacion = ResultadoIndexacion(TipoPropietario.empresa, EMPRESA, EMPRESA, DOC, 0)
    assert causa_documento_retirado(lectura) == "lectura:documento_retirado"
    assert causa_documento_retirado(indexacion) == "indexacion:documento_retirado"


def test_los_tipos_de_resultado_salen_de_la_union_y_un_tipo_desconocido_no_se_despacha() -> None:
    from secopilot.dominio.bloques import ResultadoLectura
    from secopilot.dominio.fragmentos import ResultadoIndexacion
    from secopilot.dominio.resultados import TIPOS_DE_RESULTADO, causa_documento_retirado

    assert set(TIPOS_DE_RESULTADO) == {ResultadoLectura, ResultadoIndexacion}
    with pytest.raises(AssertionError):
        causa_documento_retirado(object())  # type: ignore[arg-type]


def test_el_mismo_documento_de_dos_propietarios_no_comparte_ids() -> None:
    """El id lleva el propietario: un punto nunca pisa el de otra empresa (FR-27), aunque coincida el documento."""
    otra = trocear([_bloque(1, 0, "uno")], tipo_propietario=TipoPropietario.empresa, owner_id=OwnerId(uuid4()))
    assert _trocear(_bloque(1, 0, "uno"))[0].id != otra[0].id
