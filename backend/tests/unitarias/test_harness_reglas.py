"""Reglas del design de `harness-precedencia` que la aceptación no fija (EBI-102, Gate 2)."""

import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest

from secopilot.harness import eval as harness_eval
from secopilot.harness.cliente import ClienteApi, ErrorHarness
from secopilot.harness.emparejamiento import Elemento, Par
from secopilot.harness.entorno import Api
from secopilot.harness.gold import Celda, ElementoDoc, GoldV1, Tramo
from secopilot.harness.informe import Medicion, Repeticion, agregar, medir
from secopilot.harness.precedencia import metricas_precedencia, recuento, resumen_celdas, resumen_precedencia
from tests.unitarias.test_harness_particion import OTRO, TEXTO, _anotado, _bloque, _documento, _requisito

# --- Qué cuenta ---------------------------------------------------------------------------------------------------


def test_una_propuesta_no_vigente_de_un_documento_anotado_no_cuenta() -> None:
    gold = GoldV1([_anotado("a.pdf")], {"a.pdf": None}, [], False)
    propuestas = [_requisito("a.pdf"), _requisito("a.pdf", OTRO, vigente=False)]
    metricas = medir(gold, [_documento("a.pdf")], propuestas, {}, {}).gold
    assert (metricas["propuestas"], metricas["precision"]) == (1, 1.0)


@pytest.mark.parametrize("otro", ["anexo.pdf", "def2.pdf"], ids=["otro-documento", "otro-definitivo-del-rol"])
def test_la_precedencia_solo_acierta_desde_el_definitivo_anotado(otro: str) -> None:
    documentos = [
        _documento("def.pdf", version="definitivo"),
        _documento("pro.pdf", version="proyecto"),
        _documento("def2.pdf", version="definitivo"),
        _documento("anexo.pdf", "anexo_tecnico", "definitivo"),
    ]
    metrica = metricas_precedencia([_anotado("def.pdf")], documentos, [_requisito(otro)])
    assert (metrica["numerador"], metrica["denominador"]) == (0, 1)


@pytest.mark.parametrize(("propuesta", "acierta"), [("abcde", 1), ("abcd", 0)], ids=["solape-0.5", "solape-0.4"])
def test_umbral_de_solape_de_la_precedencia(propuesta: str, acierta: int) -> None:
    documentos = [_documento("def.pdf", version="definitivo"), _documento("pro.pdf", version="proyecto")]
    anotados = [_anotado("def.pdf", "abcdefghij")]
    metrica = metricas_precedencia(anotados, documentos, [_requisito("def.pdf", propuesta)])
    assert metrica["numerador"] == acierta


# --- Tramos y muestreo -------------------------------------------------------------------------------------------


def test_fuera_del_tramo_no_se_miden_anotados_precedencia_ni_celdas() -> None:
    anotados = [_anotado("def.pdf", pagina=pagina) for pagina in (1, 2, 4)]
    celdas = [Celda("def.pdf", pagina, "uno", "Minimo", "5") for pagina in (1, 2, 4)]
    gold = GoldV1(anotados, {"def.pdf": Tramo(2, 3)}, celdas, False)
    definitivo = _documento("def.pdf", version="definitivo").model_copy(update={"paginas_requieren_ocr": [1, 2, 4]})
    documentos = [definitivo, _documento("pro.pdf", version="proyecto")]
    bloques = {"def.pdf": [_bloque("uno", "Minimo: 5", pagina=pagina) for pagina in (1, 2, 4)]}
    metricas = medir(gold, documentos, [], {}, bloques).gold
    assert metricas["anotados"] == 1
    assert metricas["precedencia"]["denominador"] == 1
    assert (metricas["celdas"]["correctas"], metricas["celdas"]["total"]) == (1, 1)


@pytest.mark.parametrize(("pagina", "medida"), [(1, False), (2, True), (3, True), (4, False)])
def test_el_tramo_incluye_sus_dos_extremos_y_nada_mas(pagina: int, medida: bool) -> None:
    assert GoldV1([], {"a.pdf": Tramo(2, 3)}, [], False).mide("a.pdf", pagina) is medida


