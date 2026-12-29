"""Normalización de tablas (EBI-135): `normalizar_tabla`, `tabla_desde_html` y los bloques de una tabla."""

from typing import Any

import pytest

from secopilot.lectores import tablas
from secopilot.lectores.tablas import Celda, TablaNormalizada, normalizar_tabla, tabla_desde_html


def _celdas(*filas: str, negrita: tuple[str, ...] = (), th: tuple[str, ...] = ()) -> list[list[Celda]]:
    """Filas «a|b|c»; `negrita` y `th` son los textos de las celdas que llevan la marca."""
    return [[Celda(t, negrita=t in negrita, es_th=t in th) for t in fila.split("|")] for fila in filas]


def _normal(*filas: str, **extra: Any) -> TablaNormalizada:
    previo = extra.pop("encabezado_previo", None)
    tabla = normalizar_tabla(_celdas(*filas, **extra), encabezado_previo=previo)
    assert tabla is not None
    return tabla


def _resumen(tabla: TablaNormalizada) -> tuple[str, list[str], list[list[str]]]:
    return tabla.orientacion, tabla.encabezados, tabla.filas


INDICADORES = ("Indicador|Minimo", "liquidez|1,50", "endeudamiento|0,70")
CUERPO = [["liquidez", "1,50"], ["endeudamiento", "0,70"]]
CUERPO_EN_TEXTO = ("liquidez|1,50", "endeudamiento|0,70")


def test_encabezado_arriba() -> None:
    assert _resumen(_normal(*INDICADORES)) == ("arriba", ["Indicador", "Minimo"], CUERPO)


def test_encabezado_abajo() -> None:
    tabla = _normal("liquidez|1,50", "endeudamiento|0,70", "Indicador|Minimo")

    assert _resumen(tabla) == ("abajo", ["Indicador", "Minimo"], CUERPO)
    assert (tabla.registros, tabla.lineas_encabezado) == ([0, 1], [2])


@pytest.mark.parametrize(
    ("orientacion", "filas"),
    [
        ("izquierda", ("Minimo|1,50|0,70", "Indicador|liquidez|endeudamiento", "Puntaje|10|20")),
        ("derecha", ("1,50|0,70|Minimo", "liquidez|endeudamiento|Indicador", "10|20|Puntaje")),
    ],
)
def test_encabezado_a_un_lado_se_transpone(orientacion: str, filas: tuple[str, ...]) -> None:
    assert _resumen(_normal(*filas)) == (
        orientacion,
        ["Minimo", "Indicador", "Puntaje"],
        [["1,50", "liquidez", "10"], ["0,70", "endeudamiento", "20"]],
    )


def test_las_columnas_y_filas_vacias_se_quitan() -> None:
    tabla = _normal("Indicador||Minimo", "||", "liquidez||1,50")

    assert _resumen(tabla) == ("arriba", ["Indicador", "Minimo"], [["liquidez", "1,50"]])
    assert tabla.campos == [0, 2]


def test_una_tabla_sin_texto_no_tiene_filas() -> None:
    assert _resumen(_normal("|", "|")) == ("sin_encabezado", [], [])


def test_encabezado_partido_sin_marcas() -> None:
    tabla = _normal("Nombre|Valor", "del indicador|minimo", "liquidez|1,50")

    assert _resumen(tabla) == ("arriba", ["Nombre del indicador", "Valor minimo"], [["liquidez", "1,50"]])


@pytest.mark.parametrize("marca", ["negrita", "th"])
def test_encabezado_partido_con_marcas(marca: str) -> None:
    marcadas = ("Nombre", "Valor", "completo", "minimo", "aun", "mas")
    tabla = _normal("Nombre|Valor", "completo|minimo", "aun|mas", "liquidez|alto", **{marca: marcadas})

    assert _resumen(tabla) == ("arriba", ["Nombre completo aun", "Valor minimo mas"], [["liquidez", "alto"]])


