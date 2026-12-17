"""Aceptación del harness v0 (EBI-114, change `harness-v0`, FR-26 y FR-27).

Caja negra sobre `## Public interface` y «Respuestas de la lectura en frío» de `design.md`. El emparejamiento se
prueba puro; el informe se prueba con la API en proceso (`Contenedor.en_memoria` + `TestClient`), un
`ClienteSimulado` y un gold sintético escrito en `tmp_path`. Nunca se lee `SECOPILOT_GOLD_DIR` ni `eval/gold-publico/`.

Supuestos de interfaz que fija este archivo:
- `secopilot.harness.emparejamiento`:
  - `Elemento(id, pagina, texto, orden=0, tipo=None, categoria=None)` es un `dataclass(frozen=True)`; `orden` es la
    posición en la página y desempata (gana el de menor `orden`).
  - `solape(extraido, anotado) -> float`: minúsculas, espacios y saltos normalizados, subcadena común más larga
    dividida por la longitud del anotado.
  - `emparejar(extraidos, anotados) -> Emparejamiento` con `pares: list[Par]` (`Par(extraido, anotado, solape)`),
    `sin_anotado` (propuestas sin anotado) y `sin_propuesta` (anotados sin propuesta). Umbral 0,5 inclusive y misma
    página obligatoria.
- `secopilot.harness.entorno.Api(http, esperar)`: `dataclass(frozen=True)` con un `httpx.Client` que lleva la
  cabecera CSRF y la función que el harness llama entre dos consultas de estado (en las pruebas, drena la cola).
- `secopilot.harness.eval.ejecutar(argv, *, abrir_api=None, variables=None, hoy=None) -> Path`: mismos argumentos que
  la CLI (`--proceso`, `--pliego`, `--gold`, `--tramo <desde>-<hasta>`, `--repeticiones` (2 por defecto), `--salida`,
  `--api`, `--humo`). Cada repetición llama una vez a `abrir_api()` (context manager que da un `Api`). Inicia sesión
  con `admin` y `variables["SECOPILOT_CLAVE_ADMIN"]`. Devuelve `<salida>/<fecha>-<proceso>.md` y escribe junto a él
  `<fecha>-<proceso>.json`.
- JSON del informe: `proceso`, `fecha`, `procedencia {commit, modelos, prompts, hash_prompts, parametros}`,
  `repeticiones[] {paginas, propuestas, guardados, descartados, por_estado, etapas[{etapa, duracion_s, elementos}],
  duracion_s, tokens_entrada, tokens_salida, coste_usd}`, `gold` (o `null`) `{tramo, anotados, propuestas,
  emparejados, precision, recall, exactitud_tipo, exactitud_categoria, validadas, pendientes, validadas_sin_anotado}` y
  `coincidencia` (o `null` con una repetición) `{emparejadas, coinciden, proporcion}`. `propuestas` es guardados más
  descartados del pliego completo; las métricas de gold son de la primera repetición y solo cuentan páginas del
  tramo (inclusive).
- Markdown: sin gold contiene «falta el gold» (sin distinguir mayúsculas); con una repetición dice «no medida».
- El gold usa el formato de `eval/guia-anotacion.md` §8 y el harness traduce su vocabulario al de la API: tipo
  `ponderable`→`criterio_ponderable`, `especificacion`→`especificacion_tecnica`, `documento`→`documento_obligatorio`,
  `habilitante`→`habilitante`; categoría `equipo`→`equipo_de_trabajo`, el resto igual.
"""

import importlib
import json
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN, _testclient
from tests.fabricas.pdf import (
    MENCION_NO_EXIGIDA,
    PARRAFO_SIN_OBLIGACIONES,
    REQUISITO_EXISTENCIA_S1_11,
    REQUISITO_EXPERIENCIA_S1_11,
    REQUISITO_SEMBRADO_S1_07,
    pliego_sint_s1,
)
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
HOY = date(2026, 12, 17)
COMMIT = "SINT-commit-eval"
INVENTADA = "SINT esta exigencia no aparece en ninguna pagina del pliego"
SIN_PROPUESTA_1 = "SINT requisito anotado que ninguna propuesta recoge en la primera pagina"
SIN_PROPUESTA_2 = "SINT otro requisito anotado que ninguna propuesta recoge en la segunda pagina"
SIN_PROPUESTA_3 = "SINT tercer anotado de la segunda pagina sin ninguna propuesta que lo recoja"
# Diez caracteres distintos: un extraído que comparte un prefijo de n caracteres tiene solape n/10.
ANOTADO = "0123456789"


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _elemento(id: str, pagina: int, texto: str, orden: int = 0) -> Any:
    return _importar("secopilot.harness.emparejamiento").Elemento(id=id, pagina=pagina, texto=texto, orden=orden)