def test_con_muestreo_una_especificacion_emparejada_si_cuenta() -> None:
    anotado = ElementoDoc("A", "a.pdf", 1, TEXTO, "especificacion_tecnica", "tecnica")
    gold = GoldV1([anotado], {"a.pdf": None}, [], True)
    propuestas = [
        _requisito("a.pdf", tipo="especificacion_tecnica"),
        _requisito("a.pdf", OTRO, tipo="especificacion_tecnica"),
    ]
    metricas = medir(gold, [_documento("a.pdf")], propuestas, {}, {}).gold
    assert (metricas["propuestas"], metricas["emparejados"]) == (1, 1)


# --- Agregado ------------------------------------------------------------------------------------------------------


def _medicion(
    totales: tuple[int, int, int],
    nativo: tuple[int, int, int],
    ocr: tuple[int, int, int],
    precedencia: tuple[int, int, int, int],
    celdas: tuple[int, int, int],
    revision: tuple[int, int, int],
    aciertos: list[tuple[bool, bool]],
) -> Medicion:
    """`aciertos`: por pareja, si la propuesta acierta el tipo y la categoría."""
    anotado = Elemento("a", 1, TEXTO, tipo="t", categoria="c")
    pares = [
        Par(Elemento("p", 1, TEXTO, tipo="t" if tipo else "x", categoria="c" if categoria else "x"), anotado, 1.0)
        for tipo, categoria in aciertos
    ]
    gold = {
        **recuento(*totales),
        "validadas": revision[0],
        "pendientes": revision[1],
        "validadas_sin_anotado": revision[2],
        "por_origen": {"nativo": recuento(*nativo), "ocr": recuento(*ocr)},
        "precedencia": resumen_precedencia(*precedencia),
        "celdas": resumen_celdas(*celdas),
    }
    return Medicion(gold, pares)


def test_el_agregado_suma_numeradores_y_denominadores_de_cada_proceso() -> None:
    uno = _medicion((10, 8, 4), (6, 5, 3), (4, 3, 1), (1, 2, 1, 3), (3, 4, 1), (5, 2, 1), [(True, True)])
    dos = _medicion(
        (30, 20, 15), (10, 9, 7), (20, 11, 8), (7, 9, 2, 4), (5, 16, 6), (11, 13, 6), [(True, False), (False, False)]
    )
    agregado = agregar([uno, dos])
    assert {clave: agregado[clave] for clave in recuento(0, 0, 0)} == recuento(40, 28, 19)
    assert agregado["por_origen"] == {"nativo": recuento(16, 14, 10), "ocr": recuento(24, 14, 9)}
    assert agregado["precedencia"] == resumen_precedencia(8, 11, 3, 7)
    assert agregado["celdas"] == resumen_celdas(8, 20, 7)
    assert (agregado["validadas"], agregado["pendientes"], agregado["validadas_sin_anotado"]) == (16, 15, 7)
    assert agregado["exactitud_tipo"] == pytest.approx(2 / 3)
    assert agregado["exactitud_categoria"] == pytest.approx(1 / 3)


# --- Esperas -------------------------------------------------------------------------------------------------------


class _Cliente:
    """Doble de `ClienteApi`: en cada paso, si la ejecución tiene `fin` y el estado de cada documento."""

    def __init__(self, pasos: list[tuple[bool, list[str]]]) -> None:
        self.pasos = pasos
        self.paso = 0

    def avanzar(self) -> None:
        self.paso += 1

    def licitacion(self, _: UUID) -> Any:
        return type("Licitacion", (), {"ultima_ejecucion_id": uuid4()})

    def ejecucion(self, *_: UUID) -> Any:
        return type("Ejecucion", (), {"fin": "SINT" if self.pasos[self.paso][0] else None})

    def documentos(self, _: UUID) -> Any:
        estados = self.pasos[self.paso][1]
        return [_documento(f"{i}.pdf").model_copy(update={"estado": _estado(e)}) for i, e in enumerate(estados)]


def _estado(valor: str) -> Any:
    return type(_documento("x").estado)(valor)


