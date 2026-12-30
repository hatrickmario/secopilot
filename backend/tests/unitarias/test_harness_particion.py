"""Unitarias de la partición del harness (EBI-102): `conjunto`, `gold.leer_gold_v1`, `precedencia`, informe y CLI."""

import json
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import pytest

from secopilot.contrato.documentos import Bloque, Documento
from secopilot.contrato.requisitos import Requisito
from secopilot.harness import eval as harness_eval
from secopilot.harness.cliente import ErrorHarness
from secopilot.harness.conjunto import ProcesoGold, procesos_de
from secopilot.harness.gold import Celda, ElementoDoc, GoldInvalido, GoldV1, Tramo, leer_gold_v1
from secopilot.harness.informe import agregar, markdown_conjunto, medir
from secopilot.harness.precedencia import metricas_celdas, metricas_por_origen, metricas_precedencia
from tests.aceptacion.conftest import CLAVE_ADMIN
from tests.aceptacion.test_harness_precedencia import Doc, Simulacion

TEXTO = "SINT garantia garantia garantia"
OTRO = "SINT balance balance balance"


def _uuid(nombre: str) -> str:
    return str(uuid5(NAMESPACE_URL, nombre))


def _documento(nombre: str, rol: str | None = "pliego", version: str | None = "unica") -> Documento:
    def corregible(valor: str | None) -> dict[str, Any] | None:
        return None if valor is None else {"sistema": valor, "usuario": None, "efectivo": valor}

    return Documento.model_validate(
        {
            "id": _uuid(nombre),
            "nombre": nombre,
            "huella_sha256": "h",
            "tamano_bytes": 1,
            "estado": "procesado",
            "formato": "pdf",
            "rol": corregible(rol),
            "version": corregible(version),
        }
    )


def _requisito(
    documento: str, texto: str = TEXTO, pagina: int = 1, vigente: bool = True, tipo: str = "habilitante"
) -> Requisito:
    return Requisito.model_validate(
        {
            "id": _uuid(f"{documento}/{texto}/{pagina}/{vigente}/{tipo}"),
            "documento_id": _uuid(documento),
            "documento_nombre": documento,
            "texto_literal": texto,
            "pagina": pagina,
            "localizador": "p",
            "bloque_id": _uuid("bloque"),
            "tipo": tipo,
            "categoria": "tecnica",
            "fragmento_citado": texto,
            "estado_revision": "validado_automaticamente",
            "documento_vigente": vigente,
            "huella": "h",
        }
    )


def _anotado(documento: str, texto: str = TEXTO, pagina: int = 1) -> ElementoDoc:
    return ElementoDoc("A", documento, pagina, texto, "habilitante", "tecnica")


# --- Precedencia ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("propuestas", "esperado"),
    [
        ([], (0, 0, 0)),
        ([_requisito("def.pdf", pagina=9)], (1, 0, 0)),
        ([_requisito("def.pdf", vigente=False)], (0, 0, 0)),
        ([_requisito("def.pdf", OTRO)], (0, 0, 0)),
        ([_requisito("def.pdf"), _requisito("pro.pdf")], (0, 1, 0)),
        ([_requisito("def.pdf"), _requisito("pro.pdf", vigente=False)], (1, 0, 1)),
        ([_requisito("pro.pdf")], (0, 1, 0)),
        ([_requisito("def.pdf"), _requisito("otro.pdf"), _requisito("pro.pdf", OTRO)], (1, 0, 0)),
    ],
)
def test_metricas_precedencia(propuestas: list[Requisito], esperado: tuple[int, int, int]) -> None:
    documentos = [
        _documento("def.pdf", version="definitivo"),
        _documento("pro.pdf", version="proyecto"),
        _documento("otro.pdf", "anexo_tecnico", "proyecto"),
        _documento("sin.pdf", None, None),
    ]
    anotados = [_anotado("def.pdf"), _anotado("pro.pdf"), _anotado("sin.pdf"), _anotado("no-esta.pdf")]
    metrica = metricas_precedencia(anotados, documentos, propuestas)
    assert metrica["denominador"] == 1
    assert metrica["aplica"] is True
    assert (
        metrica["numerador"],
        metrica["con_propuesta_de_sustituido"],
        metrica["propuestas_de_sustituido_sin_contar"],
    ) == esperado


def test_precedencia_sin_proyecto_no_aplica() -> None:
    metrica = metricas_precedencia([_anotado("def.pdf")], [_documento("def.pdf", version="definitivo")], [])
    assert (metrica["aplica"], metrica["denominador"], metrica["proporcion"]) == (False, 0, None)