def test_las_celdas_combinadas_no_repiten_el_encabezado_dos_veces() -> None:
    tabla = _normal("Nombre|Rango|Rango", "Nombre|Min|Max", "a|1|2", th=("Nombre", "Rango", "Min", "Max"))

    assert tabla.encabezados == ["Nombre", "Rango Min", "Rango Max"]


def test_una_tabla_toda_marcada_no_tiene_encabezado_arriba_por_las_marcas() -> None:
    tabla = _normal("a|b", "c|d", th=("a", "b", "c", "d"))

    assert tabla.orientacion == "sin_encabezado"


def test_la_negrita_distingue_el_encabezado_de_un_texto_sin_numeros() -> None:
    tabla = _normal("Documento|Responsable", "acta|gerente", negrita=("Documento", "Responsable"))

    assert _resumen(tabla) == ("arriba", ["Documento", "Responsable"], [["acta", "gerente"]])


def test_sin_numeros_ni_marcas_no_hay_encabezado() -> None:
    tabla = _normal("riesgo|causa", "demora|lluvia", "paro|huelga")

    assert _resumen(tabla) == ("sin_encabezado", [], [["riesgo", "causa"], ["demora", "lluvia"], ["paro", "huelga"]])


@pytest.mark.parametrize("anio", ["2025", "Vigencia 2025"])
def test_un_encabezado_con_un_anio_sigue_arriba_y_no_se_transpone(anio: str) -> None:
    tabla = _normal(f"Indicador|{anio}", "liquidez|1,50", "endeudamiento|0,70")

    assert _resumen(tabla) == ("arriba", ["Indicador", anio], CUERPO)


def test_una_primera_fila_con_un_anio_entre_datos_no_es_encabezado() -> None:
    tabla = _normal("contrato uno|2020", "contrato dos|2021")

    assert tabla.orientacion == "sin_encabezado"


def test_una_columna_de_anios_no_engrosa_el_encabezado() -> None:
    tabla = _normal("Contrato|Vigencia", "uno|2020", "dos|2021")

    assert _resumen(tabla) == ("arriba", ["Contrato", "Vigencia"], [["uno", "2020"], ["dos", "2021"]])


def test_una_tabla_de_texto_con_un_numero_abajo_no_se_transpone() -> None:
    tabla = _normal("requisito|puntaje", "experiencia|segun anexo", "certificados|segun pliego", "equipo|20")

    assert tabla.orientacion == "sin_encabezado"
    assert tabla.filas[0] == ["requisito", "puntaje"]


def test_una_lista_de_nombres_y_cifras_sin_encabezado_no_se_transpone() -> None:
    tabla = _normal(*CUERPO_EN_TEXTO)

    assert _resumen(tabla) == ("sin_encabezado", [], CUERPO)


def test_una_sola_fila_no_se_transpone() -> None:
    assert _resumen(_normal("capital|3,00")) == ("sin_encabezado", [], [["capital", "3,00"]])


def test_las_columnas_de_los_lados_no_se_unen_sin_marcas() -> None:
    tabla = _normal("Minimo|uno|1,50", "Puntaje|dos|10")

    assert (tabla.orientacion, tabla.encabezados) == ("sin_encabezado", [])
    marcada = _normal("Minimo|de|1,50", "Puntaje|hoy|10", negrita=("Minimo", "de", "Puntaje", "hoy"))
    assert (marcada.orientacion, marcada.encabezados, marcada.filas) == (
        "izquierda",
        ["Minimo de", "Puntaje hoy"],
        [["1,50", "10"]],
    )


def test_con_solo_la_primera_columna_en_negrita_ganan_los_rotulos_de_arriba() -> None:
    tabla = _normal("Nombre|acta", "Folios|5", negrita=("Nombre", "Folios"))

    assert _resumen(tabla) == ("arriba", ["Nombre", "acta"], [["Folios", "5"]])


