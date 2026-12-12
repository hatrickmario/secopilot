"""Utilidades comunes de los scripts de las compuertas de la factory (ADR-007 §9.1).

Los scripts se ejecutan desde la rama base (master), nunca desde la rama del PR, y leen el PR en un checkout
aparte (--repo). Solo usan la biblioteca estándar y PyYAML (del uv.lock del backend).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

RAIZ_BASE = Path(__file__).resolve().parents[1]

RAMA_HISTORIA = re.compile(r"^(?P<linear>[A-Z][A-Z0-9]*-\d+)/(?P<change>[a-z0-9][a-z0-9-]*)$")
RAMA_PLANNING = re.compile(r"^planning/S[0-9][0-9a-z-]*$")
RAMA_CIERRE = re.compile(r"^close/S[0-9][0-9a-z-]*$")
RAMA_FACTORY = re.compile(r"^factory/[a-z0-9][a-z0-9-]*$")


def perfil(raiz: Path = RAIZ_BASE) -> dict[str, Any]:
    """Lee .factory/profile.yaml de la rama base."""
    datos: dict[str, Any] = yaml.safe_load((raiz / ".factory" / "profile.yaml").read_text(encoding="utf-8"))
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
    return re.compile("^" + "".join(partes) + "$")


def coincide(ruta: str, patrones: list[str]) -> bool:
    """True si la ruta (relativa, con /) casa con algún glob (`**` cruza directorios, `*` no)."""
    return any(_regex_glob(p).match(ruta) for p in patrones)


def tipo_de_pr(rama: str) -> str:
    """historia, planning, cierre, factory o desconocido, según el prefijo de la rama (ADR-007 §8.4)."""
    if RAMA_HISTORIA.match(rama):
        return "historia"
    if RAMA_PLANNING.match(rama):
        return "planning"
    if RAMA_CIERRE.match(rama):
        return "cierre"
    if RAMA_FACTORY.match(rama):
        return "factory"
    return "desconocido"


def git(repo: Path, *args: str) -> str:
    """Ejecuta git en el checkout del PR y devuelve la salida."""
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607


def archivos_cambiados(repo: Path, base: str, cabeza: str) -> list[str]:
    """Archivos añadidos, modificados, renombrados o borrados entre la base y la cabeza del PR."""
    return [linea for linea in git(repo, "diff", "--name-only", f"{base}...{cabeza}").splitlines() if linea]


@dataclass
class Commit:
    """Un commit del PR con sus trailers y archivos."""

    sha: str
    mensaje: str
    archivos: list[str] = field(default_factory=list)

    def trailers(self) -> dict[str, str]:
        """Trailers `Clave: valor` del final del mensaje."""
        salida: dict[str, str] = {}
        for linea in self.mensaje.strip().splitlines()[::-1]:
            m = re.match(r"^([A-Za-z][A-Za-z-]*): (.+)$", linea.strip())
            if not m:
                if linea.strip():
                    break
                continue
            salida.setdefault(m.group(1), m.group(2).strip())
        return salida


def commits(repo: Path, base: str, cabeza: str) -> list[Commit]:
    """Commits del PR en orden cronológico, sin merges."""
    crudo = git(repo, "log", "--no-merges", "--reverse", "--format=%H%x00%B%x1e", f"{base}..{cabeza}")
    lista = []
    for bloque in crudo.split("\x1e"):
        if not bloque.strip():
            continue
        sha, mensaje = bloque.strip("\n").split("\x00", 1)
        archivos = [a for a in git(repo, "show", "--name-only", "--format=", sha).splitlines() if a]
        lista.append(Commit(sha=sha, mensaje=mensaje, archivos=archivos))
    return lista


@dataclass
class ContextoPr:
    """Lo que los checks necesitan del evento de GitHub."""

    numero: int
    rama: str
    autor: str
    cuerpo: str
    etiquetas: list[str]
    base_sha: str
    cabeza_sha: str
    repositorio: str


def contexto_pr(ruta_evento: str | None = None, *, refrescar: bool | None = None) -> ContextoPr:
    """Lee el evento pull_request de GITHUB_EVENT_PATH.

    La descripción y las etiquetas se vuelven a pedir a la API (si hay GITHUB_TOKEN): el evento es una foto del
    momento en que se disparó, y un «Re-run» la reutiliza. Así un relanzamiento ve la etiqueta y el texto actuales.
    """
    evento = json.loads(Path(ruta_evento or os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pr = evento["pull_request"]
    repositorio = evento["repository"]["full_name"]
    if refrescar if refrescar is not None else bool(os.environ.get("GITHUB_TOKEN")):
        pr = {**pr, **api_github(f"/repos/{repositorio}/pulls/{pr['number']}")}
    return ContextoPr(
        numero=pr["number"],
        rama=pr["head"]["ref"],
        autor=pr["user"]["login"],
        cuerpo=pr.get("body") or "",
        etiquetas=[e["name"] for e in pr.get("labels", [])],
        base_sha=evento["pull_request"]["base"]["sha"],
        cabeza_sha=evento["pull_request"]["head"]["sha"],
        repositorio=repositorio,
    )


def api_github(ruta: str) -> Any:
    """GET a la API REST de GitHub con el GITHUB_TOKEN del workflow."""
    peticion = urllib.request.Request(
        f"https://api.github.com{ruta}",
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:  # noqa: S310
        return json.load(respuesta)


def quien_puso_etiqueta(ctx: ContextoPr, etiqueta: str) -> str | None:
    """Login de quien puso por última vez la etiqueta, si sigue puesta (V9)."""
    if etiqueta not in ctx.etiquetas:
        return None
    actor = None
    pagina = 1
    while True:
        eventos = api_github(f"/repos/{ctx.repositorio}/issues/{ctx.numero}/events?per_page=100&page={pagina}")
        for e in eventos:
            if e.get("event") == "labeled" and e.get("label", {}).get("name") == etiqueta:
                actor = e["actor"]["login"]
        if len(eventos) < 100:
            return actor
        pagina += 1


SECCION_SOLO = "## Aprobación en solitario"
MOTIVO_MINIMO = 20


def motivo_en_solitario(texto: str) -> str | None:
    """Motivo tras el título «Aprobación en solitario» (con o sin `## `), o None si falta o es corto.

    Normaliza a NFC: en macOS la «ó» suele llegar descompuesta (o + acento combinable).
    """
    texto = unicodedata.normalize("NFC", texto)
    bloque = re.search(
        r"^(?:##\s*)?Aprobaci[oó]n en solitario:?[ \t]*\n?(.*?)(?=^## |\Z)",
        texto,
        flags=re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    if not bloque:
        return None
    motivo = re.sub(r"<!--.*?-->", "", bloque.group(1), flags=re.DOTALL).strip()
    return motivo if len(motivo) >= MOTIVO_MINIMO else None


def motivo_del_autor(ctx: ContextoPr) -> str | None:
    """Motivo en el cuerpo del PR o en un comentario del propio autor."""
    motivo = motivo_en_solitario(ctx.cuerpo)
    if motivo:
        return motivo
    pagina = 1
    while True:
        comentarios = api_github(f"/repos/{ctx.repositorio}/issues/{ctx.numero}/comments?per_page=100&page={pagina}")
        for c in comentarios:
            if c.get("user", {}).get("login") == ctx.autor:
                motivo = motivo_en_solitario(c.get("body") or "")
                if motivo:
                    return motivo
        if len(comentarios) < 100:
            return None
        pagina += 1


def aprobacion_valida(ctx: ContextoPr, conf: dict[str, Any] | None = None) -> tuple[bool, str]:
    """hitl-approved del aprobador, o del propio autor con la excepción en solitario (ADR-007 §5.3 y §5.3.1).

    La excepción solo vale si el perfil de la rama base la habilita, el autor está en `hitl_solo.ingenieros`
    y el cuerpo del PR o un comentario del autor trae «Aprobación en solitario» con el motivo. Queda como aviso en la CI
    y el traceability-auditor la lista en el close.
    """
    actor = quien_puso_etiqueta(ctx, "hitl-approved")
    if actor is None:
        return False, "falta la etiqueta hitl-approved"
    if actor != ctx.autor:
        return True, f"hitl-approved puesta por {actor}"
    solo = (conf if conf is not None else perfil()).get("hitl_solo") or {}
    if not solo.get("habilitado"):
        return False, f"hitl-approved la puso el propio autor del PR ({actor}); debe ponerla el otro ingeniero"
    if actor not in (solo.get("ingenieros") or []):
        return False, f"hitl-approved la puso el autor ({actor}), que no está en hitl_solo.ingenieros del perfil"
    if motivo_del_autor(ctx) is None:
        return False, (
            f"hitl-approved la puso el propio autor ({actor}); para aprobar en solitario escribe en el cuerpo del PR o en un comentario tuyo "
            f"`{SECCION_SOLO}` y el motivo (al menos {MOTIVO_MINIMO} caracteres)"
        )
    print(f"::warning::Aprobación en solitario de {actor} (ADR-007 §5.3.1); se revisa en el close.")  # noqa: T201
    return True, f"hitl-approved puesta por el autor {actor} con aprobación en solitario"


def fallar(errores: list[str], nombre: str) -> int:
    """Imprime el resultado del check y devuelve el código de salida."""
    if errores:
        print(f"{nombre}: FALLA")  # noqa: T201
        for e in errores:
            print(f"  - {e}")  # noqa: T201
        return 1
    print(f"{nombre}: OK")  # noqa: T201
    return 0
