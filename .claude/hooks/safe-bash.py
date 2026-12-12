#!/usr/bin/env python3
"""Hook safe-bash (PreToolUse: Bash). ADR-007 §10.2 y §5.3.

Bloquea:
- cualquier push forzado (`--force`, `-f`, `--force-with-lease`, `+refspec`) y los pushes a `master`;
- `--no-verify`;
- añadir la etiqueta `hitl-approved` (la pone el aprobador, nunca un agente);
- escribir la sección `## Aprobación en solitario` en un PR (la escribe el ingeniero, ADR-007 §5.3.1);
- `gh pr merge` de un PR que toca rutas protegidas, o cuyo diff no se puede leer;
- escrituras con redirección, `tee`, `cp`, `mv` o `sed -i` sobre rutas protegidas dentro de `.worktrees/`;
- en un subagente de la factory (`agent_type` con definición en `.claude/agents/`), todo comando que no empiece por
  uno de los prefijos `Bash(<prefijo>:*)` de su campo `tools` (V5: ese campo no restringe Bash por sí solo).

Es una primera línea: la garantía es la CI (protected-diff) y la protección de rama.
"""

import json
import re
import shlex
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import RAIZ, bloquear, coincide, entrada, perfil, ubicar

SEPARADORES = re.compile(r"\|\||&&|[;|\n]")
# Lo que deja ejecutar otro comando dentro de uno permitido: sustitución, subshell o proceso.
ANIDADO = re.compile(r"\$\(|`|<\(|>\(")


def _tokens(segmento: str) -> list[str]:
    try:
        return shlex.split(segmento, comments=True)
    except ValueError:
        return segmento.split()


def revisar_push(t: list[str]) -> str | None:
    """Push forzado o a master."""
    if len(t) < 2 or t[0] != "git" or "push" not in t:
        return None
    args = t[t.index("push") + 1 :]
    for a in args:
        if a in {"-f", "--force"} or a.startswith(("--force-with-lease", "--force-if-includes")):
            return "push forzado: no hace falta, se usa `gh pr update-branch`"
        if re.match(r"^-[a-zA-Z]*f", a) and not a.startswith("--"):
            return "push forzado: no hace falta, se usa `gh pr update-branch`"
        if a.startswith("+"):
            return "push forzado con `+refspec`"
        destino = a.split(":", 1)[-1]
        if not a.startswith("-") and destino in {"master", "refs/heads/master"}:
            return "push directo a master: todo entra por PR"
    if "--mirror" in args or "--delete" in args or "-d" in args:
        return "push que reescribe o borra ramas remotas"
    return None


def revisar_etiqueta(texto: str) -> str | None:
    """Añadir hitl-approved por cualquier vía: gh pr/issue edit o create, o gh api con escritura sobre labels."""
    if "hitl-approved" not in texto:
        return None
    por_gh = re.search(r"\bgh\s+(pr|issue)\s+(edit|create)\b.*(--add-label|--label|\s-l\s)", texto, re.DOTALL)
    por_api = re.search(r"\bgh\s+api\b.*labels", texto, re.DOTALL) and re.search(
        r"(-X|--method)\s*(POST|PUT|PATCH)|\s-[fF]\s|--field|--raw-field|--input", texto
    )
    if por_gh or por_api:
        return "la etiqueta hitl-approved la pone el aprobador, nunca un agente (§5.3)"
    return None


def revisar_solitario(texto: str) -> str | None:
    """Escribir la sección de aprobación en solitario con gh (pr/issue create o edit, o gh api con escritura)."""
    texto = unicodedata.normalize("NFC", texto)
    if not re.search(r"aprobaci[oó]n en solitario", texto, re.IGNORECASE):
        return None
    por_gh = re.search(r"\bgh\s+(pr|issue)\s+(edit|create|comment)\b", texto)
    por_api = re.search(r"\bgh\s+api\b", texto) and re.search(
        r"(-X|--method)\s*(POST|PUT|PATCH)|\s-[fF]\s|--field|--raw-field|--input", texto
    )
    if por_gh or por_api:
        return "la sección «Aprobación en solitario» la escribe el ingeniero, nunca un agente (ADR-007 §5.3.1)"
    return None