@pytest.mark.parametrize("marca", ["negrita", "th"])
def test_la_primera_columna_marcada_vale_si_arriba_no_hay_encabezado(marca: str) -> None:
    tabla = _normal("Nombre|acta", "Cargo|gerente", **{marca: ("Nombre", "Cargo")})

    assert _resumen(tabla) == ("izquierda", ["Nombre", "Cargo"], [["acta", "gerente"]])


def test_una_primera_columna_th_gana_a_los_rotulos_de_arriba() -> None:
    tabla = _normal("Nombre|acta", "Folios|5", th=("Nombre", "Folios"))

    assert _resumen(tabla) == ("izquierda", ["Nombre", "Folios"], [["acta", "5"]])


def test_una_fila_de_totales_en_negrita_no_gana_al_encabezado_de_arriba() -> None:
    tabla = _normal(*INDICADORES, "Total|2,20", negrita=("Total", "2,20"))

    assert tabla.orientacion == "arriba"


@pytest.mark.parametrize("fila", ["3|cobertura|2,00", "capital|de trabajo|alto"], ids=["con-numeros", "todo-texto"])
def test_una_continuacion_hereda_el_encabezado(fila: str) -> None:
    previo = ["Item", "Indicador", "Minimo"]

    assert _resumen(_normal(fila, encabezado_previo=previo)) == ("arriba", previo, [fila.split("|")])


def test_una_continuacion_nombre_valor_no_se_lee_como_encabezado_a_la_izquierda() -> None:
    previo = ["Nombre", "Valor"]
    tabla = _normal("cobertura|2,00", "capital|3,00", encabezado_previo=previo)

    assert _resumen(tabla) == ("arriba", previo, [["cobertura", "2,00"], ["capital", "3,00"]])
    assert tabla.lineas_encabezado == []


@pytest.mark.parametrize("marca", ["negrita", "th"])
def test_una_continuacion_con_encabezado_marcado_no_hereda(marca: str) -> None:
    tabla = _normal(*INDICADORES, encabezado_previo=["Otro", "Mas"], **{marca: ("Indicador", "Minimo")})

    assert _resumen(tabla) == ("arriba", ["Indicador", "Minimo"], CUERPO)


@pytest.mark.parametrize(
    ("previo", "filas", "negrita"),
    [
        (["Item", "Valor", "Observaciones"], ("2|30|ok", "3|20|ok", "TOTAL|50|n"), ("TOTAL", "50", "n")),
        (["Tipo", "Nivel"], ("Riesgo|Externo", "Otro|3", "X|4"), ()),
        (["Indicador", "Minimo"], ("liquidez|1,50", "Cierre|total"), ("Cierre", "total")),
        (["Item", "Minimo"], ("1|1,50", "2|0,70"), ("1", "2")),
    ],
    ids=["total-en-negrita", "rotulos-en-la-primera", "cierre-de-texto", "numeros-en-negrita"],
)
def test_con_encabezado_heredable_se_hereda_antes_que_nada(
    previo: list[str], filas: tuple[str, ...], negrita: tuple[str, ...]
) -> None:
    tabla = _normal(*filas, encabezado_previo=previo, negrita=negrita)

    assert _resumen(tabla) == ("arriba", previo, [f.split("|") for f in filas])
    assert tabla.lineas_encabezado == []


@pytest.mark.parametrize(
    "filas",
    [("Tipo|Nivel", "Riesgo|Externo"), ("Tipo|del nivel", "Tipo|Nivel")],
    ids=["una-fila", "partido"],
)
def test_una_continuacion_que_repite_el_encabezado_no_lo_toma_por_registro(filas: tuple[str, str]) -> None:
    previo = ["Tipo", "Nivel"] if filas[1] == "Riesgo|Externo" else ["Tipo", "del nivel Nivel"]
    repetidas = 1 if filas[1] == "Riesgo|Externo" else 2
    tabla = _normal(*filas, "Otro|3", encabezado_previo=previo)

    assert tabla.encabezados == previo
    assert tabla.lineas_encabezado == list(range(repetidas))
    assert tabla.filas[-1] == ["Otro", "3"]
    assert len(tabla.filas) == 3 - repetidas


