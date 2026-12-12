"""Acuerdo entre anotadores del piloto S0-08 (PRD §7.1 y §7.2).

Lee las dos anotaciones a ciegas de la carpeta local del gold set y da el F1
entre anotadores sobre la extracción, la kappa de Cohen sobre los estados, el
acuerdo en tipo, categoría y subsanable, los minutos por requisito y la
proyección de horas para cuatro tamaños de gold set.

No imprime texto de los documentos ni datos de la empresa: solo cifras e
identificadores de requisito, así que su salida puede ir a
``eval/piloto/resultado.md``.

Uso (lo lanza un ingeniero)::

    python eval/piloto/acuerdo.py
    python eval/piloto/acuerdo.py --a ruta/a.json --b ruta/b.json --salida eval/piloto/resultado.md

Sin argumentos lee ``$SECOPILOT_GOLD_DIR/piloto/anotador-a.json`` y
``anotador-b.json``. El formato está en ``eval/guia-anotacion.md`` §7.
Solo usa la biblioteca estándar.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

UMBRAL_SOLAPAMIENTO = 0.5
UMBRAL_KAPPA = 0.7
DOBLE_ANOTACION = 0.15

# (nombre, requisitos, pares requisito-perfil), PRD §7.1 y EBI-73.
TAMANOS: tuple[tuple[str, int, int], ...] = (
    ("Ampliado", 350, 600),
    ("Mínimo del PRD", 300, 500),
    ("Reducido", 200, 300),
    ("Piloto", 120, 180),
)


@dataclass(frozen=True)
class Requisito:
    """Un requisito anotado. El texto solo se usa para emparejar."""

    id: str
    pagina: int
    texto: str
    tipo: str
    categoria: str
    subsanable: str
    estado: str


@dataclass(frozen=True)
class Anotacion:
    """La anotación completa de un ingeniero."""

    anotador: str
    minutos_extraccion: float
    minutos_estado: float
    requisitos: tuple[Requisito, ...]


def _normalizar(texto: str) -> list[str]:
    sin_tildes = unicodedata.normalize("NFKD", texto.lower())
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return re.findall(r"\w+", sin_tildes)


def solapamiento(a: str, b: str) -> float:
    """Palabras comunes sobre las del texto más largo (0 a 1)."""
    pa, pb = Counter(_normalizar(a)), Counter(_normalizar(b))
    mayor = max(sum(pa.values()), sum(pb.values()))
    if mayor == 0:
        return 0.0
    return sum((pa & pb).values()) / mayor


def emparejar(a: tuple[Requisito, ...], b: tuple[Requisito, ...]) -> list[tuple[Requisito, Requisito]]:
    """Empareja uno a uno: misma página y solapamiento ≥ 0,5, el mayor primero."""
    candidatos = [
        (solapamiento(ra.texto, rb.texto), i, j)
        for i, ra in enumerate(a)
        for j, rb in enumerate(b)
        if ra.pagina == rb.pagina
    ]
    candidatos = [c for c in candidatos if c[0] >= UMBRAL_SOLAPAMIENTO]
    candidatos.sort(key=lambda c: (-c[0], c[1], c[2]))
    usados_a: set[int] = set()
    usados_b: set[int] = set()
    pares: list[tuple[Requisito, Requisito]] = []
    for _, i, j in candidatos:
        if i in usados_a or j in usados_b:
            continue
        usados_a.add(i)
        usados_b.add(j)
        pares.append((a[i], b[j]))
    return pares


def kappa(etiquetas_a: list[str], etiquetas_b: list[str]) -> float | None:
    """Kappa de Cohen. None si no hay pares o el azar ya explica todo."""
    n = len(etiquetas_a)
    if n == 0 or n != len(etiquetas_b):
        return None
    observado = sum(x == y for x, y in zip(etiquetas_a, etiquetas_b, strict=True)) / n
    ca, cb = Counter(etiquetas_a), Counter(etiquetas_b)
    esperado = sum(ca[k] * cb[k] for k in ca) / (n * n)
    if esperado == 1:
        return None
    return (observado - esperado) / (1 - esperado)


def acuerdo(pares: list[tuple[Requisito, Requisito]], campo: str) -> float | None:
    """Proporción de pares con el mismo valor en el campo."""
    if not pares:
        return None
    iguales: int = sum(getattr(x, campo) == getattr(y, campo) for x, y in pares)
    return iguales / len(pares)


def leer(ruta: Path) -> Anotacion:
    """Lee y valida un archivo de anotación."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    requisitos = tuple(
        Requisito(
            id=str(r["id"]),
            pagina=int(r["pagina"]),
            texto=str(r["texto"]),
            tipo=str(r["tipo"]),
            categoria=str(r["categoria"]),
            subsanable=str(r["subsanable"]),
            estado=str(r["estado"]),
        )
        for r in datos["requisitos"]
    )
    ids = [r.id for r in requisitos]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{ruta.name}: hay ids de requisito repetidos")
    return Anotacion(
        anotador=str(datos["anotador"]),
        minutos_extraccion=float(datos["minutos_extraccion"]),
        minutos_estado=float(datos["minutos_estado"]),
        requisitos=requisitos,
    )


