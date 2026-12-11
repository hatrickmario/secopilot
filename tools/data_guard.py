"""Check data-guard (ADR-007 §9.1): ningún documento real entra en el repositorio.

- Un documento (extensiones de `document_extensions` del perfil) solo entra si es sintético `SINT-` en una de las
  `synthetic_dirs`, o si está en el gold set público (`golden_set.public_dir`).
- Ningún archivo casa con los patrones del gold set completo (`golden_set.file_patterns`).
- Los manifiestos de `golden_set.runs_dir` son JSON sin texto de documentos: ningún valor de texto supera
  `LONGITUD_MAXIMA` caracteres (heurística).

Uso: python tools/data_guard.py --repo <checkout del PR> --base <sha> --cabeza <sha>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import archivos_cambiados, coincide, fallar, perfil

LONGITUD_MAXIMA = 200


def _textos(valor: Any) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return [t for v in valor.values() for t in _textos(v)] + [k for k in valor if isinstance(k, str)]
    if isinstance(valor, list):
        return [t for v in valor for t in _textos(v)]
    return []


def revisar(archivos: list[str], repo: Path, conf: dict[str, Any]) -> list[str]:
    """Errores de data-guard para los archivos cambiados que siguen existiendo en el PR."""
    errores = []
    extensiones = {e.lower() for e in conf["document_extensions"]}
    gold = conf["golden_set"]
    publico = gold["public_dir"].rstrip("/") + "/**"
    corridas = gold["runs_dir"].rstrip("/") + "/**"
    for ruta in archivos:
        if not (repo / ruta).exists():
            continue  # borrado
        nombre = PurePosixPath(ruta).name
        extension = PurePosixPath(ruta).suffix.lower().lstrip(".")
        if coincide(nombre, gold["file_patterns"]) or coincide(ruta, gold["file_patterns"]):
            errores.append(f"{ruta}: casa con un patrón del gold set completo, que nunca entra en el repositorio")
            continue
        if extension in extensiones:
            sintetico = nombre.startswith("SINT-") and coincide(ruta, conf["synthetic_dirs"])
            if not (sintetico or coincide(ruta, [publico])):
                errores.append(
                    f"{ruta}: documento .{extension} fuera de lo permitido. Solo entran sintéticos SINT- en "
                    f"{', '.join(conf['synthetic_dirs'])} y documentos del gold set público en {gold['public_dir']}/"
                )
            continue
        if coincide(ruta, [corridas]) and nombre != "README.md":
            if extension != "json":
                errores.append(f"{ruta}: los manifiestos de {gold['runs_dir']}/ son JSON")
                continue
            try:
                datos = json.loads((repo / ruta).read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                errores.append(f"{ruta}: JSON inválido ({error})")
                continue
            largos = [t for t in _textos(datos) if len(t) > LONGITUD_MAXIMA]
            if largos:
                errores.append(
                    f"{ruta}: {len(largos)} valores de texto de más de {LONGITUD_MAXIMA} caracteres; "
                    "un manifiesto no puede llevar texto de documentos"
                )
    return errores


def main() -> int:
    """Punto de entrada."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--cabeza", required=True)
    args = parser.parse_args()
    archivos = archivos_cambiados(args.repo, args.base, args.cabeza)
    return fallar(revisar(archivos, args.repo, perfil()), "data-guard")


if __name__ == "__main__":
    sys.exit(main())
