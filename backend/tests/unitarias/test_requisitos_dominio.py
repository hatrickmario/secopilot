"""Verificación de la cita, huella y descarte de las propuestas de requisito (change `extraer-requisitos`)."""

import hashlib
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.requisitos import (
    CategoriaRequisito,
    CausaDescarte,
    Requisito,
    TipoRequisito,
    bloque_de_cita,
    fragmento_de_cita,
    huella_requisito,
    normalizar,
    verificar_propuesta,
)

DOCUMENTO = UUID("00000000-0000-4000-8000-0000000000d1")


def _bloques(*textos: str) -> list[Bloque]:
    return [Bloque(uuid4(), DOCUMENTO, 1, i, TipoBloque.texto, t, (0, 0, 1, 1), "p. 1") for i, t in enumerate(textos)]


def _verificar(bloques: list[Bloque], **cambios: Any) -> Requisito | CausaDescarte:
    datos: dict[str, Any] = {
        "texto_literal": "El proponente debe aportar el RUT.",
        "pagina": 1,
        "tipo": "documento_obligatorio",
        "categoria": "documental",
    }
    return verificar_propuesta(uuid4(), DOCUMENTO, bloques=bloques, **{**datos, **cambios})


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("  El   Proponente\n\tDEBE ", "el proponente debe"),
        ("Liquidez | ≥ 1,5 |  | 2025", "liquidez ≥ 1,5 2025"),
        ("\ufb01rma\u00a0digital", "firma digital"),  # NFKC: ligadura y espacio duro
        ("certificación.", "certificación."),  # ni tildes ni puntuación se tocan
        ("a|b", "a|b"),  # solo el separador de celdas, con sus espacios
    ],
)
def test_normalizar(texto: str, esperado: str) -> None:
    assert normalizar(texto) == esperado


def test_la_cita_que_cruza_bloques_se_localiza_en_el_que_empieza() -> None:
    bloques = _bloques("SINT titulo", "   ", "El proponente debe", "aportar el RUT. Fin")

    assert bloque_de_cita("SINT", bloques) == bloques[0].id
    assert bloque_de_cita("proponente debe aportar el rut.", bloques) == bloques[2].id
    assert bloque_de_cita("aportar", bloques) == bloques[3].id
    assert bloque_de_cita("Fin", bloques) == bloques[3].id


def test_una_cita_ausente_o_vacia_no_se_localiza() -> None:
    bloques = _bloques("El proponente debe aportar el RUT.")

    assert bloque_de_cita("El proponente debe aportar el RUP.", bloques) is None
    assert bloque_de_cita(" \n ", bloques) is None
    larga = "SINT El proponente debe aportar el registro mercantil vigente expedido por la camara de comercio."
    assert bloque_de_cita(larga, _bloques(larga)) is not None
    assert bloque_de_cita(larga.replace("comercio", "industria"), _bloques(larga)) is None
    assert bloque_de_cita("El proponente", []) is None


def test_una_propuesta_valida_da_el_requisito_con_su_huella() -> None:
    bloques = _bloques("SINT titulo", "El proponente debe", "aportar el RUT.")

    requisito = _verificar(bloques)

    assert isinstance(requisito, Requisito)
    assert (requisito.tipo, requisito.categoria) == (
        TipoRequisito.documento_obligatorio,
        CategoriaRequisito.documental,
    )
    assert requisito.bloque_id == bloques[1].id
    assert requisito.estado_revision is None
    assert requisito.fragmento_citado == "SINT titulo\nEl proponente debe\naportar el RUT."
    esperado = f"{DOCUMENTO}|1|el proponente debe aportar el rut."
    assert requisito.huella == hashlib.sha256(esperado.encode()).hexdigest()


def test_la_huella_no_cambia_con_mayusculas_ni_espacios_y_si_con_la_pagina() -> None:
    assert huella_requisito(DOCUMENTO, 1, "El RUT") == huella_requisito(DOCUMENTO, 1, "el\n rut")
    assert huella_requisito(DOCUMENTO, 1, "El RUT") != huella_requisito(DOCUMENTO, 2, "El RUT")


@pytest.mark.parametrize(
    ("cambios", "causa"),
    [
        ({"tipo": "obligatorio"}, CausaDescarte.tipo_desconocido),
        ({"tipo": ""}, CausaDescarte.tipo_desconocido),
        ({"categoria": ""}, CausaDescarte.categoria_desconocida),
        ({"categoria": "legal"}, CausaDescarte.categoria_desconocida),
        ({"texto_literal": "El proponente debe aportar el RUP."}, CausaDescarte.cita_no_verificada),
    ],
)
def test_una_propuesta_invalida_se_descarta_con_su_causa(cambios: dict[str, str], causa: CausaDescarte) -> None:
    assert _verificar(_bloques("El proponente debe aportar el RUT."), **cambios) is causa


