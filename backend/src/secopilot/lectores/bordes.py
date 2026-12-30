"""Qué bordes de una página de PDF forman tablas (FR-05, change `fondos-y-texto-superpuesto`).

pdfplumber toma como bordes los cuatro lados de cada rectángulo, aunque sea el fondo de un renglón y no se vea. Se busca
dos veces: primero con los bordes dibujados (líneas, rectángulos con trazo y rellenos finos que no son blancos) y después
sin los rellenos que solo son fondo.

- «Ancho» es un rectángulo con relleno, sin trazo y con los dos lados de 2 pt o más.
- Dentro de una tabla dibujada de más de una celda, ni un relleno ancho ni uno fino blanco son bordes.
- Fuera de ellas, un ancho de color sí lo es. Uno blanco, solo si sus lados verticales coinciden con los de uno de color
  (las filas blancas de una tabla cebreada). Un fino blanco, solo si se ve porque toca un relleno de color.
"""

from typing import Any

LADO_ANCHO_PT = 2.0
HOLGURA_PT = 1.0
# En gris y RGB el blanco es 1; en CMYK, 0.
BLANCO_MINIMO = 0.99
TINTA_MAXIMA = 0.01


def _es_relleno(rect: dict[str, Any]) -> bool:
    return bool(rect["fill"]) and not rect["stroke"]


def _es_ancho(rect: dict[str, Any]) -> bool:
    return _es_relleno(rect) and min(rect["width"], rect["height"]) >= LADO_ANCHO_PT


def _es_blanco(rect: dict[str, Any]) -> bool:
    color = rect.get("non_stroking_color")
    valores = tuple(color) if isinstance(color, (tuple, list)) else (color,)
    if not all(isinstance(v, (int, float)) for v in valores):
        return False  # un patrón, o sin color conocido
    if len(valores) == 4:
        return all(v <= TINTA_MAXIMA for v in valores)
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


def _tablas_sin(pagina: Any, rects: set[int], ajustes: dict[str, Any]) -> list[Any]:
    """Las tablas de la página sin esos rectángulos (por `id`)."""
    return list(pagina.filter(lambda objeto: id(objeto) not in rects).find_tables(ajustes))


def buscar_tablas(pagina: Any, ajustes: dict[str, Any]) -> list[Any]:
    """Las tablas de la página formadas solo con los bordes que cuentan."""
    anchos = [r for r in pagina.rects if _es_ancho(r)]
    finos_blancos = [r for r in pagina.rects if _es_relleno(r) and _es_blanco(r) and not _es_ancho(r)]
    if not anchos and not finos_blancos:  # sin fondos, una sola búsqueda
        return list(pagina.find_tables(ajustes))
    fondos = {id(r) for r in anchos + finos_blancos}
    dibujadas = _tablas_sin(pagina, fondos, ajustes)
    cajas = [t.bbox for t in dibujadas]  # pdfplumber ya descarta las de una sola celda
    libres = [r for r in anchos + finos_blancos if not any(_dentro_de(r, c) for c in cajas)]
    de_color = [r for r in libres if not _es_blanco(r)]  # los finos de `libres` son todos blancos
    bordes = {id(r) for r in de_color}
    for rect in libres:
        if _es_blanco(rect):
            se_ve = _mismos_lados if _es_ancho(rect) else _se_tocan
            if any(se_ve(rect, color) for color in de_color):
                bordes.add(id(rect))
    if not bordes:
        return dibujadas  # la primera búsqueda ya quitó todo lo que no cuenta
    return _tablas_sin(pagina, fondos - bordes, ajustes)
