"""El prompt y el esquema de la validación versionados son los que se envían (change `validar-requisitos`)."""

import json

from secopilot.ia.modelo import esquema_estricto
from secopilot.ia.validacion import PROMPT_ID, VERSION_PROMPT, SalidaValidacion, cargar_sistema, peticion_de_requisito
from tests.rutas import RAIZ

PROMPTS = RAIZ / "prompts"


def test_el_esquema_versionado_es_el_del_modelo_de_salida() -> None:
    """Si falla, el esquema cambió: hace falta una versión nueva del prompt y volver a grabar."""
    versionado = json.loads((PROMPTS / PROMPT_ID / VERSION_PROMPT / "esquema.json").read_text(encoding="utf-8"))

    assert versionado == esquema_estricto(SalidaValidacion)


def test_la_peticion_lleva_la_propuesta_y_el_fragmento() -> None:
    peticion = peticion_de_requisito(
        cargar_sistema(PROMPTS),
        texto_literal="SINT dos",
        tipo="habilitante",
        categoria="juridica",
        pagina=4,
        fragmento_citado="SINT uno\nSINT dos",
    )

    assert (peticion.prompt_id, peticion.version_prompt) == ("validacion", "v1")
    assert peticion.mensajes[0].contenido == (
        "<propuesta>\ntexto_literal: SINT dos\ntipo: habilitante\ncategoria: juridica\npagina: 4\n</propuesta>\n"
        "<fragmento>\nSINT uno\nSINT dos\n</fragmento>"
    )
