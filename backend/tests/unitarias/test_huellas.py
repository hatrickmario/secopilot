"""`huella_prompts` (ADR-009 §4.4): la misma para la API, el worker, el harness y el manifiesto."""

import hashlib
from pathlib import Path

from secopilot.contrato import huella_archivo, huella_prompts
from secopilot.ia.umbrales import RUTA_UMBRALES


def _sha(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def test_la_huella_es_el_sha256_de_las_lineas_ordenadas_por_ruta(tmp_path: Path) -> None:
    (tmp_path / "b.txt").write_bytes(b"B")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.txt").write_bytes(b"A")

    esperado = hashlib.sha256(f"b.txt\0{_sha(b'B')}\nsub/a.txt\0{_sha(b'A')}\n".encode()).hexdigest()

    assert huella_prompts(tmp_path) == esperado


def test_los_finales_de_linea_no_cambian_la_huella(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_bytes(b"uno\ndos\n")
    lf = huella_prompts(tmp_path)
    (tmp_path / "x.txt").write_bytes(b"uno\r\ndos\r\n")

    assert huella_prompts(tmp_path) == lf


def test_cambiar_un_archivo_cambia_la_huella(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_bytes(b"1")
    antes = huella_prompts(tmp_path)
    (tmp_path / "x.txt").write_bytes(b"2")

    assert huella_prompts(tmp_path) != antes


def test_la_huella_de_un_archivo_ausente_es_nula(tmp_path: Path) -> None:
    assert huella_archivo(tmp_path / "no-existe.yaml") is None
    assert huella_archivo(RUTA_UMBRALES) == _sha(RUTA_UMBRALES.read_bytes().replace(b"\r\n", b"\n"))