def archivos_del_pr(numero: str) -> list[str] | None:
    """Archivos que cambia el PR, o None si no se pueden leer."""
    r = subprocess.run(  # noqa: S603
        ["gh", "pr", "diff", numero, "--name-only"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    return r.stdout.split() if r.returncode == 0 else None


def revisar_merge(t: list[str]) -> str | None:
    """Solo deja `gh pr merge` de PRs sin rutas protegidas."""
    if t[:3] != ["gh", "pr", "merge"]:
        return None
    numero = next((a for a in t[3:] if not a.startswith("-")), "")
    archivos = archivos_del_pr(numero) if numero else None
    if archivos is None:
        return "no se pudo leer el diff del PR antes de fusionarlo; indica el número del PR"
    protegidos = [a for a in archivos if coincide(a, perfil()["protected_paths"])]
    if protegidos:
        return f"el PR toca rutas protegidas ({protegidos[0]}…): lo fusiona el aprobador con hitl-approved"
    return None


def destinos_de_escritura(segmento: str, t: list[str]) -> list[str]:
    """Rutas que el comando escribiría: redirecciones, tee, cp/mv/install (último argumento) y sed -i."""
    destinos = re.findall(r"(?<![0-9&])>>?\s*([^\s;&|]+)", segmento)
    if not t:
        return destinos
    if t[0] == "tee":
        destinos += [a for a in t[1:] if not a.startswith("-")]
    if t[0] in {"cp", "mv", "install", "rsync", "ln"} and len(t) > 2:
        destinos.append(t[-1])
    if t[0] == "sed" and any(a == "-i" or a.startswith(("-i", "--in-place")) for a in t[1:]):
        destinos += [a for a in t[2:] if not a.startswith("-")][1:]
    if t[0] in {"rm", "truncate", "chmod"}:
        destinos += [a for a in t[1:] if not a.startswith("-")]
    return destinos


def prefijos_del_agente(tipo: str) -> list[str] | None:
    """Prefijos `Bash(<prefijo>:*)` del campo `tools` del agente, o None si no es un agente de la factory."""
    for definicion in sorted((RAIZ / ".claude" / "agents").glob("*.md")):
        cabecera = definicion.read_text(encoding="utf-8").split("---", 2)
        if len(cabecera) < 3:
            continue
        campos = dict(
            linea.split(":", 1) for linea in cabecera[1].splitlines() if ":" in linea and not linea.startswith(" ")
        )
        if campos.get("name", "").strip() != tipo:
            continue
        return [re.sub(r":?\*$", "", p).strip() for p in re.findall(r"Bash\(([^)]*)\)", campos.get("tools", ""))]
    return None


def segmentos_del_agente(comando: str) -> list[list[str]] | None:
    """Comandos simples de una línea de shell, respetando comillas; None si no se puede leer.

    Separan `;`, `|`, `||`, `&&`, `&` y el salto de línea fuera de comillas; `2>&1` y `&>` no separan.
    """
    lexer = shlex.shlex(comando, posix=True, punctuation_chars=";&|<>()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    segmentos: list[list[str]] = [[]]
    try:
        for token in lexer:
            if token and set(token) <= set(";&|\n") and token not in {"&>"}:
                segmentos.append([])
            else:
                segmentos[-1].append(token)
    except ValueError:
        return None
    return [s for s in segmentos if s]


def _empieza_por(tokens: list[str], prefijo: str) -> bool:
    partes = prefijo.split()
    if len(tokens) < len(partes) or tokens[: len(partes) - 1] != partes[:-1]:
        return False
    ultimo, propio = partes[-1], tokens[len(partes) - 1]
    return propio == ultimo or propio.startswith(ultimo if not ultimo[-1].isalnum() else ultimo + "/")


def revisar_agente(comando: str, tipo: str | None) -> str | None:
    """V5: un subagente de la factory solo ejecuta los comandos de su campo `tools`."""
    if not tipo:
        return None
    prefijos = prefijos_del_agente(tipo)
    if prefijos is None:
        return None
    if ANIDADO.search(re.sub(r"'[^']*'", "''", comando)):
        return f"{tipo}: sin sustituciones ni subshells; ejecuta los comandos de tu lista uno a uno"
    segmentos = segmentos_del_agente(comando)
    if segmentos is None:
        return f"{tipo}: comando ilegible (comillas sin cerrar)"
    for tokens in segmentos:
        if "(" in tokens or ")" in tokens:
            return f"{tipo}: sin subshells; ejecuta los comandos de tu lista uno a uno"
        if not any(_empieza_por(tokens, p) for p in prefijos):
            return f"{tipo}: `{' '.join(tokens)[:60]}` no está en los comandos de tu definición (.claude/agents)"
        if any(".." in Path(t).parts for t in tokens):
            return f"{tipo}: `..` saca el comando de las rutas de tu lista"
        interior = _sin_worktree(tokens)
        if interior is not tokens:
            propios = [p for p in prefijos if ".worktrees/" not in p]
            if not any(_empieza_por(interior, p) for p in propios):
                return f"{tipo}: `{' '.join(interior)[:60]}` tampoco se permite dentro del worktree"
    return None


def _sin_worktree(tokens: list[str]) -> list[str]:
    """`git -C .worktrees/<x> …` → `git …` y `uv run --directory .worktrees/<x> …` → `uv run …`.

    Así el worktree no abre la puerta a cualquier subcomando: lo que va detrás también debe estar en la lista.
    """
    if tokens[:2] == ["git", "-C"] and len(tokens) > 2 and tokens[2].startswith(".worktrees/"):
        return ["git", *tokens[3:]]
    if tokens[:3] == ["uv", "run", "--directory"] and len(tokens) > 3 and tokens[3].startswith(".worktrees/"):
        return ["uv", "run", *tokens[4:]]
    return tokens


def main() -> None:
    """Punto de entrada."""
    datos = entrada()
    comando = (datos.get("tool_input") or {}).get("command", "")
    cwd = datos.get("cwd")
    if "--no-verify" in comando:
        bloquear("--no-verify salta los hooks de pre-commit: no se usa")
    motivo = revisar_etiqueta(comando) or revisar_solitario(comando) or revisar_agente(comando, datos.get("agent_type"))
    if motivo:
        bloquear(motivo)
    for segmento in SEPARADORES.split(comando):
        t = _tokens(segmento.strip())
        motivo = revisar_push(t) or revisar_merge(t) if t else None
        if motivo:
            bloquear(motivo)
        for destino in destinos_de_escritura(segmento, t):
            worktree, relativa = ubicar(destino, cwd)
            if worktree is not None and coincide(relativa, perfil()["protected_paths"]):
                bloquear(f"{relativa} es una ruta protegida (HITL-3): un agente del run no la modifica")


if __name__ == "__main__":
    try:
        main()
    except json.JSONDecodeError:
        bloquear("entrada del hook ilegible")