@pytest.mark.parametrize(("posicion", "esperado"), [(0, "a\nb"), (1, "a\nb\nc"), (3, "c\nd")])
def test_el_fragmento_son_el_bloque_y_sus_vecinos_que_existan(posicion: int, esperado: str) -> None:
    bloques = _bloques("a", "b", "c", "d")

    assert fragmento_de_cita(bloques[posicion].id, bloques) == esperado


def test_las_celdas_vacias_de_una_fila_de_tabla_no_cambian_el_texto_normalizado() -> None:
    assert normalizar("SINT A |  |  | B") == normalizar("SINT A | | | B") == normalizar("SINT A B") == "sint a b"


def test_una_cita_de_tabla_con_los_espacios_juntados_se_verifica() -> None:
    bloques = _bloques("SINT Capital |  |  | mayor a 1,5")

    assert isinstance(_verificar(bloques, texto_literal="SINT Capital | | | mayor a 1,5"), Requisito)
    assert isinstance(_verificar(bloques, texto_literal="SINT Capital mayor a 1,5"), Requisito)
    assert bloque_de_cita("| |", bloques) is None  # solo barras no es una cita


def _fila(n: int, texto: str, pares: str | None, tipo: TipoBloque = TipoBloque.fila_tabla) -> Bloque:
    return Bloque(uuid4(), DOCUMENTO, 1, n, tipo, texto, (0, 0, 1, 1), f"p. 1, tabla 1, fila {n}", None, pares)


def _tabla() -> list[Bloque]:
    return [
        _fila(1, "Liquidez | SINT activo | 1,5", "Indicador: Liquidez | Formula: SINT activo | Valor: 1,5"),
        _fila(2, "Deuda | SINT pasivo | 0,7", "Indicador: Deuda | Formula: SINT pasivo | Valor: 0,7"),
        _fila(3, "Cobertura | SINT utilidad | 1,5", "Indicador: Cobertura | Formula: SINT utilidad | Valor: 1,5"),
    ]


def _citado(cita: str, bloques: list[Bloque]) -> tuple[str, str] | None:
    """El literal guardado y el localizador, o `None` si la propuesta se descarta."""
    resultado = _verificar(bloques, texto_literal=cita)
    if isinstance(resultado, CausaDescarte):
        assert resultado is CausaDescarte.cita_no_verificada
        return None
    return resultado.texto_literal, resultado.localizador


def _huella(cita: str, bloques: list[Bloque]) -> str:
    resultado = _verificar(bloques, texto_literal=cita)
    assert isinstance(resultado, Requisito)
    return resultado.huella


def _filas(*filas: tuple[str, str]) -> list[Bloque]:
    return [_fila(n, texto, pares) for n, (texto, pares) in enumerate(filas, start=1)]


@pytest.mark.parametrize(
    ("cita", "literal", "fila"),
    [
        # Aparece en `texto`: se guarda tal como llega, aunque sea parcial y en otras mayúsculas.
        ("sint PASIVO 0,7", "sint PASIVO 0,7", 2),
        ("SINT pas", "SINT pas", 2),
        # Un par, varios o la fila entera: se guarda la fila. El valor `1,5` se repite en la fila 1.
        ("Formula: SINT pasivo", "Deuda | SINT pasivo | 0,7", 2),
        ("formula:  sint PASIVO | valor: 0,7", "Deuda | SINT pasivo | 0,7", 2),
        ("Indicador: Cobertura | Formula: SINT utilidad | Valor: 1,5", "Cobertura | SINT utilidad | 1,5", 3),
        # Varias filas seguidas.
        ("Valor: 1,5 | Indicador: Deuda", "Liquidez | SINT activo | 1,5 | Deuda | SINT pasivo | 0,7", 1),
        (
            "Valor: 0,7 Indicador: Cobertura | Formula: SINT utilidad",
            "Deuda | SINT pasivo | 0,7 | Cobertura | SINT utilidad | 1,5",
            2,
        ),
    ],
)
def test_la_cita_con_pares_guarda_las_filas_enteras(cita: str, literal: str, fila: int) -> None:
    assert _citado(cita, _tabla()) == (literal, f"p. 1, tabla 1, fila {fila}")


@pytest.mark.parametrize(
    "cita",
    [
        "Formula:",  # solo un encabezado
        "Indicador: Deuda | Formula:",  # acaba en un encabezado
        "Valor: SINT pasivo",  # el encabezado no es el de la celda
        "Formulas: SINT pasivo",  # encabezado alterado
        "mula: SINT pasivo",  # empieza a mitad de un par
        "Formula: SINT pas",  # acaba a mitad de un par
        "Formula: SINT pasivo | Indicador: Deuda",  # pares en otro orden
        "Indicador: Liquidez | Valor: 1,5",  # pares que no son seguidos
    ],
)
def test_la_cita_que_no_son_pares_completos_y_seguidos_se_descarta(cita: str) -> None:
    assert _citado(cita, _tabla()) is None