@pytest.mark.parametrize(
    "pasos",
    [
        [(True, ["en_cola"]), (True, ["en_procesamiento"]), (True, ["procesado"])],
        [(True, ["procesado", "en_cola"]), (True, ["procesado", "en_procesamiento"]), (True, ["procesado"] * 2)],
        [(False, ["procesado"]), (False, ["procesado"]), (True, ["procesado"])],
    ],
    ids=["fin-antes-que-los-documentos", "fin-antes-que-los-hijos-del-zip", "fin-despues-de-los-documentos"],
)
def test_la_espera_pide_la_ejecucion_terminada_y_ningun_documento_en_curso(
    pasos: list[tuple[bool, list[str]]],
) -> None:
    cliente = _Cliente(pasos)
    api = Api(http=cast(httpx.Client, None), esperar=cliente.avanzar)
    consulta = harness_eval._todo_procesado(cast(ClienteApi, cliente), uuid4())
    documentos, ejecucion = harness_eval._esperar(api, consulta, "SINT")
    assert cliente.paso == len(pasos) - 1
    assert ejecucion.fin is not None
    assert all(d.estado.value == "procesado" for d in documentos)


# --- Informe y nombres -----------------------------------------------------------------------------------------------


def test_documentos_con_fallo_cuenta_los_que_no_quedaron_procesados() -> None:
    fallido = _documento("b.pdf").model_copy(update={"estado": _estado("extraccion_fallida")})
    ejecucion = type(
        "Ejecucion",
        (),
        {
            "etapas": [],
            "duracion_s": None,
            "tokens_entrada": 0,
            "tokens_salida": 0,
            "coste_usd": None,
            "ocr_segundos_por_pagina": None,
            "ocr_paginas_en_paralelo": None,
        },
    )
    resumen = Repeticion(1, 0, None, [], {}, cast(Any, ejecucion))
    repeticion = harness_eval._RepeticionDeProceso(resumen, [_documento("a.pdf"), fallido], [], {}, {})
    assert harness_eval._resumen_de_proceso(repeticion)["documentos_con_fallo"] == 1


def test_dos_nombres_iguales_salvo_la_forma_unicode_se_repiten() -> None:
    nombre = "garantía.pdf"
    formas = [unicodedata.normalize("NFC", nombre), unicodedata.normalize("NFD", nombre)]
    with pytest.raises(ErrorHarness, match="mismo nombre"):
        harness_eval._sin_nombres_repetidos(formas)


# --- CLI y respuestas fuera del contrato -----------------------------------------------------------------------------


def test_humo_fija_dos_repeticiones_aunque_se_pidan_cero(tmp_path: Path) -> None:
    argv = ["--humo", "--api", "http://sint", "--pliego", "p.pdf", "--repeticiones", "0", "--salida", str(tmp_path)]
    assert harness_eval._argumentos(argv).repeticiones == 2


def test_la_particion_exige_al_menos_una_repeticion(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        harness_eval._argumentos(["--conjunto", "dev", "--repeticiones", "0", "--salida", str(tmp_path)])


SECRETO = "SINT secreto del pliego"
ID = uuid4()
LLAMADAS: dict[str, Callable[[ClienteApi], object]] = {
    "ficha": lambda c: c.url_de_la_ficha("SINT"),
    "crear": lambda c: c.crear_licitacion("SINT", "u"),
    "licitacion": lambda c: c.licitacion(ID),
    "documentos": lambda c: c.documentos(ID),
    "adjuntar": lambda c: c.adjuntar(ID, "a.pdf", b"SINT"),
    "ejecucion": lambda c: c.ejecucion(ID, ID),
    "requisitos": lambda c: c.requisitos(ID),
    "bloques": lambda c: c.bloques(ID, ID),
}


@pytest.mark.parametrize("llamada", LLAMADAS)
@pytest.mark.parametrize(
    "cuerpo",
    [f'{{"elementos": [{{"texto": "{SECRETO}"}}], "total": 1, "fichas": "{SECRETO}"}}', f'["{SECRETO}"]', SECRETO],
    ids=["campos", "lista", "no-es-json"],
)
def test_una_respuesta_fuera_del_contrato_es_un_error_sin_su_texto(llamada: str, cuerpo: str) -> None:
    def responder(peticion: httpx.Request) -> httpx.Response:
        estado = 201 if peticion.method == "POST" else 200
        return httpx.Response(estado, content=cuerpo.encode())

    with (
        httpx.Client(base_url="http://sint", transport=httpx.MockTransport(responder)) as http,
        pytest.raises(ErrorHarness, match="contrato") as error,
    ):
        LLAMADAS[llamada](ClienteApi(http))
    assert SECRETO not in str(error.value)
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__