def _ids(pares: Any) -> list[tuple[str, str]]:
    return [(p.extraido.id, p.anotado.id) for p in pares]


# --- Emparejamiento (puro) -------------------------------------------------------------------------------------


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:coincide")
def test_solape_se_mide_sobre_la_longitud_del_anotado() -> None:
    solape = _importar("secopilot.harness.emparejamiento").solape
    assert solape("01234567zz", ANOTADO) == pytest.approx(0.8)
    assert solape("0123zzzzzz", ANOTADO) == pytest.approx(0.4)
    assert solape("zz" + ANOTADO + "zz", ANOTADO) == pytest.approx(1.0), "un extraído más largo no baja el solape"
    assert solape("zzzzzzzzzz", ANOTADO) == pytest.approx(0.0)
    assert solape("  EL   Proponente\ndebe  aportar ", "el proponente debe aportar") == pytest.approx(1.0)


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:coincide")
def test_coincide() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    resultado = emparejar([_elemento("e1", 3, "01234567zz")], [_elemento("a1", 3, ANOTADO)])
    assert _ids(resultado.pares) == [("e1", "a1")]
    assert resultado.pares[0].solape == pytest.approx(0.8)
    assert resultado.sin_anotado == []
    assert resultado.sin_propuesta == []


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:coincide")
def test_el_umbral_de_un_medio_es_inclusivo() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    resultado = emparejar([_elemento("e1", 1, "01234zzzzz")], [_elemento("a1", 1, ANOTADO)])
    assert _ids(resultado.pares) == [("e1", "a1")]


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:otra-pagina")
def test_otra_pagina() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    extraido, anotado = _elemento("e1", 4, ANOTADO), _elemento("a1", 3, ANOTADO)
    resultado = emparejar([extraido], [anotado])
    assert resultado.pares == []
    assert [e.id for e in resultado.sin_anotado] == ["e1"]
    assert [a.id for a in resultado.sin_propuesta] == ["a1"]


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:solape-bajo")
def test_solape_bajo() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    resultado = emparejar([_elemento("e1", 2, "0123zzzzzz")], [_elemento("a1", 2, ANOTADO)])
    assert resultado.pares == []
    assert [e.id for e in resultado.sin_anotado] == ["e1"]
    assert [a.id for a in resultado.sin_propuesta] == ["a1"]


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:dos-candidatos")
def test_dos_candidatos_gana_el_de_mayor_solape() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    mejor = _elemento("mejor", 1, "01234567zz", orden=1)  # 0,8
    peor = _elemento("peor", 1, "012345zzzz", orden=0)  # 0,6, aparece antes en la página
    resultado = emparejar([peor, mejor], [_elemento("a1", 1, ANOTADO)])
    assert _ids(resultado.pares) == [("mejor", "a1")]
    assert [e.id for e in resultado.sin_anotado] == ["peor"]
    assert resultado.sin_propuesta == []


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:dos-candidatos")
def test_con_igual_solape_gana_el_que_aparece_antes_en_la_pagina() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    primero = _elemento("primero", 1, "012345zzzz", orden=2)
    segundo = _elemento("segundo", 1, "012345zzzz", orden=5)
    resultado = emparejar([segundo, primero], [_elemento("a1", 1, ANOTADO)])
    assert _ids(resultado.pares) == [("primero", "a1")]
    assert [e.id for e in resultado.sin_anotado] == ["segundo"]