def _fmt(valor: float | None, decimales: int = 2) -> str:
    return "—" if valor is None else f"{valor:.{decimales}f}".replace(".", ",")


def informe(a: Anotacion, b: Anotacion) -> str:
    """Resultado agregado en Markdown, sin texto de documentos."""
    pares = emparejar(a.requisitos, b.requisitos)
    na, nb, m = len(a.requisitos), len(b.requisitos), len(pares)
    precision = m / nb if nb else None
    recall = m / na if na else None
    f1 = 2 * m / (na + nb) if na + nb else None
    k = kappa([x.estado for x, _ in pares], [y.estado for _, y in pares])

    lineas = [
        "# Piloto de anotación · resultado (S0-08)",
        "",
        "Generado por `python eval/piloto/acuerdo.py`. Solo cifras: sin texto de los documentos ni datos de la empresa.",
        "",
        "## Acuerdo",
        "",
        "| Medida | Valor |",
        "|---|---|",
        f"| Requisitos de {a.anotador} / de {b.anotador} | {na} / {nb} |",
        f"| Emparejados (misma página, solapamiento ≥ 0,5) | {m} |",
        f"| F1 entre anotadores sobre la extracción | {_fmt(f1)} |",
        f"| Precisión / recall de {b.anotador} frente a {a.anotador} | {_fmt(precision)} / {_fmt(recall)} |",
        f"| Kappa de Cohen sobre los estados | {_fmt(k)} |",
        f"| Acuerdo en tipo | {_fmt(acuerdo(pares, 'tipo'))} |",
        f"| Acuerdo en categoría | {_fmt(acuerdo(pares, 'categoria'))} |",
        f"| Acuerdo en subsanable | {_fmt(acuerdo(pares, 'subsanable'))} |",
        "",
    ]
    if k is not None and k >= UMBRAL_KAPPA:
        lineas.append(f"Puerta: kappa ≥ {_fmt(UMBRAL_KAPPA, 1)}, **se cumple**.")
    else:
        lineas.append(
            f"Puerta: kappa < {_fmt(UMBRAL_KAPPA, 1)} o sin calcular. Se revisa la guía y se reanota (PRD §7.2): "
            "anotar abajo la lista de cambios."
        )
    sin_par_a = sorted({r.id for r in a.requisitos} - {x.id for x, _ in pares})
    sin_par_b = sorted({r.id for r in b.requisitos} - {y.id for _, y in pares})
    discrepan = sorted(f"{x.id}/{y.id}" for x, y in pares if x.estado != y.estado)
    lineas += [
        "",
        "Para resolver las discrepancias (solo identificadores):",
        "",
        f"- Sin pareja en {a.anotador}: {', '.join(sin_par_a) or 'ninguno'}",
        f"- Sin pareja en {b.anotador}: {', '.join(sin_par_b) or 'ninguno'}",
        f"- Estado distinto: {', '.join(discrepan) or 'ninguno'}",
        "",
        "## Minutos",
        "",
        "| Anotador | Extracción por requisito | Estado por par | Total |",
        "|---|---|---|---|",
    ]
    ritmos = []
    for an in (a, b):
        n = len(an.requisitos)
        ext = an.minutos_extraccion / n if n else None
        est = an.minutos_estado / n if n else None
        if ext is not None and est is not None:
            ritmos.append((ext, est))
        total = an.minutos_extraccion + an.minutos_estado
        lineas.append(f"| {an.anotador} | {_fmt(ext)} | {_fmt(est)} | {_fmt(total, 0)} |")
    lineas += [
        "",
        "## Proyección de horas",
        "",
        "Con la media de los dos anotadores. La doble anotación a ciegas suma el "
        f"{int(DOBLE_ANOTACION * 100)} % de los pares (mínimo del PRD).",
        "",
        "| Tamaño | Requisitos | Pares | Horas | Con doble anotación |",
        "|---|---|---|---|---|",
    ]
    if ritmos:
        ext = sum(r[0] for r in ritmos) / len(ritmos)
        est = sum(r[1] for r in ritmos) / len(ritmos)
        for nombre, req, prs in TAMANOS:
            horas = (req * ext + prs * est) / 60
            doble = horas + prs * DOBLE_ANOTACION * (ext + est) / 60
            lineas.append(f"| {nombre} | {req} | {prs} | {_fmt(horas, 1)} | {_fmt(doble, 1)} |")
    lineas += [
        "",
        "## Reglas del §5 que resultaron ambiguas",
        "",
        "- (las anotan los ingenieros al resolver las discrepancias)",
        "",
    ]
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--a", type=Path)
    parser.add_argument("--b", type=Path)
    parser.add_argument("--salida", type=Path, help="escribe el Markdown aquí además de imprimirlo")
    args = parser.parse_args(argv)
    if args.a is None or args.b is None:
        gold = os.environ.get("SECOPILOT_GOLD_DIR")
        if not gold:
            parser.error("falta SECOPILOT_GOLD_DIR o --a y --b")
        base = Path(gold) / "piloto"
        args.a = args.a or base / "anotador-a.json"
        args.b = args.b or base / "anotador-b.json"
    texto = informe(leer(args.a), leer(args.b))
    print(texto)  # noqa: T201
    if args.salida:
        args.salida.write_text(texto, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
