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
    assert resultado.huella == huella_requisito(DOCUMENTO, 1, resultado.texto_literal)
    return resultado.texto_literal, resultado.localizador


@pytest.mark.parametrize(
    ("cita", "literal", "fila"),
    [
        # Aparece en `texto`: se guarda tal como llega, aunque sea en otras mayúsculas.
        ("sint PASIVO 0,7", "sint PASIVO 0,7", 2),
        ("Formula: SINT pasivo", "SINT pasivo", 2),
        # El valor se repite en la fila 1: se localiza la fila citada.
        ("Indicador: Cobertura | Formula: SINT utilidad | Valor: 1,5", "Cobertura | SINT utilidad | 1,5", 3),
        ("formula:  sint PASIVO | valor: 0,7", "SINT pasivo | 0,7", 2),
        # Corta un par por el valor o por el encabezado: la celda entera.
        ("Formula: SINT pas", "SINT pasivo", 2),
        ("mula: SINT pasivo | Val", "SINT pasivo", 2),
        # Varias filas.
        ("Valor: 1,5 | Indicador: Deuda", "1,5 | Deuda", 1),
        ("Valor: 0,7 Indicador: Cobertura | Formula: SINT utilidad", "0,7 | Cobertura | SINT utilidad", 2),
    ],
)
def test_la_cita_con_pares_guarda_las_celdas_que_toca(cita: str, literal: str, fila: int) -> None:
    assert _citado(cita, _tabla()) == (literal, f"p. 1, tabla 1, fila {fila}")


@pytest.mark.parametrize(
    "cita",
    [
        "Formula:",  # solo un encabezado
        "Valor: SINT pasivo",  # el encabezado no es el de la celda
        "Formulas: SINT pasivo",  # encabezado alterado
        "Formula: SINT pasivo | Indicador: Deuda",  # pares en otro orden
    ],
)
def test_la_cita_con_pares_alterados_o_solo_de_encabezado_se_descarta(cita: str) -> None:
    assert _citado(cita, _tabla()) is None


def test_el_fragmento_citado_es_el_de_la_fila_del_primer_par() -> None:
    bloques = _tabla()

    requisito = _verificar(bloques, texto_literal="Indicador: Cobertura")

    assert isinstance(requisito, Requisito)
    assert requisito.bloque_id == bloques[2].id
    assert requisito.fragmento_citado == f"{bloques[1].texto}\n{bloques[2].texto}"


@pytest.mark.parametrize(
    "intruso",
    [
        _fila(9, "SINT parrafo", None, TipoBloque.texto),
        _fila(9, "SINT sin encabezado", None),
    ],
)
def test_los_pares_no_cruzan_texto_de_fuera_de_las_filas_con_pares(intruso: Bloque) -> None:
    primera, segunda, _ = _tabla()

    assert _citado("Valor: 1,5 | Indicador: Deuda", [primera, intruso, segunda]) is None
    assert _citado("SINT parrafo | Indicador: Liquidez", [intruso, primera]) is None
    assert _citado("Indicador: Deuda", [primera, intruso, segunda]) == ("Deuda", segunda.localizador)


def test_un_bloque_en_blanco_no_separa_las_filas() -> None:
    primera, segunda, _ = _tabla()
    blanco = _fila(9, "  ", None, TipoBloque.texto)

    assert _citado("Valor: 1,5 | Indicador: Deuda", [primera, blanco, segunda]) == ("1,5 | Deuda", primera.localizador)


def test_una_celda_vacia_no_tiene_par_y_un_valor_o_encabezado_puede_llevar_dos_puntos() -> None:
    bloques = [_fila(1, " | 10: 30 |  | SINT sobre", "Hora: inicio: 10: 30 | Sobre: SINT sobre")]

    assert _citado("Hora: inicio: 10: 30", bloques) == ("10: 30", bloques[0].localizador)
    assert _citado("10: 30 | Sobre: SINT", bloques) == ("10: 30 | SINT sobre", bloques[0].localizador)
    assert _citado("inicio:", bloques) is None


def test_la_primera_columna_puede_no_tener_encabezado() -> None:
    bloques = [_fila(1, "Liquidez | 1,5", "Liquidez | Valor: 1,5")]

    assert _citado("Liquidez | Valor: 1,5", bloques) == ("Liquidez | 1,5", bloques[0].localizador)


@pytest.mark.parametrize(
    ("texto", "pares", "cita"),
    [
        # El valor lleva el separador: no se sabe si son una celda o dos.
        ("SINT a | b | 2", "Nombre: SINT a | b | Valor: 2", "Nombre: SINT a"),
        # El encabezado lleva el separador.
        ("SINT a | 2", "Nombre | alias: SINT a | Valor: 2", "alias: SINT a"),
        # Una celda no casa con su par.
        ("SINT a |  | | 2", "Nombre: SINT a | Valor: 2", "Nombre: SINT a"),
    ],
)
def test_si_los_pares_no_se_alinean_con_las_celdas_se_guarda_la_fila_entera(texto: str, pares: str, cita: str) -> None:
    bloques = [_fila(1, texto, pares)]

    assert _citado(cita, bloques) == (texto, bloques[0].localizador)


def test_una_celda_que_es_solo_una_barra_no_se_cita() -> None:
    bloques = [_fila(1, "|| | SINT b", "Marca: || | Nombre: SINT b")]

    assert _citado("Marca:", bloques) is None
    assert _citado("Nombre: SINT b", bloques) == ("SINT b", bloques[0].localizador)


def test_una_primera_celda_sin_encabezado_que_es_solo_una_barra_no_deja_rastro() -> None:
    bloques = [_fila(1, "|| | SINT b", "|| | Nombre: SINT b")]

    assert _citado("Nombre: SINT b", bloques) == ("SINT b", bloques[0].localizador)