def test_una_continuacion_con_una_columna_vacia_toma_los_rotulos_de_sus_columnas() -> None:
    previo = ["Item", "Indicador", "Minimo"]
    tabla = _normal("3||2,00", "4||3,00", encabezado_previo=previo)

    assert _resumen(tabla) == ("arriba", ["Item", "Minimo"], [["3", "2,00"], ["4", "3,00"]])
    repetida = _normal("Item||Minimo", "3||2,00", encabezado_previo=previo, negrita=())
    assert (repetida.lineas_encabezado, repetida.filas) == ([0], [["3", "2,00"]])


@pytest.mark.parametrize(
    ("columna", "orientacion"), [(("N", "1", "2", "3"), "arriba"), (("1", "2", "3", "4"), "sin_encabezado")]
)
def test_la_negrita_no_hace_encabezado_a_una_columna_con_numeros(columna: tuple[str, ...], orientacion: str) -> None:
    filas = [f"{n}|{t}" for n, t in zip(columna, ("causa", "lluvia", "huelga", "paro"), strict=True)]

    assert _normal(*filas, negrita=columna).orientacion == orientacion


def test_una_fila_final_en_negrita_con_numeros_no_es_encabezado() -> None:
    tabla = _normal("acta|7", "poliza|8", "TOTAL|3", negrita=("TOTAL", "3"))

    assert tabla.orientacion == "sin_encabezado"


def test_un_anio_en_negrita_sigue_siendo_rotulo_arriba() -> None:
    tabla = _normal("Indicador|2025", "liquidez|alto", negrita=("Indicador", "2025"))

    assert _resumen(tabla) == ("arriba", ["Indicador", "2025"], [["liquidez", "alto"]])
    dos = _normal("acta|2024", "gerente|2025", negrita=("acta", "2024"))
    assert dos.orientacion == "sin_encabezado"


def test_una_fila_de_cierre_de_texto_en_negrita_no_gana_a_una_primera_de_rotulos() -> None:
    tabla = _normal("Documento|Responsable", "acta|gerente", "Cierre|total", negrita=("Cierre", "total"))

    assert tabla.orientacion == "sin_encabezado"


@pytest.mark.parametrize(
    "filas",
    [
        ("Garantia|1", "Objeto|obra", "Valor|10", "Poliza|RUP"),
        ("liquidez|1,50", "soporte|balance", "nivel|3", "Poliza|RUP"),
        ("capital|3,00", "Poliza|RUP"),
    ],
    ids=["solo-la-penultima", "numeros-salteados", "una-sola-fila-de-datos"],
)
def test_sin_numeros_consistentes_no_hay_encabezado_abajo(filas: tuple[str, ...]) -> None:
    tabla = _normal(*filas)

    assert (tabla.orientacion, len(tabla.filas)) == ("sin_encabezado", len(filas))


def test_exactamente_dos_columnas_de_diferencia_no_dan_tabla() -> None:
    assert normalizar_tabla(_celdas("a|b|c|d", "e|f|g|h", "i|j")) is None


def test_con_otro_numero_de_columnas_no_hereda() -> None:
    assert _normal("acta|gerente", encabezado_previo=["a", "b", "c"]).orientacion == "sin_encabezado"


def test_columnas_incoherentes_no_dan_tabla() -> None:
    assert normalizar_tabla(_celdas("a|b|c|d", "e|f|g|h", "i", "j|k|l|m|n|o|p")) is None


def test_una_columna_de_diferencia_se_completa() -> None:
    tabla = _normal("Indicador|Minimo", "liquidez|1,50", "nota")

    assert tabla.filas == [["liquidez", "1,50"], ["nota", ""]]


def test_los_pares_omiten_las_celdas_vacias() -> None:
    assert tablas.pares(["a", "b", ""], ["1", "", "3"]) == "a: 1 | 3"
    assert tablas.pares(["a"], [""]) is None