@pytest.mark.fr("FR-26")
@pytest.mark.scenario("harness-v0:dos-candidatos")
def test_el_emparejamiento_es_uno_a_uno_de_mayor_a_menor_solape() -> None:
    emparejar = _importar("secopilot.harness.emparejamiento").emparejar
    # e1 supera 0,5 con a1 (0,9) y con a2 (0,6); e2 solo con a1 (0,7). De mayor a menor: e1-a1 y e2 queda suelto.
    a1 = _elemento("a1", 1, ANOTADO)
    a2 = _elemento("a2", 1, "abcdefghij")
    e1 = _elemento("e1", 1, "012345678z" + "abcdef")
    e2 = _elemento("e2", 1, "0123456zzz")
    resultado = emparejar([e2, e1], [a1, a2])
    assert _ids(resultado.pares) == [("e1", "a1")]
    assert [e.id for e in resultado.sin_anotado] == ["e2"]
    assert [a.id for a in resultado.sin_propuesta] == ["a2"]


# --- Informe (API en proceso) ----------------------------------------------------------------------------------


def _propuesta(texto: str, pagina: int, tipo: str, categoria: str) -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": pagina, "tipo": tipo, "categoria": categoria}


def _veredicto(respalda: bool) -> dict[str, Any]:
    return {"respalda": respalda, "motivo": "SINT el fragmento respalda la exigencia" if respalda else "SINT dudoso"}


VEREDICTOS = (True, False, True, True, True)


def _respuestas(
    tipo_experiencia: str, categoria_mencion: str, veredictos: tuple[bool, ...] = VEREDICTOS
) -> list[dict[str, Any]]:
    """Tres extracciones (una por página) y cinco validaciones, en el orden de aparición de las propuestas.

    Se guardan cinco propuestas (existencia, párrafo, experiencia, mención, sembrado) y se descarta una inventada.
    Por defecto solo el párrafo (página 1) queda pendiente; el sembrado (página 3) valida y cae fuera del tramo 1-2.
    """
    return [
        {
            "requisitos": [
                _propuesta(REQUISITO_EXISTENCIA_S1_11, 1, "documento_obligatorio", "financiera"),
                _propuesta(PARRAFO_SIN_OBLIGACIONES, 1, "habilitante", "documental"),
            ]
        },
        {
            "requisitos": [
                _propuesta(REQUISITO_EXPERIENCIA_S1_11, 2, tipo_experiencia, "equipo_de_trabajo"),
                _propuesta(MENCION_NO_EXIGIDA, 2, "especificacion_tecnica", categoria_mencion),
            ]
        },
        {
            "requisitos": [
                _propuesta(REQUISITO_SEMBRADO_S1_07, 3, "habilitante", "tecnica"),
                _propuesta(INVENTADA, 3, "habilitante", "tecnica"),
            ]
        },
        *[_veredicto(v) for v in veredictos],
    ]


REPETICION_A = _respuestas("especificacion_tecnica", "documental")
# Difiere de A en el tipo de la experiencia y en la categoría de la mención: de cinco emparejadas, coinciden tres.
REPETICION_B = _respuestas("habilitante", "tecnica")
# Segunda repetición de `test_con_gold`: con ella como fuente darían otras cifras (tipo de la experiencia ok, todo valida).
REPETICION_C = _respuestas("criterio_ponderable", "documental", (True, True, True, True, True))


class Entorno:
    """`abrir_api` de prueba: un contenedor en memoria nuevo por repetición, cada uno con sus respuestas simuladas."""

    def __init__(self, repeticiones: list[list[dict[str, Any]]]) -> None:
        self.pendientes = list(repeticiones)
        self.aperturas = 0

    def __call__(self) -> AbstractContextManager[Any]:
        return self._abrir()

    @contextmanager
    def _abrir(self) -> Iterator[Any]:
        self.aperturas += 1
        modelo = _importar("secopilot.ia.modelo")
        cliente = modelo.ClienteValidado(
            modelo.ClienteSimulado(self.pendientes.pop(0)),
            concurrencia_max=4,
            precios=RAIZ / "prompts" / "precios.yaml",
        )
        contenedor = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas={"lectura", "extraccion", "validacion"}, cliente_modelo=cliente
        )
        contenedor.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
        app = _importar("secopilot.api.app").crear_app(contenedor)
        http = _testclient()(app, headers=dict(CABECERA_CSRF))
        worker = _importar("secopilot.trabajos.worker")
        api = _importar("secopilot.harness.entorno").Api(http=http, esperar=lambda: worker.drenar(contenedor))
        yield api