# --- Origen ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("paginas_ocr", "nativo", "ocr"),
    [
        ({}, (2, 3, 1), (0, 0, 0)),
        ({"a.pdf": [1]}, (1, 2, 0), (1, 1, 1)),
        ({"a.pdf": [1], "b.pdf": [1]}, (0, 1, 0), (2, 2, 1)),
    ],
)
def test_metricas_por_origen(
    paginas_ocr: dict[str, list[int]], nativo: tuple[int, int, int], ocr: tuple[int, int, int]
) -> None:
    anotados = [_anotado("a.pdf"), _anotado("b.pdf")]
    propuestas = [_requisito("a.pdf"), _requisito("b.pdf", OTRO), _requisito("c.pdf")]
    metrica = metricas_por_origen(anotados, propuestas, paginas_ocr)
    for origen, esperado in (("nativo", nativo), ("ocr", ocr)):
        dado = metrica[origen]
        assert (dado["anotados"], dado["propuestas"], dado["emparejados"]) == esperado


# --- Celdas ------------------------------------------------------------------------------------------------------------


def _bloque(texto: str, extraccion: str | None, tipo: str = "fila_tabla", pagina: int = 2) -> Bloque:
    return Bloque.model_validate(
        {
            "id": _uuid(f"{texto}/{extraccion}/{tipo}"),
            "documento_id": _uuid("a.pdf"),
            "pagina": pagina,
            "orden": 0,
            "tipo": tipo,
            "texto": texto,
            "caja": None,
            "localizador": "p",
            "seccion": None,
            "texto_extraccion": extraccion,
        }
    )


@pytest.mark.parametrize(
    ("fila", "encabezado", "valor", "bloque", "correctas", "tildes"),
    [
        ("Índice  uno", "Mínimo", "1,5", _bloque("Índice uno | 1,5", "mínimo: 1,5"), 1, 0),
        ("indice uno", "Mínimo", "1,5", _bloque("Índice uno", "Mínimo: 1,5"), 0, 1),
        ("uno", "Minimo", "año", _bloque("uno", "Minimo: ano"), 0, 0),
        ("uno", "Minimo", "10", _bloque("uno", "Minimo: 100"), 0, 0),
        ("item 1", "Minimo", "5", _bloque("item 10 | 5", "Minimo: 5"), 0, 0),
        ("uno", "Minimo", "5", _bloque("otra", "Fila: uno | Minimo: 5"), 1, 0),
        ("uno", "Minimo", "5", _bloque("uno", None), 0, 0),
        ("uno", "Minimo", "5", _bloque("uno", "Minimo: 5", tipo="texto"), 0, 0),
        ("uno", "Minimo", "5", _bloque("uno", "Minimo: 5", pagina=3), 0, 0),
    ],
)
def test_metricas_celdas(fila: str, encabezado: str, valor: str, bloque: Bloque, correctas: int, tildes: int) -> None:
    metrica = metricas_celdas([Celda("a.pdf", 2, fila, encabezado, valor)], {"a.pdf": [bloque]})
    assert (metrica["correctas"], metrica["total"], metrica["tildes_distintas"]) == (correctas, 1, tildes)


def test_metricas_celdas_sin_celdas_ni_bloques() -> None:
    assert metricas_celdas([], {})["medido"] is False
    assert metricas_celdas([Celda("a.pdf", 2, "f", "e", "v")], {})["correctas"] == 0


# --- Gold v1 -----------------------------------------------------------------------------------------------------------


def _requisito_gold(**cambios: Any) -> dict[str, Any]:
    fila = {"id": "A1", "documento": "a.pdf", "pagina": 2, "texto": TEXTO, "tipo": "documento", "categoria": "equipo"}
    return {**fila, **cambios}


def _leer(tmp_path: Path, contenido: str) -> GoldV1:
    ruta = tmp_path / "gold.json"
    ruta.write_text(contenido, encoding="utf-8")
    return leer_gold_v1(ruta)


def test_leer_gold_v1(tmp_path: Path) -> None:
    datos = {
        "documentos": {"a.pdf": {"tramo": [1, 3]}, "b.pdf": None, "i\u0301.pdf": {"tramo": None}},
        "requisitos": [_requisito_gold()],
    }
    gold = _leer(tmp_path, json.dumps(datos))
    assert gold.documentos == {"a.pdf": Tramo(1, 3), "b.pdf": None, "\u00ed.pdf": None}
    assert gold.requisitos == [
        ElementoDoc("A1", "a.pdf", 2, TEXTO, "documento_obligatorio", "equipo_de_trabajo"),
    ]
    assert (gold.celdas, gold.muestreo_especificaciones) == ([], False)
    assert gold.mide("a.pdf", 3)
    assert gold.mide("b.pdf", 99)
    assert not gold.mide("a.pdf", 4)
    assert not gold.mide("c.pdf", 1)