def test_unos_pares_desmesurados_dejan_la_tabla_sin_estructura(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tablas, "PARES_MAX", 40)

    assert normalizar_tabla(_celdas("Indicador largo|Minimo largo", "a|1", "b|2", "c|3")) is None


def test_los_bloques_de_una_tabla() -> None:
    bloques = tablas.bloques_de_tabla(_normal(*INDICADORES), 2)

    assert [(b.tipo, b.texto, b.texto_extraccion, b.sitio, b.registro) for b in bloques] == [
        ("encabezado", "Indicador | Minimo", None, "tabla 2, encabezado", None),
        ("fila_tabla", "liquidez | 1,50", "Indicador: liquidez | Minimo: 1,50", "tabla 2, fila 1", 0),
        ("fila_tabla", "endeudamiento | 0,70", "Indicador: endeudamiento | Minimo: 0,70", "tabla 2, fila 2", 1),
    ]
    sin = tablas.bloques_de_tabla(_normal("a|b"), 1)
    assert [(b.tipo, b.texto_extraccion) for b in sin] == [("fila_tabla", None)]


# --- HTML del OCR -------------------------------------------------------------------------------------------------


def _textos(html: str) -> list[list[str]] | None:
    celdas = tabla_desde_html(html)
    return None if celdas is None else [[c.texto for c in fila] for fila in celdas]


def test_html_marca_las_celdas_th() -> None:
    celdas = tabla_desde_html("<table><tr><th>a</th><td>b\n c</td></tr></table>")

    assert celdas == [[Celda("a", es_th=True), Celda("b c")]]


def test_html_expande_colspan_y_rowspan() -> None:
    html = (
        "<table><tr><td rowspan=2>a</td><td colspan='2'>b</td></tr>"
        "<tr><td>c</td><td>d</td></tr><tr><td>e</td><td>f</td><td rowspan=2>g</td></tr>"
        "<tr><td>h</td><td>i</td></tr></table>"
    )

    assert _textos(html) == [["a", "b", "b"], ["a", "c", "d"], ["e", "f", "g"], ["h", "i", "g"]]


def test_html_con_un_rowspan_al_final_de_una_fila_corta() -> None:
    html = "<table><tr><td>a</td><td>b</td><td rowspan=2>c</td></tr><tr><td>d</td></tr></table>"

    assert _textos(html) == [["a", "b", "c"], ["d", "", "c"]]


@pytest.mark.parametrize("atributo", ["", "x", "-2", "0", "9" * 10_000])
def test_html_con_un_span_que_no_es_un_numero_vale_uno_o_se_rechaza(atributo: str) -> None:
    esperado = None if len(atributo) > 100 else [["a", "b"]]

    assert _textos(f"<table><tr><td colspan='{atributo}'>a</td><td>b</td></tr></table>") == esperado


@pytest.mark.parametrize("html", ["<table>sin celdas</table>", "", "<table><tr></tr></table>"])
def test_html_sin_celdas_no_da_tabla(html: str) -> None:
    assert tabla_desde_html(html) is None


def test_html_hostil_no_multiplica_la_memoria() -> None:
    assert tabla_desde_html("<table><tr><td colspan=1000000>a</td></tr></table>") is None
    filas = "<tr><td colspan=100>a</td></tr>" * 300  # 30.000 celdas
    assert tabla_desde_html(f"<table>{filas}</table>") is None
    assert tabla_desde_html(f"<table><tr><td colspan=100>{'x' * 20_000}</td></tr></table>") is None
    assert tabla_desde_html("<div>" * 600) is None


def test_html_en_el_limite_de_columnas_vale() -> None:
    celdas = tabla_desde_html(f"<table><tr><td colspan={tablas.COLUMNAS_MAX}>a</td></tr></table>")

    assert celdas is not None
    assert len(celdas[0]) == tablas.COLUMNAS_MAX
    assert tabla_desde_html(f"<table><tr><td colspan={tablas.COLUMNAS_MAX}>a</td><td>b</td></tr></table>") is None