def _gold(ruta: Path) -> Path:
    """Gold sintético de la guía §8. Tramo 1-2: cinco anotados, dos con propuesta; el de la página 3 queda fuera."""

    def fila(id: str, pagina: int, texto: str, tipo: str, categoria: str) -> dict[str, Any]:
        return {"id": id, "pagina": pagina, "texto": texto, "tipo": tipo, "categoria": categoria, "subsanable": "si"}

    requisitos = [
        fila("G01", 1, REQUISITO_EXISTENCIA_S1_11.upper(), "documento", "financiera"),
        fila("G02", 1, SIN_PROPUESTA_1, "habilitante", "financiera"),
        fila("G03", 2, REQUISITO_EXPERIENCIA_S1_11, "ponderable", "equipo"),
        fila("G04", 2, SIN_PROPUESTA_3, "especificacion", "tecnica"),
        fila("G05", 2, SIN_PROPUESTA_2, "habilitante", "tecnica"),
        fila("G06", 3, REQUISITO_SEMBRADO_S1_07, "habilitante", "tecnica"),
    ]
    ruta.write_text(json.dumps({"anotador": "acordado", "requisitos": requisitos}), encoding="utf-8")
    return ruta


def _correr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    repeticiones: list[list[dict[str, Any]]],
    *extra: str,
) -> tuple[dict[str, Any], str, Entorno, Path]:
    monkeypatch.setenv("SECOPILOT_COMMIT", COMMIT)
    pliego = tmp_path / "SINT-pliego.pdf"
    pliego.write_bytes(pliego_sint_s1())
    salida = tmp_path / "salida"
    entorno = Entorno(repeticiones)
    ejecutar = _importar("secopilot.harness.eval").ejecutar
    argv = ["--proceso", CODIGO_DEMO, "--pliego", str(pliego), "--salida", str(salida), *extra]
    informe = ejecutar(argv, abrir_api=entorno, variables={"SECOPILOT_CLAVE_ADMIN": CLAVE_ADMIN}, hoy=HOY)
    assert informe == salida / f"2026-12-17-{CODIGO_DEMO}.md", f"ruta del informe: {informe}"
    ruta_json = informe.with_suffix(".json")
    assert ruta_json.is_file(), "junto al informe Markdown debe estar el JSON"
    datos: dict[str, Any] = json.loads(ruta_json.read_text(encoding="utf-8"))
    return datos, informe.read_text(encoding="utf-8"), entorno, informe


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:con-gold")
def test_con_gold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gold = _gold(tmp_path / "gold.json")
    # La primera repetición es la fuente; la segunda daría otras cifras (tipo 2/2, 4 validadas, 0 pendientes).
    datos, markdown, entorno, _ = _correr(
        tmp_path,
        monkeypatch,
        [REPETICION_A, REPETICION_C],
        "--gold",
        str(gold),
        "--tramo",
        "1-2",
        "--repeticiones",
        "2",
    )
    assert entorno.aperturas == 2
    metricas = datos["gold"]
    assert metricas is not None, "con `--gold` el informe lleva las métricas"
    assert metricas["tramo"] == [1, 2]
    assert metricas["anotados"] == 5, "solo los anotados de las páginas 1 y 2"
    assert metricas["propuestas"] == 4, "solo las propuestas de las páginas 1 y 2"
    assert metricas["emparejados"] == 2, "existencia y experiencia; el párrafo y la mención no tienen anotado"
    assert metricas["precision"] == pytest.approx(2 / 4)
    assert metricas["recall"] == pytest.approx(2 / 5)
    # Existencia: tipo bien (documento) y categoría bien; experiencia: tipo mal (especificacion_tecnica) y categoría
    # bien (equipo).
    assert metricas["exactitud_tipo"] == pytest.approx(1 / 2)
    assert metricas["exactitud_categoria"] == pytest.approx(2 / 2)
    assert metricas["validadas"] == 3, "existencia, experiencia y mención; el sembrado valida pero está en la página 3"
    assert metricas["pendientes"] == 1, "solo el párrafo queda pendiente dentro del tramo"
    assert metricas["validadas_sin_anotado"] == 1, "la mención validó sin anotado; el párrafo sin anotado no validó"
    assert datos["coincidencia"] is not None, "con dos repeticiones se mide la coincidencia"
    assert "no medida" not in markdown.lower()
    assert "falta el gold" not in markdown.lower()


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:sin-gold")
def test_sin_gold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    datos, markdown, entorno, _ = _correr(tmp_path, monkeypatch, [REPETICION_A, REPETICION_B])
    assert entorno.aperturas == 2, "dos repeticiones por defecto, cada una en un entorno nuevo"
    assert datos["gold"] is None
    assert "falta el gold" in markdown.lower()
    assert len(datos["repeticiones"]) == 2
    for repeticion in datos["repeticiones"]:
        assert repeticion["por_estado"] == {"validado_automaticamente": 4, "pendiente_revision": 1}
        assert repeticion["guardados"] == 5
    coincidencia = datos["coincidencia"]
    assert coincidencia is not None, "con dos repeticiones se mide la coincidencia"
    assert coincidencia["proporcion"] == pytest.approx(0.6)


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:procedencia-y-registro")
def test_procedencia_y_registro(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    datos, markdown, _, _ = _correr(tmp_path, monkeypatch, [REPETICION_A, REPETICION_B])
    assert datos["proceso"] == CODIGO_DEMO
    assert datos["fecha"] == "2026-12-17"
    procedencia = datos["procedencia"]
    assert procedencia["commit"] == COMMIT
    assert procedencia["modelos"]
    assert all(isinstance(m, str) and m for m in procedencia["modelos"])
    assert procedencia["prompts"]
    assert all(procedencia["prompts"].values()), "versión de cada prompt usado"
    assert procedencia["hash_prompts"]
    assert "hash_umbrales" in procedencia["parametros"], "los parámetros son los del registro de la ejecución"
    assert COMMIT in markdown
    for repeticion in datos["repeticiones"]:
        assert repeticion["paginas"] == 3
        assert repeticion["guardados"] == 5
        assert repeticion["descartados"] == 1
        assert repeticion["propuestas"] == 6, "guardados más descartados del pliego completo"
        etapas = {e["etapa"]: e for e in repeticion["etapas"]}
        assert {"lectura", "extraccion", "validacion"} <= set(etapas), sorted(etapas)
        assert etapas["extraccion"]["elementos"] == 1, "un trabajo de extracción por documento (cola.py)"
        assert etapas["validacion"]["elementos"] == 5, "una validación por requisito guardado"
        assert all(isinstance(e["duracion_s"], float) and e["duracion_s"] >= 0 for e in repeticion["etapas"])
        assert repeticion["duracion_s"] is not None
        assert repeticion["tokens_entrada"] > 0
        assert repeticion["tokens_salida"] > 0


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:coincidencia-entre-ejecuciones")
def test_coincidencia_entre_ejecuciones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    datos, markdown, _, _ = _correr(tmp_path, monkeypatch, [REPETICION_A, REPETICION_B])
    coincidencia = datos["coincidencia"]
    assert coincidencia is not None
    assert coincidencia["emparejadas"] == 5, "las cinco propuestas guardadas se emparejan entre repeticiones"
    assert coincidencia["coinciden"] == 3, "difieren el tipo de la experiencia y la categoría de la mención"
    assert coincidencia["proporcion"] == pytest.approx(3 / 5)
    assert "no medida" not in markdown.lower()


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:coincidencia-entre-ejecuciones")
def test_misma_grabacion_coincide_del_todo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    datos, _, _, _ = _correr(tmp_path, monkeypatch, [REPETICION_A, REPETICION_A])
    coincidencia = datos["coincidencia"]
    assert coincidencia is not None
    assert coincidencia["emparejadas"] == 5
    assert coincidencia["coinciden"] == 5
    assert coincidencia["proporcion"] == pytest.approx(1.0)


@pytest.mark.fr("FR-26")
@pytest.mark.fr("FR-27")
@pytest.mark.scenario("harness-v0:coincidencia-entre-ejecuciones")
def test_con_una_repeticion_la_coincidencia_no_se_mide(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    datos, markdown, entorno, _ = _correr(tmp_path, monkeypatch, [REPETICION_A], "--repeticiones", "1")
    assert entorno.aperturas == 1
    assert datos["coincidencia"] is None
    assert "no medida" in markdown.lower()
