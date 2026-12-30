"""Qué bordes de una página de PDF forman tablas (FR-05, change `fondos-y-texto-superpuesto`).

pdfplumber toma como bordes los cuatro lados de cada rectángulo, aunque sea el fondo de un renglón y no se vea. Se busca
dos veces: primero con los bordes dibujados (líneas, rectángulos con trazo y rellenos finos que no son blancos) y después
sin los rellenos que solo son fondo.

- «Ancho» es un rectángulo con relleno, sin trazo y con los dos lados de 2 pt o más si es blanco, o de 5 pt o más si
  no (Word dibuja bordes de 2,25 pt como relleno).
- Dentro de una tabla dibujada con texto en dos celdas de alguna fila, ni un relleno ancho ni uno fino blanco son bordes,
  salvo los de color que, juntos, van de lado a lado, tienen texto en más de una celda de su fila y no están apilados con
  otro de su color (una tabla cebreada, y no un fondo por renglón).
- Fuera de ellas (también dentro de un marco, que no es una de esas tablas), un ancho de color sí lo es. Uno blanco, solo
  si se ve: sus lados verticales coinciden con los de uno de color o cae dentro de él. Un fino blanco, solo si toca un
  relleno de color.
"""

from typing import Any

from pdfminer.pdftypes import resolve1
from pdfminer.psparser import literal_name

from secopilot.lectores.comun import Caja as CajaDeCelda
from secopilot.lectores.huecos import huecos_con_texto

LADO_ANCHO_BLANCO_PT = 2.0
LADO_ANCHO_COLOR_PT = 5.0
HOLGURA_PT = 1.0
# En gris y RGB el blanco es 1; en CMYK, 0.
BLANCO_MINIMO = 0.99
TINTA_MAXIMA = 0.01

Caja = tuple[float, float, float, float]


def _es_relleno(rect: dict[str, Any]) -> bool:
    return bool(rect["fill"]) and not rect["stroke"]


def _diccionario(objeto: Any) -> dict[str, Any]:
    """El diccionario al que apunta `objeto`; vacío si el PDF trae otra cosa."""
    resuelto = resolve1(objeto)
    return resuelto if isinstance(resuelto, dict) else {}


def _es_tinta_unica(espacio: Any) -> bool:
    partes = resolve1(espacio)
    if not isinstance(partes, list) or len(partes) < 2:
        return False
    tipo = literal_name(resolve1(partes[0]))
    componentes = resolve1(partes[1])
    return tipo == "Separation" or (tipo == "DeviceN" and isinstance(componentes, list) and len(componentes) == 1)


def declara_tinta_unica(recursos: Any, vistos: set[int] | None = None) -> bool:
    """Si los recursos (o los de sus formularios) declaran un `Separation` o `DeviceN` de un solo componente.

    En esos espacios 1 es la tinta completa, no el blanco, y pdfplumber no dice de qué espacio es cada rectángulo.
    """
    vistos = set() if vistos is None else vistos
    recursos = _diccionario(recursos)
    if any(map(_es_tinta_unica, _diccionario(recursos.get("ColorSpace")).values())):
        return True
    for objeto in _diccionario(recursos.get("XObject")).values():
        formulario = resolve1(objeto)
        atributos = getattr(formulario, "attrs", {})
        if id(formulario) not in vistos and "Resources" in atributos:
            vistos.add(id(formulario))
            if declara_tinta_unica(atributos["Resources"], vistos):
                return True
    return False


def _es_blanco(rect: dict[str, Any], tinta_unica: bool) -> bool:
    color = rect.get("non_stroking_color")
    valores = tuple(color) if isinstance(color, (tuple, list)) else (color,)
    if not all(isinstance(v, (int, float)) for v in valores):
        return False  # un patrón, o sin color conocido
    if len(valores) == 4:
        return all(v <= TINTA_MAXIMA for v in valores)
    if len(valores) == 1 and tinta_unica:
        return False
    return len(valores) in (1, 3) and all(v >= BLANCO_MINIMO for v in valores)


def _dentro_de(rect: dict[str, Any], caja: tuple[float, float, float, float]) -> bool:
    x0, arriba, x1, abajo = caja
    return bool(
        rect["x0"] >= x0 - HOLGURA_PT
        and rect["x1"] <= x1 + HOLGURA_PT
        and rect["top"] >= arriba - HOLGURA_PT
        and rect["bottom"] <= abajo + HOLGURA_PT
    )


