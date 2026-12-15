"""Huellas de `prompts/` (ADR-009 §4.4): una sola función para la API, el worker, el harness y el manifiesto."""

import hashlib
from pathlib import Path


def _sha256_lf(ruta: Path) -> str:
    """SHA-256 del archivo con finales de línea LF."""
    return hashlib.sha256(ruta.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def huella_prompts(directorio: Path) -> str:
    """SHA-256 de las líneas «ruta, byte nulo, sha256, salto de línea» de cada archivo de `directorio`, por ruta."""
    archivos = sorted(
        (ruta.relative_to(directorio).as_posix(), ruta) for ruta in directorio.rglob("*") if ruta.is_file()
    )
    lineas = "".join(f"{nombre}\0{_sha256_lf(ruta)}\n" for nombre, ruta in archivos)
    return hashlib.sha256(lineas.encode()).hexdigest()


def huella_archivo(ruta: Path) -> str | None:
    """SHA-256 del archivo con finales LF, o `None` si no existe."""
    return _sha256_lf(ruta) if ruta.is_file() else None