def test_el_mismo_valor_bajo_otro_encabezado_no_confunde_la_fila() -> None:
    bloques = _filas(("SINT a | 5", "Nombre: SINT a | Minimo: 5"), ("SINT b | 5", "Nombre: SINT b | Maximo: 5"))

    assert _citado("Maximo: 5", bloques) == ("SINT b | 5", bloques[1].localizador)


def test_un_valor_no_se_toma_del_principio_de_otro() -> None:
    bloques = _filas(("SINT a | 10", "Nombre: SINT a | Valor: 10"), ("SINT b | 1", "Nombre: SINT b | Valor: 1"))

    assert _citado("Valor: 1", bloques) == ("SINT b | 1", bloques[1].localizador)
    assert _citado("Valor: 1", bloques[:1]) is None


def test_un_par_en_filas_distintas_es_ambiguo_y_en_filas_iguales_vale_la_primera() -> None:
    distintas = _filas(("SINT a | 5", "Nombre: SINT a | Valor: 5"), ("SINT b | 5", "Nombre: SINT b | Valor: 5"))
    iguales = _filas(("SINT a | 5", "Nombre: SINT a | Valor: 5"), ("SINT a | 5", "Nombre: SINT a | Valor: 5"))

    assert _citado("Valor: 5", distintas) is None
    assert _citado("Valor: 5", iguales) == ("SINT a | 5", iguales[0].localizador)


def test_dos_pares_de_una_fila_con_el_mismo_valor_son_dos_requisitos() -> None:
    bloques = _filas(("5 | 5", "Minimo: 5 | Maximo: 5"))

    assert _huella("Minimo: 5", bloques) != _huella("Maximo: 5", bloques)
    assert _huella("Minimo: 5", bloques) != huella_requisito(DOCUMENTO, 1, "5 | 5")
    assert _huella("minimo:  5", bloques) == _huella("Minimo: 5", bloques)


def test_la_fila_entera_tiene_la_misma_huella_en_pares_que_literal() -> None:
    bloques = _tabla()

    en_pares = _huella("Indicador: Deuda | Formula: SINT pasivo | Valor: 0,7", bloques)

    assert en_pares == _huella("Deuda | SINT pasivo | 0,7", bloques)
    assert en_pares == huella_requisito(DOCUMENTO, 1, "Deuda | SINT pasivo | 0,7")


def test_el_fragmento_citado_es_el_de_la_primera_fila_citada() -> None:
    bloques = _tabla()

    requisito = _verificar(bloques, texto_literal="Valor: 0,7 | Indicador: Cobertura")

    assert isinstance(requisito, Requisito)
    assert requisito.bloque_id == bloques[1].id
    assert requisito.fragmento_citado == "\n".join(b.texto for b in bloques)


@pytest.mark.parametrize(
    "intruso",
    [
        _fila(9, "SINT parrafo", None, TipoBloque.texto),
        _fila(9, "SINT sin encabezado", None),
        _fila(9, "SINT titulo de tabla", None, TipoBloque.encabezado),
    ],
)
def test_los_pares_no_cruzan_texto_de_fuera_de_las_filas_con_pares(intruso: Bloque) -> None:
    primera, segunda, _ = _tabla()

    assert _citado("Valor: 1,5 | Indicador: Deuda", [primera, intruso, segunda]) is None
    assert _citado(f"{intruso.texto} | Indicador: Liquidez", [intruso, primera]) is None
    assert _citado("Indicador: Deuda", [intruso, segunda]) == (segunda.texto, segunda.localizador)


def test_ni_un_bloque_en_blanco_ni_una_fila_sin_pares_con_texto_separan_las_filas() -> None:
    primera, segunda, _ = _tabla()
    blanco = _fila(9, "  ", None, TipoBloque.texto)
    sin_nada = _fila(8, "SINT x", "|")

    assert _citado("Valor: 1,5 | Indicador: Deuda", [primera, blanco, sin_nada, segunda]) == (
        f"{primera.texto} | {segunda.texto}",
        primera.localizador,
    )


def test_una_celda_vacia_no_tiene_par_y_un_valor_o_encabezado_puede_llevar_dos_puntos() -> None:
    bloques = _filas((" | 10: 30 |  | SINT sobre", "Hora: inicio: 10: 30 | Sobre: SINT sobre"))

    assert _citado("Hora: inicio: 10: 30", bloques) == (bloques[0].texto, bloques[0].localizador)
    assert _huella("Hora: inicio: 10: 30 | Sobre: SINT sobre", bloques) == huella_requisito(
        DOCUMENTO, 1, bloques[0].texto
    )
    assert _citado("inicio:", bloques) is None


