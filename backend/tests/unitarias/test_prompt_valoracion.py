"""Prompt y esquema versionados de la valoración (change `valorar-requisitos`)."""

import json

import pytest
from pydantic import ValidationError

from secopilot.ia.modelo import esquema_estricto
from secopilot.ia.valoracion import (
    PROMPT_ID,
    VERSION_PROMPT,
    SalidaValoracion,
    cargar_sistema,
    peticion_de_valoracion,
)
from tests.rutas import RAIZ

PROMPTS = RAIZ / "prompts"


def test_el_esquema_versionado_es_el_del_modelo_de_salida() -> None:
    """Si falla, el esquema cambió: hace falta una versión nueva del prompt y volver a grabar."""
    versionado = json.loads((PROMPTS / PROMPT_ID / VERSION_PROMPT / "esquema.json").read_text(encoding="utf-8"))

    assert versionado == esquema_estricto(SalidaValoracion)


def test_la_peticion_lleva_el_requisito_su_contexto_y_las_evidencias_numeradas() -> None:
    peticion = peticion_de_valoracion(
        cargar_sistema(PROMPTS),
        texto_literal="SINT exige",
        categoria="juridica",
        fragmento_citado="SINT antes\nSINT exige",
        evidencias=[(3, "SINT uno"), (1, "SINT dos")],
    )

    assert (peticion.prompt_id, peticion.version_prompt) == ("valoracion", "v1")
    assert peticion.mensajes[0].contenido == (
        "<requisito>\ntexto_literal: SINT exige\ncategoria: juridica\n</requisito>\n"
        "<proceso>\nSINT antes\nSINT exige\n</proceso>\n<evidencias>\n"
        '<evidencia id="E1" pagina="3">SINT uno</evidencia>\n<evidencia id="E2" pagina="1">SINT dos</evidencia>\n'
        "</evidencias>"
    )
    assert peticion.sistema.startswith("Valoras si los documentos")
    assert peticion.parametros == {"max_tokens": 4000, "esfuerzo": "medium"}


@pytest.mark.parametrize("confianza", [-0.1, 1.1])
def test_la_confianza_va_de_cero_a_uno(confianza: float) -> None:
    with pytest.raises(ValidationError):
        SalidaValoracion(
            estado_propuesto="cumple",
            explicacion="SINT",
            cita_requisito="SINT",
            cita_evidencia=None,
            confianza=confianza,
            subcondiciones=[],
        )