def test_leer_gold_v1_con_celdas_y_muestreo(tmp_path: Path) -> None:
    celda = {"documento": "a.pdf", "pagina": 2, "fila": "f", "encabezado": "e", "valor": "v"}
    datos = {"documentos": {"a.pdf": None}, "requisitos": [], "celdas": [celda], "muestreo_especificaciones": True}
    gold = _leer(tmp_path, json.dumps(datos))
    assert gold.celdas == [Celda("a.pdf", 2, "f", "e", "v")]
    assert gold.muestreo_especificaciones


SECRETO = "SINT secreto"


def _datos(**cambios: Any) -> str:
    return json.dumps({"documentos": {"a.pdf": None}, "requisitos": [_requisito_gold()], **cambios})


@pytest.mark.parametrize(
    "contenido",
    [
        f"{{ {SECRETO}",
        json.dumps([SECRETO]),
        _datos(documentos=None),
        _datos(documentos=[SECRETO]),
        _datos(documentos={"a.pdf": SECRETO}),
        _datos(documentos={"a.pdf": {}}),
        _datos(documentos={"a.pdf": {"tramo": [1]}}),
        _datos(documentos={"a.pdf": {"tramo": [3, 1]}}),
        _datos(documentos={"a.pdf": {"tramo": [0, 1]}}),
        _datos(documentos={"a.pdf": {"tramo": [1, SECRETO]}}),
        _datos(documentos={"a.pdf": {"tramo": SECRETO}}),
        _datos(requisitos=None),
        _datos(requisitos=[SECRETO]),
        _datos(requisitos=[_requisito_gold(texto="")]),
        _datos(requisitos=[_requisito_gold(id=1)]),
        _datos(requisitos=[_requisito_gold(pagina=0)]),
        _datos(requisitos=[_requisito_gold(pagina=True)]),
        _datos(requisitos=[_requisito_gold(pagina=SECRETO)]),
        _datos(requisitos=[_requisito_gold(documento=SECRETO)]),
        _datos(requisitos=[_requisito_gold(tipo=SECRETO)]),
        _datos(requisitos=[_requisito_gold(categoria=SECRETO)]),
        _datos(celdas=SECRETO),
        _datos(celdas=[{"documento": "a.pdf", "pagina": 1, "fila": SECRETO}]),
        _datos(muestreo_especificaciones=SECRETO),
    ],
)
def test_gold_v1_invalido_sin_copiar_su_texto(tmp_path: Path, contenido: str) -> None:
    with pytest.raises(GoldInvalido) as error:
        _leer(tmp_path, contenido)
    assert "secreto" not in str(error.value)


def test_gold_v1_ilegible(tmp_path: Path) -> None:
    with pytest.raises(GoldInvalido) as error:
        leer_gold_v1(tmp_path / "no-esta.json")
    assert str(tmp_path) not in str(error.value)


# --- Partición ---------------------------------------------------------------------------------------------------------


def test_procesos_de(tmp_path: Path) -> None:
    anotaciones = tmp_path / "dev" / "anotaciones"
    anotaciones.mkdir(parents=True)
    for nombre in ("SINT-B.json", "SINT-A.json", "SINT-A__perfil.json", "notas.txt"):
        (anotaciones / nombre).write_text("{}", encoding="utf-8")
    pliegos = tmp_path / "SINT-A" / "1-Pliegos"
    for relativo in ("z.pdf", "sub/a.pdf", ".oculto.pdf", "Desktop.ini", ".carpeta/b.pdf"):
        (pliegos / relativo).parent.mkdir(parents=True, exist_ok=True)
        (pliegos / relativo).write_bytes(b"SINT")

    assert procesos_de(tmp_path, "dev") == [
        ProcesoGold("SINT-A", anotaciones / "SINT-A.json", [pliegos / "sub/a.pdf", pliegos / "z.pdf"]),
        ProcesoGold("SINT-B", anotaciones / "SINT-B.json", []),
    ]
    assert procesos_de(tmp_path, "otra") == []


def _carpeta(tmp_path: Path, documentos: list[str], gold: dict[str, Any] | str) -> Path:
    raiz = tmp_path / "oro-sint"
    (raiz / "dev" / "anotaciones").mkdir(parents=True)
    contenido = gold if isinstance(gold, str) else json.dumps(gold)
    (raiz / "dev" / "anotaciones" / "SINT-A.json").write_text(contenido, encoding="utf-8")
    for relativo in documentos:
        ruta = raiz / "SINT-A" / "1-Pliegos" / relativo
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(f"SINT {relativo}".encode())
    return raiz