def test_una_columna_sin_encabezado_es_un_par_con_solo_el_valor() -> None:
    bloques = _filas(("Liquidez | SINT x | 1,5", "Liquidez | Formula: SINT x | 1,5"))

    assert _citado("Liquidez | Formula: SINT x", bloques) == (bloques[0].texto, bloques[0].localizador)
    assert _citado("Formula: SINT x | 1,5", bloques) == (bloques[0].texto, bloques[0].localizador)


def test_un_valor_con_el_separador_da_varios_trozos() -> None:
    bloques = _filas(("SINT a | b | 2", "Nombre: SINT a | b | Valor: 2"))

    assert _citado("Nombre: SINT a", bloques) == (bloques[0].texto, bloques[0].localizador)


def test_la_cita_repetida_en_miles_de_filas_iguales_vale_la_primera() -> None:
    bloques = _filas(*[("SINT a | 5", "Nombre: SINT a | Valor: 5")] * 3000)

    assert _citado("Valor: 5", bloques) == ("SINT a | 5", bloques[0].localizador)
    dos_filas = " | ".join(["Nombre: SINT a | Valor: 5"] * 2)
    assert _citado(dos_filas, bloques) == ("SINT a | 5 | SINT a | 5", bloques[0].localizador)


def test_la_fila_cubierta_entera_gana_a_la_que_contiene_los_mismos_pares() -> None:
    bloques = _filas(
        ("A | Poliza | 10", "Grupo: A | Requisito: Poliza | Valor: 10"),
        (" | Poliza | 10", "Requisito: Poliza | Valor: 10"),
    )

    assert _citado("Requisito: Poliza | Valor: 10", bloques) == (bloques[1].texto, bloques[1].localizador)


def test_el_mismo_valor_en_columnas_distintas_es_ambiguo_aunque_el_texto_normalizado_coincida() -> None:
    bloques = _filas(
        ("SINT liquidez | 5 | ", "Indicador: SINT liquidez | Minimo: 5"),
        ("SINT liquidez |  | 5", "Indicador: SINT liquidez | Maximo: 5"),
    )

    assert _citado("Indicador: SINT liquidez", bloques) is None
    assert _citado("Maximo: 5", bloques) == ("SINT liquidez |  | 5", bloques[1].localizador)


def test_las_filas_que_solo_difieren_en_mayusculas_no_son_ambiguas() -> None:
    bloques = _filas(
        ("Liquidez | 1,5", "Indicador: Liquidez | Valor: 1,5"),
        ("LIQUIDEZ | 1,5", "Indicador: LIQUIDEZ | Valor: 1,5"),
    )

    assert _citado("Valor: 1,5", bloques) == ("Liquidez | 1,5", bloques[0].localizador)


def test_la_cita_se_busca_en_el_texto_antes_que_en_los_pares() -> None:
    bloques = _filas(("Liquidez | SINT x", "Liquidez | Formula: SINT x"))

    assert _citado("Liquidez", bloques) == ("Liquidez", bloques[0].localizador)
    assert _huella("Liquidez", bloques) == huella_requisito(DOCUMENTO, 1, "Liquidez")


def test_la_huella_de_varias_filas_enteras_es_la_de_sus_literales_unidos() -> None:
    primera, segunda, _ = bloques = _tabla()
    unidas = huella_requisito(DOCUMENTO, 1, f"{primera.texto} | {segunda.texto}")
    pares_de_la_primera = "Indicador: Liquidez | Formula: SINT activo | Valor: 1,5"

    enteras = f"{pares_de_la_primera} | Indicador: Deuda | Formula: SINT pasivo | Valor: 0,7"

    assert _huella(enteras, bloques) == unidas
    assert _huella(f"{pares_de_la_primera} | Indicador: Deuda", bloques) != unidas


@pytest.mark.parametrize(
    "nombres_y_valores",
    [
        [("A", 5), ("B", 1), ("A", 5), ("B", 2)],  # cambia la última fila citada
        [("A", 5), ("B", 1), ("C", 5), ("B", 1)],  # cambia la primera
    ],
)
def test_una_cita_de_varias_filas_con_distinto_texto_es_ambigua(nombres_y_valores: list[tuple[str, int]]) -> None:
    bloques = _filas(*[(f"{n} | {v}", f"Nombre: {n} | Valor: {v}") for n, v in nombres_y_valores])

    assert _citado("Valor: 5 | Nombre: B", bloques) is None
