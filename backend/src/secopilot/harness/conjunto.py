"""Los procesos de una partición del gold set (EBI-102): su anotación y los documentos de cada uno.

Recibe la carpeta del gold set de quien lo llama; este módulo no sabe dónde está.
"""

from dataclasses import dataclass
from pathlib import Path

CARPETA_PLIEGOS = "1-Pliegos"
IGNORADOS = frozenset({"desktop.ini"})


@dataclass(frozen=True)
class ProcesoGold:
    codigo: str
    gold: Path
    documentos: list[Path]


def _visible(relativa: Path) -> bool:
    return relativa.name.lower() not in IGNORADOS and not any(parte.startswith(".") for parte in relativa.parts)


def _documentos(carpeta: Path) -> list[Path]:
    archivos = (r for r in carpeta.rglob("*") if r.is_file() and _visible(r.relative_to(carpeta)))
    return sorted(archivos, key=lambda r: r.relative_to(carpeta).as_posix())


def carpeta_de_pliegos(proceso: ProcesoGold) -> Path:
    """La carpeta del proceso; su anotación está en `<raíz>/<conjunto>/anotaciones/`."""
    return proceso.gold.parents[2] / proceso.codigo / CARPETA_PLIEGOS


def procesos_de(raiz: Path, conjunto: str) -> list[ProcesoGold]:
    """Los procesos anotados en `<conjunto>/anotaciones/`, por código; los archivos con `__` son pares y no cuentan."""
    anotaciones = sorted((raiz / conjunto / "anotaciones").glob("*.json"), key=lambda r: r.stem)
    return [
        ProcesoGold(ruta.stem, ruta, _documentos(raiz / ruta.stem / CARPETA_PLIEGOS))
        for ruta in anotaciones
        if "__" not in ruta.name
    ]
