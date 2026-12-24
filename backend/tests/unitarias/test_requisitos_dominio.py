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
