"""Utilidades de los hooks de la factory (ADR-007 §10.2). Solo biblioteca estándar.

- El perfil `.factory/profile.yaml` es la fuente única de rutas protegidas (nunca una lista propia).
- Cada ruta se normaliza relativa a la raíz del worktree que la contiene: `.worktrees/<lote>/` o el checkout principal.
- Un hook bloquea con exit 2 y el motivo en stderr, que Claude Code devuelve al agente.
"""

from __future__ import annotations

import json
import os
import re
import sys
from functools import cache
from pathlib import Path
from typing import Any, NoReturn

RAIZ = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2]).resolve()


def entrada() -> dict[str, Any]:
    """JSON que Claude Code pasa al hook por stdin."""
    datos: dict[str, Any] = json.loads(sys.stdin.read() or "{}")
    return datos


def bloquear(motivo: str) -> NoReturn:
    """Exit 2: Claude Code bloquea la llamada y muestra el motivo al agente."""
    print(f"[factory] {motivo}", file=sys.stderr)  # noqa: T201
    sys.exit(2)


def _valor(texto: str) -> Any:
    texto = texto.split(" #", 1)[0].strip()
    if texto.startswith("[") and texto.endswith("]"):
        return [_valor(x) for x in texto[1:-1].split(",") if x.strip()]
    if len(texto) >= 2 and texto[0] == texto[-1] and texto[0] in "'\"":
        return texto[1:-1]
    if texto in {"true", "false"}:
        return texto == "true"
    for tipo in (int, float):
        try:
            return tipo(texto)
        except ValueError:
            pass
    return texto


@cache
def perfil() -> dict[str, Any]:
    """Lee el subconjunto de YAML que usa el perfil: escalares, listas y mapas de un nivel.

    Sin PyYAML, porque los hooks corren con el python3 del sistema. tools/tests comprueba que el resultado
    coincide con yaml.safe_load para el perfil real.
    """
    datos: dict[str, Any] = {}
    clave = ""
    for linea in (RAIZ / ".factory" / "profile.yaml").read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.lstrip().startswith("#"):
            continue
        if not linea.startswith(" "):
            clave, _, resto = linea.partition(":")
            resto = _valor(resto)
            datos[clave] = resto if resto != "" else None
            continue
        contenido = linea.strip()
        if contenido.startswith("- "):
            if not isinstance(datos.get(clave), list):
                datos[clave] = []
            datos[clave].append(_valor(contenido[2:]))
        else:
            sub, _, resto = contenido.partition(":")
            if not isinstance(datos.get(clave), dict):
                datos[clave] = {}
            datos[clave][sub.strip()] = _valor(resto)
    return datos


@cache
def _regex_glob(patron: str) -> re.Pattern[str]:
    partes = []
    i = 0
    while i < len(patron):
        if patron.startswith("**/", i):
            partes.append("(?:.*/)?")
            i += 3
        elif patron.startswith("**", i):
            partes.append(".*")
            i += 2
        elif patron[i] == "*":
            partes.append("[^/]*")
            i += 1
        elif patron[i] == "?":
            partes.append("[^/]")
            i += 1
        else:
            partes.append(re.escape(patron[i]))
            i += 1
    return re.compile("".join(partes) + r"\Z")


def coincide(ruta: str, patrones: list[str]) -> bool:
    """¿La ruta (relativa, con /) coincide con algún glob? `**` cruza carpetas; `*` no."""
    return any(_regex_glob(p).match(ruta) for p in patrones)


def ubicar(ruta: str, cwd: str | None = None) -> tuple[Path | None, str]:
    """(raíz del worktree del lote o None si es el checkout principal, ruta relativa a esa raíz)."""
    p = Path(ruta)
    if not p.is_absolute():
        p = Path(cwd or os.getcwd()) / p
    p = Path(os.path.normpath(p))
    try:
        relativa = p.relative_to(RAIZ)
    except ValueError:
        return None, p.as_posix()
    partes = relativa.parts
    if len(partes) >= 2 and partes[0] == ".worktrees":
        return RAIZ / ".worktrees" / partes[1], Path(*partes[2:]).as_posix() if len(partes) > 2 else ""
    return None, relativa.as_posix()


def dentro_de_raiz(ruta: str, cwd: str | None = None) -> bool:
    """¿La ruta cae dentro del repositorio (checkout principal o un worktree)?"""
    p = Path(ruta)
    if not p.is_absolute():
        p = Path(cwd or os.getcwd()) / p
    try:
        Path(os.path.normpath(p)).relative_to(RAIZ)
    except ValueError:
        return False
    return True