@pytest.mark.parametrize(("marca", "primera"), [("negrita", "acta|3"), ("th", "acta|gerente")])
def test_un_encabezado_marcado_en_el_borde_final(marca: str, primera: str) -> None:
    tabla = _normal(primera, "Documento|Responsable", **{marca: ("Documento", "Responsable")})

    assert _resumen(tabla) == ("abajo", ["Documento", "Responsable"], [primera.split("|")])


def test_sin_celdas_no_hay_filas_y_un_rowspan_baja_varias_filas() -> None:
    assert normalizar_tabla([]) == TablaNormalizada([], [], "sin_encabezado")
    html = "<table><tr><td rowspan=3>a</td><td>b</td></tr><tr><td>c</td></tr><tr><td>d</td></tr></table>"
    assert _textos(html) == [["a", "b"], ["a", "c"], ["a", "d"]]


def test_una_esquina_vacia_no_es_rotulo_y_solo_se_hereda_un_encabezado_de_columnas() -> None:
    assert _normal("|Minimo", "liquidez|1,50").orientacion == "sin_encabezado"
    assert tablas.encabezado_para_seguir(_normal(*INDICADORES)) == ("Indicador", "Minimo")
    lateral = _normal("Minimo|1,50|0,70", "Indicador|liquidez|endeudamiento", "Puntaje|10|20")
    assert tablas.encabezado_para_seguir(lateral) is None


def test_un_rowspan_alto_vale_y_uno_hostil_solo_por_rowspan_no() -> None:
    alto = "<table><tr><td rowspan=500>a</td><td>b</td></tr>" + "<tr><td>c</td></tr>" * 499 + "</table>"
    celdas = tabla_desde_html(alto)
    assert celdas is not None
    assert (len(celdas), [c.texto for c in celdas[-1]]) == (500, ["a", "c"])
    # Las filas de abajo van vacías: sin el `rowspan` no llegarían a ningún tope.
    hostil = f"<table><tr><td rowspan=9000>{'x' * 200}</td></tr>" + "<tr></tr>" * 8999 + "</table>"
    assert tabla_desde_html(hostil) is None
    assert tabla_desde_html(hostil.replace("rowspan=9000", "rowspan=1")) is not None


def test_una_tabla_grande_justo_en_el_tope_de_celdas_vale() -> None:
    fila = "<tr>" + "<td>a</td>" * tablas.COLUMNAS_MAX + "</tr>"
    celdas = tabla_desde_html(f"<table>{fila * (tablas.CELDAS_MAX // tablas.COLUMNAS_MAX)}</table>")

    assert celdas is not None
    assert sum(map(len, celdas)) == tablas.CELDAS_MAX


def test_una_tabla_grande_justo_en_el_tope_de_caracteres_vale() -> None:
    fila = f"<tr><td>{'x' * (tablas.CARACTERES_MAX // 1000)}</td></tr>"

    celdas = tabla_desde_html(f"<table>{fila * 1000}</table>")

    assert celdas is not None
    assert sum(len(c.texto) for f in celdas for c in f) == tablas.CARACTERES_MAX


def test_una_tabla_grande_justo_en_el_tope_de_pares_vale() -> None:
    largo = tablas.PARES_MAX // 1000 // 2 - 2  # dos encabezados con su «: »
    filas = ["a" * largo + "|" + "b" * largo, *[f"c|{n}" for n in range(1000)]]

    assert len(_normal(*filas).filas) == 1000
    assert normalizar_tabla(_celdas(*filas, "c|1000")) is None


@pytest.mark.parametrize(
    "html",
    [
        "<table><tr><td>a<table><tr><td>dentro</td></tr></table></td><td>b</td></tr></table>",
        "<table><tr><th><div><table><tr><td>dentro</td></tr></table></div></th></tr></table>",
    ],
)
def test_una_tabla_con_otra_dentro_no_tiene_estructura(html: str) -> None:
    assert tabla_desde_html(html) is None
