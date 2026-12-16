"""Pruebas unitarias de `ClienteAnthropic` (EBI-116, revisión HITL-4) con un cliente del SDK falso, sin red."""

from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel, Field

from secopilot.ia.modelo import ClienteAnthropic, FalloModelo, Mensaje, PeticionModelo, esquema_estricto


class Item(BaseModel):
    nombre: str = Field(min_length=1)
    peso: float = Field(ge=0, le=1)


class Salida(BaseModel):
    items: list[Item]
    nota: str | None = None


class _Mensajes:
    def __init__(self, respuesta: SimpleNamespace) -> None:
        self.respuesta = respuesta
        self.llamadas: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append(kwargs)
        return self.respuesta


def _respuesta(stop_reason: str = "end_turn", bloques: list[SimpleNamespace] | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        content=bloques if bloques is not None else [SimpleNamespace(type="text", text='{"items": []}')],
        usage=SimpleNamespace(
            input_tokens=10, output_tokens=5, cache_read_input_tokens=None, cache_creation_input_tokens=None
        ),
        model="claude-haiku-5-5",
        stop_reason=stop_reason,
    )


def _cliente(respuesta: SimpleNamespace) -> tuple[ClienteAnthropic, _Mensajes]:
    mensajes = _Mensajes(respuesta)
    return ClienteAnthropic(timeout_s=1.0, cliente_sdk=SimpleNamespace(messages=mensajes)), mensajes


def _peticion() -> PeticionModelo:
    return PeticionModelo(
        prompt_id="SINT-p",
        version_prompt="v1",
        sistema="SINT-sistema",
        mensajes=[Mensaje(rol="user", contenido="SINT-hola")],
        esquema=Salida,
        parametros={"max_tokens": 321},
    )


def _objetos(nodo: Any) -> list[dict[str, Any]]:
    if isinstance(nodo, dict):
        propios = [nodo] if nodo.get("type") == "object" else []
        return propios + [o for valor in nodo.values() for o in _objetos(valor)]
    if isinstance(nodo, list):
        return [o for valor in nodo for o in _objetos(valor)]
    return []


def test_el_esquema_viaja_por_la_salida_estructurada_y_no_en_system() -> None:
    cliente, mensajes = _cliente(_respuesta())
    cruda = cliente.completar(_peticion())
    llamada = mensajes.llamadas[0]
    assert llamada["system"] == "SINT-sistema"
    assert llamada["output_config"] == {"format": {"type": "json_schema", "schema": esquema_estricto(Salida)}}
    assert llamada["max_tokens"] == 321
    assert llamada["messages"] == [{"role": "user", "content": "SINT-hola"}]
    assert cruda.texto == '{"items": []}'
    assert (cruda.tokens_entrada, cruda.tokens_salida, cruda.tokens_cache_lectura) == (10, 5, 0)


def test_esquema_estricto_cierra_objetos_y_quita_limites() -> None:
    esquema = esquema_estricto(Salida)
    objetos = _objetos(esquema)
    assert len(objetos) == 2
    for objeto in objetos:
        assert objeto["additionalProperties"] is False
        assert "required" in objeto
    texto = str(esquema)
    for clave in ("'minimum'", "'maximum'", "'minLength'", "'maxLength'"):
        assert clave not in texto


def test_texto_es_el_del_primer_bloque_text() -> None:
    bloques = [
        SimpleNamespace(type="thinking", thinking="..."),
        SimpleNamespace(type="text", text='{"items": []}'),
        SimpleNamespace(type="text", text="otro"),
    ]
    cliente, _ = _cliente(_respuesta(bloques=bloques))
    assert cliente.completar(_peticion()).texto == '{"items": []}'


def test_sin_bloque_text_el_texto_queda_vacio() -> None:
    cliente, _ = _cliente(_respuesta(bloques=[]))
    assert cliente.completar(_peticion()).texto == ""


@pytest.mark.parametrize(("stop_reason", "causa"), [("refusal", "rechazo"), ("max_tokens", "max_tokens")])
def test_rechazo_y_max_tokens_dan_fallo_con_su_causa(stop_reason: str, causa: str) -> None:
    cliente, mensajes = _cliente(_respuesta(stop_reason=stop_reason))
    with pytest.raises(FalloModelo) as fallo:
        cliente.completar(_peticion(), intento=0)
    assert fallo.value.causa == causa
    assert (fallo.value.tokens_entrada, fallo.value.tokens_salida) == (10, 5)
    assert len(mensajes.llamadas) == 1


class Nodo(BaseModel):
    hijos: list["Nodo"]


class Arbol(BaseModel):
    raiz: Nodo


def test_esquema_recursivo_se_rechaza() -> None:
    with pytest.raises(ValueError, match="recursivo"):
        esquema_estricto(Arbol)


def test_el_esfuerzo_solo_se_envia_si_la_peticion_lo_pide() -> None:
    cliente, mensajes = _cliente(_respuesta())
    peticion = _peticion()
    cliente.completar(peticion)
    cliente.completar(peticion.model_copy(update={"parametros": {**peticion.parametros, "esfuerzo": "medium"}}))

    sin_esfuerzo, con_esfuerzo = (x["output_config"] for x in mensajes.llamadas)
    assert "effort" not in sin_esfuerzo
    assert con_esfuerzo["effort"] == "medium"
    assert con_esfuerzo["format"] == sin_esfuerzo["format"]
