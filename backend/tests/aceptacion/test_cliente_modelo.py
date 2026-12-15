"""Aceptación del cliente del modelo (EBI-116, change `cliente-modelo`).

Sin `@pytest.mark.fr`: es infraestructura y no corresponde a ningún FR del PRD (tasks.md §2 del change).
Caja negra sobre la interfaz pública de `secopilot.ia.modelo` (design.md, `## Public interface` y la lectura en
frío de la DoR). Todos los datos son sintéticos (`SINT-`) y las grabaciones viven en `tmp_path`.
"""

import importlib
import json
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from tests.rutas import BACKEND

PROMPT_ID = "SINT-prompt"
VERSION_PROMPT = "SINT-v1"
MODELO = "claude-haiku-5-5"


class EsquemaSint(BaseModel):
    """Esquema de ejemplo de la petición."""

    veredicto: str
    puntaje: int


VALIDA = json.dumps({"veredicto": "SINT-ok", "puntaje": 3})
NO_JSON = "SINT esto no es JSON {"
JSON_SIN_ESQUEMA = json.dumps({"veredicto": "SINT-ok"})


def _modelo() -> Any:
    """Importa el módulo dentro de la prueba: su ausencia es un fallo y no un error de colección."""
    try:
        return importlib.import_module("secopilot.ia.modelo")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.ia.modelo`: {error}")


def _peticion(texto: str = "SINT-pregunta") -> Any:
    return (
        _modelo()
        .PeticionModelo(
            modelo=MODELO,
            prompt_id=PROMPT_ID,
            version_prompt=VERSION_PROMPT,
            sistema="SINT-sistema",
            mensajes=[],
            esquema=EsquemaSint,
            parametros={"max_tokens": 256, "temperature": 0.0},
        )
        .model_copy(update={"sistema": f"SINT-sistema {texto}"})
    )


def _validado(crudo: Any, *, concurrencia_max: int = 4, precios: Path | None = None, tmp: Path | None = None) -> Any:
    if precios is None:
        assert tmp is not None
        precios = tmp / "precios.yaml"
        precios.write_text(
            "fecha: '2026-12-15'\nmoneda: USD\nmodelos:\n"
            f"  {MODELO}:\n    entrada_mtok: null\n    salida_mtok: null\n"
            "    cache_lectura_mtok: null\n    cache_creacion_mtok: null\n",
            encoding="utf-8",
        )
    return _modelo().ClienteValidado(crudo, concurrencia_max=concurrencia_max, precios=precios)


def _simulado(respuestas: list[str | dict[str, Any]], **kw: Any) -> Any:
    return _modelo().ClienteSimulado(respuestas, **kw)


@pytest.mark.scenario("cliente-modelo:json-invalido-persistente")
def test_json_invalido_persistente(tmp_path: Path) -> None:
    cliente = _validado(_simulado([NO_JSON, NO_JSON]), tmp=tmp_path)

    with pytest.raises(_modelo().FalloModelo) as info:
        cliente.completar_json(_peticion())

    assert info.value.causa == "json_invalido"
    assert info.value.reintentos == 1
    assert info.value.prompt_id == PROMPT_ID


@pytest.mark.scenario("cliente-modelo:json-invalido-una-vez")
def test_json_invalido_una_vez(tmp_path: Path) -> None:
    cliente = _validado(_simulado([NO_JSON, VALIDA]), tmp=tmp_path)

    respuesta = cliente.completar_json(_peticion())

    assert respuesta.datos == {"veredicto": "SINT-ok", "puntaje": 3}
    assert respuesta.reintentos == 1


@pytest.mark.scenario("cliente-modelo:esquema-incumplido")
def test_esquema_incumplido(tmp_path: Path) -> None:
    cliente = _validado(_simulado([JSON_SIN_ESQUEMA, JSON_SIN_ESQUEMA]), tmp=tmp_path)
    recibido: list[Any] = []

    with pytest.raises(_modelo().FalloModelo) as info:
        recibido.append(cliente.completar_json(_peticion()))

    assert info.value.causa == "esquema_incumplido"
    assert recibido == []


@pytest.mark.scenario("cliente-modelo:grabacion-faltante")
def test_grabacion_faltante(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    intentos: list[object] = []

    def _sin_red(*args: object, **kwargs: object) -> None:
        intentos.append(args)
        raise AssertionError("el reproductor abrió una conexión")

    monkeypatch.setattr(socket.socket, "connect", _sin_red)
    monkeypatch.setattr(socket, "create_connection", _sin_red)
    modelo = _modelo()
    peticion = _peticion()
    cliente = _validado(modelo.ClienteReproductor(tmp_path / "grabaciones"), tmp=tmp_path)

    with pytest.raises(modelo.FalloModelo) as info:
        cliente.completar_json(peticion)

    assert info.value.causa == "grabacion_faltante"
    assert info.value.prompt_id == PROMPT_ID
    assert info.value.huella == modelo.huella_peticion(peticion)
    assert intentos == []


def _escribir_grabacion(directorio: Path, peticion: Any, respuestas: list[str]) -> Path:
    modelo = _modelo()
    ruta = directorio / PROMPT_ID / f"{modelo.huella_peticion(peticion)}.json"
    ruta.parent.mkdir(parents=True)
    crudas = [
        {
            "texto": texto,
            "modelo": MODELO,
            "tokens_entrada": 11,
            "tokens_salida": 7,
            "tokens_cache_lectura": 0,
            "tokens_cache_creacion": 0,
            "duracion_s": 0.5,
            "reintentos_http": 0,
        }
        for texto in respuestas
    ]
    contenido = {
        "peticion": {"prompt_id": PROMPT_ID},
        "respuestas": crudas,
        "fecha": "2026-12-15T00:00:00+00:00",
        "version_sdk": "SINT-sdk",
    }
    ruta.write_text(json.dumps(contenido), encoding="utf-8")
    return ruta


@pytest.mark.scenario("cliente-modelo:grabacion-existente")
def test_grabacion_existente(tmp_path: Path) -> None:
    peticion = _peticion()
    directorio = tmp_path / "grabaciones"
    _escribir_grabacion(directorio, peticion, [VALIDA])
    cliente = _validado(_modelo().ClienteReproductor(directorio), tmp=tmp_path)

    respuesta = cliente.completar_json(peticion)

    assert respuesta.datos == {"veredicto": "SINT-ok", "puntaje": 3}
    assert respuesta.tokens_entrada == 11
    assert respuesta.tokens_salida == 7


@pytest.mark.scenario("cliente-modelo:grabacion-existente")
def test_grabacion_existente_con_reintento_por_json_invalido(tmp_path: Path) -> None:
    peticion = _peticion()
    directorio = tmp_path / "grabaciones"
    _escribir_grabacion(directorio, peticion, [NO_JSON, VALIDA])
    cliente = _validado(_modelo().ClienteReproductor(directorio), tmp=tmp_path)

    respuesta = cliente.completar_json(peticion)

    assert respuesta.datos == {"veredicto": "SINT-ok", "puntaje": 3}
    assert respuesta.reintentos == 1


PROHIBIDO = ("sk-ant-", "x-api-key", "authorization")


def _con_secretos(directorio: Path) -> list[str]:
    hallazgos = []
    for archivo in directorio.rglob("*.json"):
        texto = archivo.read_text(encoding="utf-8").lower()
        hallazgos += [f"{archivo.name}: {marca}" for marca in PROHIBIDO if marca in texto]
    return hallazgos


@pytest.mark.scenario("cliente-modelo:grabaciones-sin-secretos")
def test_grabaciones_del_repositorio_sin_secretos() -> None:
    assert _con_secretos(BACKEND / "tests" / "grabaciones") == []


@pytest.mark.scenario("cliente-modelo:grabaciones-sin-secretos")
def test_grabador_no_escribe_cabeceras_ni_claves(tmp_path: Path) -> None:
    modelo = _modelo()
    directorio = tmp_path / "grabaciones"
    cliente = _validado(modelo.ClienteGrabador(_simulado([VALIDA]), directorio), tmp=tmp_path)
    peticion = _peticion()

    cliente.completar_json(peticion)

    archivos = list(directorio.rglob("*.json"))
    assert [a.name for a in archivos] == [f"{modelo.huella_peticion(peticion)}.json"]
    assert _con_secretos(directorio) == []


@pytest.mark.scenario("cliente-modelo:metadatos-de-la-llamada")
def test_metadatos_de_la_llamada(tmp_path: Path) -> None:
    cliente = _validado(_simulado([VALIDA]), tmp=tmp_path)

    respuesta = cliente.completar_json(_peticion())

    assert respuesta.modelo == MODELO
    assert respuesta.version_prompt == VERSION_PROMPT
    assert respuesta.tokens_entrada == 100
    assert respuesta.tokens_salida == 50
    assert isinstance(respuesta.duracion_s, float)
    assert respuesta.duracion_s >= 0.0
    assert respuesta.reintentos == 0


@pytest.mark.scenario("cliente-modelo:limite-de-concurrencia")
def test_limite_de_concurrencia(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cuenta las llamadas en curso interceptando la espera de `ClienteSimulado(retardo_s=...)`."""
    cerrojo = threading.Lock()
    estado = {"en_curso": 0, "maximo": 0}
    dormir_real: Callable[[float], None] = time.sleep

    def _dormir(segundos: float) -> None:
        with cerrojo:
            estado["en_curso"] += 1
            estado["maximo"] = max(estado["maximo"], estado["en_curso"])
        try:
            dormir_real(segundos)
        finally:
            with cerrojo:
                estado["en_curso"] -= 1

    monkeypatch.setattr(time, "sleep", _dormir)
    llamadas = 6
    cliente = _validado(_simulado([VALIDA] * llamadas, retardo_s=0.05), concurrencia_max=2, tmp=tmp_path)
    hilos = [threading.Thread(target=cliente.completar_json, args=(_peticion(f"{i}"),)) for i in range(llamadas)]

    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=10)

    assert estado["maximo"] == 2


@pytest.mark.scenario("cliente-modelo:limite-de-concurrencia")
def test_umbral_de_concurrencia_del_repositorio() -> None:
    try:
        cargar_umbrales = importlib.import_module("secopilot.ia.umbrales").cargar_umbrales
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.ia.umbrales.cargar_umbrales`: {error}")

    assert cargar_umbrales().MODELO_CONCURRENCIA_MAX == 4
