"""Protección local del gold set (S0-14, V8 de S0-boot; ADR-007 §12.3).

Escribe en `.claude/settings.local.json` (no se versiona) el bloque que aísla la carpeta de `SECOPILOT_GOLD_DIR`:

- reglas `deny` de Read, Grep, Glob, Edit y Write sobre la carpeta, para las herramientas de archivos de Claude Code,
  que corren fuera del sandbox;
- el sandbox de Bash con `filesystem.denyRead` sobre la carpeta, `failIfUnavailable` (sin sandbox Claude Code no
  arranca) y `allowUnsandboxedCommands: false` (Claude no puede repetir un comando fuera del sandbox);
- lo mínimo para trabajar dentro del sandbox (tercera pasada en el Mac): leer `.env.example` y escribir en la caché
  de uv. Docker queda fuera a propósito: con el socket, un agente podría montar el gold set en un contenedor.
  `make up`, `make humo` y `make down` los lanza una persona (`!make up`) o la CI.

Conserva lo demás que ya tenga el archivo y no duplica entradas. Se ejecuta con `make proteger-gold`, que carga
`SECOPILOT_GOLD_DIR` desde `.env`. No lee ni lista la carpeta: solo comprueba que es una ruta absoluta que existe.
El hook `protect-gold` sigue siendo la primera línea; esto es la garantía validada en el Mac el 2026-12-12.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
HERRAMIENTAS = ("Read", "Grep", "Glob", "Edit", "Write")


def bloque(carpeta: Path) -> dict[str, Any]:
    """Configuración que aísla la carpeta del gold set."""
    regla = f"/{carpeta.as_posix()}/**"  # `//` al principio: ruta absoluta en las reglas de permisos
    return {
        "permissions": {"deny": [f"{h}({regla})" for h in HERRAMIENTAS]},
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "filesystem": {
                "denyRead": [carpeta.as_posix()],
                # El sandbox hereda `Read(./.env.*)` de settings.json, que también tapa .env.example (make lo lee).
                "allowRead": ["./.env.example"],
                # Caché de uv: sin ella `uv run` no puede tomar su cerrojo.
                "allowWrite": ["~/.cache/uv"],
            },
        },
    }


def fusionar(base: dict[str, Any], nuevo: dict[str, Any]) -> dict[str, Any]:
    """Une `nuevo` en `base`: mapas recursivos, listas sin duplicados y escalares de `nuevo`."""
    resultado = dict(base)
    for clave, valor in nuevo.items():
        actual = resultado.get(clave)
        if isinstance(valor, dict) and isinstance(actual, dict):
            resultado[clave] = fusionar(actual, valor)
        elif isinstance(valor, list) and isinstance(actual, list):
            resultado[clave] = actual + [v for v in valor if v not in actual]
        else:
            resultado[clave] = valor
    return resultado


def carpeta_del_gold(valor: str | None) -> Path:
    """Ruta absoluta y existente; si no, termina con un mensaje claro."""
    if not valor:
        sys.exit("SECOPILOT_GOLD_DIR está vacía: ponla en tu .env con la ruta absoluta del gold set")
    carpeta = Path(valor).expanduser()
    if not carpeta.is_absolute():
        sys.exit("SECOPILOT_GOLD_DIR debe ser una ruta absoluta")
    if not carpeta.is_dir():
        sys.exit("SECOPILOT_GOLD_DIR no es una carpeta de esta máquina")
    if carpeta.resolve().is_relative_to(RAIZ.resolve()):
        sys.exit("el gold set vive fuera del repositorio (ADR-007 §12.3)")
    return carpeta.resolve()


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ajustes", type=Path, default=RAIZ / ".claude" / "settings.local.json")
    args = parser.parse_args(argv)
    carpeta = carpeta_del_gold(os.environ.get("SECOPILOT_GOLD_DIR"))
    actual: dict[str, Any] = json.loads(args.ajustes.read_text(encoding="utf-8")) if args.ajustes.exists() else {}
    args.ajustes.parent.mkdir(parents=True, exist_ok=True)
    args.ajustes.write_text(json.dumps(fusionar(actual, bloque(carpeta)), indent=2, ensure_ascii=False) + "\n")
    print(f"{args.ajustes.name}: sandbox de Bash activo y lectura denegada sobre la carpeta del gold set")  # noqa: T201
    print("Reinicia Claude Code y comprueba con /sandbox que el modo está activo.")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