def _correr(tmp_path: Path, raiz: Path, simulacion: Simulacion) -> Path:
    variables = {"SECOPILOT_CLAVE_ADMIN": CLAVE_ADMIN, "SECOPILOT_GOLD_DIR": str(raiz)}
    argv = ["--conjunto", "dev", "--salida", str(tmp_path / "salida"), "--repeticiones", "1"]
    return harness_eval.ejecutar(argv, abrir_api=simulacion, variables=variables)


GOLD_VACIO: dict[str, Any] = {"documentos": {}, "requisitos": []}


@pytest.mark.parametrize(
    ("documentos", "gold", "error", "mensaje"),
    [
        ([], GOLD_VACIO, ErrorHarness, "proceso SINT-A: no tiene documentos"),
        (["a.pdf", "sub/a.pdf"], GOLD_VACIO, ErrorHarness, "proceso SINT-A: 1 nombre"),
        (["a.pdf"], "{", GoldInvalido, "proceso SINT-A: el gold"),
    ],
)
def test_una_particion_mal_formada_para_antes_de_crear_borradores(
    tmp_path: Path, documentos: list[str], gold: dict[str, Any] | str, error: type[Exception], mensaje: str
) -> None:
    simulacion = Simulacion({})
    with pytest.raises(error, match=mensaje) as dado:
        _correr(tmp_path, _carpeta(tmp_path, documentos, gold), simulacion)
    assert str(tmp_path) not in str(dado.value)
    assert simulacion.aperturas == []


def test_particion_sin_procesos(tmp_path: Path) -> None:
    with pytest.raises(ErrorHarness, match="no tiene procesos") as error:
        _correr(tmp_path, tmp_path, Simulacion({}))
    assert str(tmp_path) not in str(error.value)


@pytest.mark.parametrize(
    ("gold", "docs", "mensaje"),
    [
        ({"documentos": {"no-esta.pdf": None}, "requisitos": []}, {"a.pdf": Doc()}, "no están en la API"),
        (GOLD_VACIO, {"a.pdf": Doc(hijos=("b.pdf", "b.pdf")), "b.pdf": Doc()}, "mismo nombre"),
    ],
)
def test_documentos_de_la_api_que_no_casan_con_el_gold(
    tmp_path: Path, gold: dict[str, Any], docs: dict[str, Doc], mensaje: str
) -> None:
    with pytest.raises(ErrorHarness, match=f"proceso SINT-A: .*{mensaje}"):
        _correr(tmp_path, _carpeta(tmp_path, ["a.pdf"], gold), Simulacion({"SINT-A": docs}))


def test_informe_de_un_proceso_con_una_repeticion(tmp_path: Path) -> None:
    simulacion = Simulacion({"SINT-A": {"a.pdf": Doc()}})
    destino = _correr(tmp_path, _carpeta(tmp_path, ["a.pdf"], GOLD_VACIO), simulacion)
    informe = json.loads((destino.parent / destino.name.replace("-dev.md", "-SINT-A.json")).read_text("utf-8"))
    assert informe["repeticiones"][0]["documentos_con_fallo"] == 0
    assert informe["coincidencia"] is None


# --- Informe -----------------------------------------------------------------------------------------------------------


def test_medir_y_agregar_sin_propuestas_ni_celdas() -> None:
    gold = GoldV1([], {}, [], False)
    medicion = medir(gold, [], [], {}, {})
    agregado = agregar([medicion, medicion])
    assert (agregado["precision"], agregado["recall"], agregado["exactitud_tipo"]) == (None, None, None)
    assert agregado["precedencia"]["aplica"] is False
    assert agregado["celdas"]["medido"] is False
    texto = markdown_conjunto({"conjunto": "dev", "fecha": "2026-12-30", "procesos": [], "agregado": agregado})
    assert "no aplica" in texto.lower()
    assert "no medido" in texto


def test_medir_cuenta_las_especificaciones_sin_pareja_solo_sin_muestreo() -> None:
    propuestas = [_requisito("a.pdf", OTRO, tipo="especificacion_tecnica")]
    for muestreo, esperadas in ((True, 0), (False, 1)):
        gold = GoldV1([_anotado("a.pdf")], {"a.pdf": None}, [], muestreo)
        assert medir(gold, [_documento("a.pdf")], propuestas, {}, {}).gold["propuestas"] == esperadas


def test_main_con_gold_invalido_sale_con_codigo_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def falla(argv: list[str]) -> Path:
        raise GoldInvalido("SINT inválido")

    monkeypatch.setattr(harness_eval, "ejecutar", falla)
    assert harness_eval.main([]) == 1
    assert "SINT inválido" in capsys.readouterr().err


def test_conjunto_desconocido(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        harness_eval.ejecutar(["--conjunto", "train", "--salida", str(tmp_path)])
    assert "dev" in capsys.readouterr().err
