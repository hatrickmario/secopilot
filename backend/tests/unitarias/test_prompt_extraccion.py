"""El prompt y el esquema versionados son los que se envían al modelo (change `extraer-requisitos`)."""

import json

from secopilot.ia.extraccion import PROMPT_ID, VERSION_PROMPT, SalidaExtraccion, cargar_sistema, peticion_de_pagina
from secopilot.ia.modelo import esquema_estricto, huella_peticion
from tests.rutas import RAIZ

PROMPTS = RAIZ / "prompts"


def test_el_esquema_versionado_es_el_del_modelo_de_salida() -> None:
    """Si falla, el esquema cambió: hace falta una versión nueva del prompt y volver a grabar."""
    versionado = json.loads((PROMPTS / PROMPT_ID / VERSION_PROMPT / "esquema.json").read_text(encoding="utf-8"))

    assert versionado == esquema_estricto(SalidaExtraccion)


def test_la_peticion_lleva_los_bloques_en_orden_y_la_pagina() -> None:
    peticion = peticion_de_pagina(cargar_sistema(PROMPTS), 3, ["SINT uno", "SINT dos"])

    assert (peticion.prompt_id, peticion.version_prompt) == ("extraccion", "v1")
    assert peticion.mensajes[0].contenido == "Página 3:\n<pagina>\nSINT uno\nSINT dos\n</pagina>"
    assert peticion.sistema.startswith("Extraes requisitos")
    assert peticion.parametros == {"max_tokens": 16000, "esfuerzo": "medium"}


def test_la_misma_pagina_da_la_misma_huella_de_grabacion() -> None:
    sistema = cargar_sistema(PROMPTS)

    assert huella_peticion(peticion_de_pagina(sistema, 1, ["a"])) == huella_peticion(
        peticion_de_pagina(sistema, 1, ["a"])
    )
    assert huella_peticion(peticion_de_pagina(sistema, 1, ["a"])) != huella_peticion(
        peticion_de_pagina(sistema, 2, ["a"])
    )