def _mismos_lados(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return bool(abs(a["x0"] - b["x0"]) <= HOLGURA_PT and abs(a["x1"] - b["x1"]) <= HOLGURA_PT)


def _se_tocan(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return bool(
        a["x0"] <= b["x1"] + HOLGURA_PT
        and b["x0"] <= a["x1"] + HOLGURA_PT
        and a["top"] <= b["bottom"] + HOLGURA_PT
        and b["top"] <= a["bottom"] + HOLGURA_PT
    )


def _caja(rect: dict[str, Any]) -> Caja:
    return rect["x0"], rect["top"], rect["x1"], rect["bottom"]


def _centro_en(caracter: dict[str, Any], caja: Caja) -> bool:
    x0, arriba, x1, abajo = caja
    centro_x = (caracter["x0"] + caracter["x1"]) / 2
    centro_y = (caracter["top"] + caracter["bottom"]) / 2
    return bool(x0 <= centro_x <= x1 and arriba <= centro_y <= abajo)


def _tiene_columnas(tabla: Any, caracteres: list[dict[str, Any]]) -> bool:
    """Si alguna fila tiene texto en más de una celda, contando sus huecos; sin ella es un marco o un recuadro."""
    huecos = huecos_con_texto([CajaDeCelda(*c) for c in tabla.cells], caracteres)
    for fila in tabla.rows:
        celdas = [c for c in fila.cells if c is not None]
        arriba, abajo = min(c[1] for c in celdas), max(c[3] for c in celdas)
        de_la_fila = [c for c in caracteres if arriba <= (c["top"] + c["bottom"]) / 2 <= abajo]
        con_texto = sum(any(_centro_en(c, celda) for c in de_la_fila) for celda in celdas)
        if con_texto + sum(h.arriba == arriba for h in huecos) > 1:
            return True
    return False


def _color(rect: dict[str, Any]) -> str:
    return str(rect.get("non_stroking_color"))


def _unidos(rects: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Los rellenos contiguos con el mismo `top` y `bottom`, juntos: Word sombrea una fila celda a celda."""
    grupos: list[list[dict[str, Any]]] = []
    for rect in sorted(rects, key=lambda r: r["x0"]):
        for grupo in grupos:
            if (
                abs(rect["top"] - grupo[0]["top"]) <= HOLGURA_PT
                and abs(rect["bottom"] - grupo[0]["bottom"]) <= HOLGURA_PT
                and rect["x0"] <= max(r["x1"] for r in grupo) + HOLGURA_PT
            ):
                grupo.append(rect)
                break
        else:
            grupos.append([rect])
    return grupos


def _apilado(grupo: list[dict[str, Any]], rellenos: list[dict[str, Any]]) -> bool:
    """Si encima o debajo tiene otro relleno de su color: es el fondo de un renglón, no el de una fila."""
    arriba, abajo = grupo[0]["top"], grupo[0]["bottom"]
    return any(
        _color(otro) == _color(rect)
        and min(otro["x1"], rect["x1"]) > max(otro["x0"], rect["x0"])
        and max(otro["top"] - abajo, arriba - otro["bottom"]) <= HOLGURA_PT
        and (otro["top"] < arriba - HOLGURA_PT or otro["bottom"] > abajo + HOLGURA_PT)  # no está dentro de la fila
        for rect in grupo
        for otro in rellenos
    )


def _cruza_la_tabla(grupo: list[dict[str, Any]], tabla: Any, caracteres: list[dict[str, Any]]) -> bool:
    """Si los rellenos van de lado a lado de la tabla y tienen texto en más de una celda de su fila."""
    x0, x1 = min(r["x0"] for r in grupo), max(r["x1"] for r in grupo)
    arriba, abajo = grupo[0]["top"], grupo[0]["bottom"]
    izquierda, _, derecha, _ = tabla.bbox
    union = {"x0": x0, "x1": x1, "top": arriba, "bottom": abajo}
    if abs(x0 - izquierda) > HOLGURA_PT or abs(x1 - derecha) > HOLGURA_PT or not _dentro_de(union, tabla.bbox):
        return False
    centro = (arriba + abajo) / 2
    texto = [c for c in caracteres if _centro_en(c, _caja(union))]
    fila = [celda for celda in tabla.cells if celda[1] <= centro <= celda[3]]
    return sum(any(_centro_en(c, celda) for c in texto) for celda in fila) > 1


def _fondos_de_fila(rellenos: list[dict[str, Any]], tablas: list[Any], caracteres: list[dict[str, Any]]) -> set[int]:
    """Los `id` de los rellenos de color que separan filas dentro de una tabla dibujada (una cebreada)."""
    return {
        id(rect)
        for grupo in _unidos(rellenos)
        if any(_cruza_la_tabla(grupo, t, caracteres) for t in tablas) and not _apilado(grupo, rellenos)
        for rect in grupo
    }


def _tablas_sin(pagina: Any, rects: set[int], ajustes: dict[str, Any]) -> list[Any]:
    """Las tablas de la página sin esos rectángulos (por `id`)."""
    return list(pagina.filter(lambda objeto: id(objeto) not in rects).find_tables(ajustes))


def buscar_tablas(pagina: Any, caracteres: list[dict[str, Any]], ajustes: dict[str, Any]) -> list[Any]:
    """Las tablas de la página formadas solo con los bordes que cuentan; `caracteres` es su texto sin diagonales."""
    rellenos = [r for r in pagina.rects if _es_relleno(r)]
    tinta_unica = bool(rellenos) and declara_tinta_unica(pagina.page_obj.resources)
    blancos = {id(r) for r in rellenos if _es_blanco(r, tinta_unica)}
    anchos = [
        r
        for r in rellenos
        if min(r["width"], r["height"]) >= (LADO_ANCHO_BLANCO_PT if id(r) in blancos else LADO_ANCHO_COLOR_PT)
    ]
    finos_blancos = [r for r in rellenos if id(r) in blancos and min(r["width"], r["height"]) < LADO_ANCHO_BLANCO_PT]
    candidatos = anchos + finos_blancos
    if not candidatos:  # sin fondos, una sola búsqueda
        return list(pagina.find_tables(ajustes))
    fondos = {id(r) for r in candidatos}
    dibujadas = _tablas_sin(pagina, fondos, ajustes)
    texto = [c for c in caracteres if c["text"].strip()]
    reales = [t for t in dibujadas if _tiene_columnas(t, texto)]
    libres = [r for r in candidatos if not any(_dentro_de(r, t.bbox) for t in reales)]
    de_color = [r for r in libres if id(r) not in blancos]  # los finos son todos blancos
    bordes = {id(r) for r in de_color}
    bordes |= _fondos_de_fila([r for r in anchos if id(r) not in blancos], reales, texto)
    for rect in libres:
        if id(rect) not in blancos:
            continue
        if min(rect["width"], rect["height"]) < LADO_ANCHO_BLANCO_PT:
            se_ve = any(_se_tocan(rect, color) for color in de_color)
        else:
            se_ve = any(_mismos_lados(rect, color) or _dentro_de(rect, _caja(color)) for color in de_color)
        if se_ve:
            bordes.add(id(rect))
    if not bordes:
        return dibujadas  # la primera búsqueda ya quitó todo lo que no cuenta
    return _tablas_sin(pagina, fondos - bordes, ajustes)


def trazos_dibujados(pagina: Any) -> list[CajaDeCelda]:
    """Los segmentos de borde que se ven: líneas, lados de rectángulos con trazo y rellenos finos que no son blancos."""
    trazos = [CajaDeCelda(r["x0"], r["top"], r["x1"], r["bottom"]) for r in pagina.lines]
    rellenos = [r for r in pagina.rects if _es_relleno(r)]
    tinta_unica = bool(rellenos) and declara_tinta_unica(pagina.page_obj.resources)
    for r in pagina.rects:
        x0, arriba, x1, abajo = _caja(r)
        if r["stroke"]:
            trazos += [
                CajaDeCelda(x0, arriba, x0, abajo),
                CajaDeCelda(x1, arriba, x1, abajo),
                CajaDeCelda(x0, arriba, x1, arriba),
                CajaDeCelda(x0, abajo, x1, abajo),
            ]
        elif r["fill"] and min(r["width"], r["height"]) < LADO_ANCHO_COLOR_PT and not _es_blanco(r, tinta_unica):
            x, y = (x0 + x1) / 2, (arriba + abajo) / 2
            es_vertical = r["width"] < r["height"]
            trazos.append(CajaDeCelda(x, arriba, x, abajo) if es_vertical else CajaDeCelda(x0, y, x1, y))
    return trazos
