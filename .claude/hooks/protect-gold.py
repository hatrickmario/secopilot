#!/usr/bin/env python3
"""Hook protect-gold (PreToolUse: todas las herramientas). ADR-007 §10.2 y §12.3.

Ningún agente lee el gold set, ni el completo (carpeta local de `SECOPILOT_GOLD_DIR`) ni el público
(`eval/gold-publico/`). Bloquea la llamada si:
- una ruta o patrón de la entrada (`file_path`, `path`, `notebook_path`, `pattern`, `glob`) cae en esas carpetas o
  coincide con los patrones de nombre del perfil;
- un comando de Bash o una entrada de una herramienta MCP menciona esas carpetas (también por su nombre, como
  componente de una ruta relativa), los patrones o la variable `SECOPILOT_GOLD_DIR` (que la expandiría).

Límite conocido (V8): un comando que construye la ruta en tiempo de ejecución (`$(ls -d /tmp/g*o)`, `find … -exec`)
no se puede detectar leyendo el texto. Esa vía solo la cierra el aislamiento del sistema de archivos.
El texto que se escribe con Edit/Write no se revisa: documentar la variable no es leer la carpeta.
Se completa con las reglas `deny` de `.claude/settings.local.json` (no versionado; ver .claude/README.md).
"""

import fnmatch
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import RAIZ, bloquear, entrada, perfil

CAMPOS_RUTA = ("file_path", "path", "notebook_path", "pattern", "glob")


def carpeta_gold(variable: str) -> str | None:
    """Ruta de la carpeta local: variable de entorno o, si no está, el .env del checkout principal."""
    valor = os.environ.get(variable)
    env = RAIZ / ".env"
    try:
        lineas = env.read_text(encoding="utf-8").splitlines() if not valor and env.is_file() else []
    except OSError:  # dentro del sandbox de Bash (pruebas de tools/) el .env no se puede leer
        lineas = []
    for linea in lineas:
        clave, _, resto = linea.partition("=")
        if clave.strip() == variable:
            valor = resto.strip().strip("'\"")
    if not valor:
        return None
    return os.path.normpath(os.path.expanduser(valor))


def motivo(datos: dict[str, Any], conf: dict[str, Any]) -> str | None:
    """Por qué la llamada toca el gold set, o None."""
    gold = conf["golden_set"]
    variable = gold["path_env"]
    publico = gold["public_dir"].rstrip("/")
    patrones = gold["file_patterns"]
    carpeta = carpeta_gold(variable)
    herramienta = datos.get("tool_name", "")
    ti = datos.get("tool_input") or {}

    textos = [str(ti.get(c)) for c in CAMPOS_RUTA if ti.get(c)]
    if herramienta == "Bash" or herramienta.startswith("mcp__"):
        textos.append(json.dumps(ti, ensure_ascii=False))
        if any(variable in t for t in textos):
            return f"el comando usa {variable}: la carpeta del gold set no la lee ningún agente"
    for texto in textos:
        if carpeta and (carpeta in texto or carpeta in os.path.normpath(texto)):
            return "la llamada apunta a la carpeta local del gold set"
        if publico in texto:
            return f"{publico}/ es el gold set público: los agentes no lo leen, para no sobreajustarse"
        nombre_carpeta = os.path.basename(carpeta) if carpeta else None
        for palabra in re.split(r"[\s'\"=:,;|&()<>`$]+", texto):
            for parte in (p for p in palabra.split("/") if p):
                if parte == nombre_carpeta:
                    return "la llamada apunta a la carpeta local del gold set"
                if any(fnmatch.fnmatch(parte, p) for p in patrones):
                    return f"{parte} coincide con los patrones del gold set ({', '.join(patrones)})"
    return None


def main() -> None:
    """Punto de entrada."""
    razon = motivo(entrada(), perfil())
    if razon:
        bloquear(f"{razon}. Los agentes solo reciben métricas agregadas (§12.3).")


if __name__ == "__main__":
    main()
