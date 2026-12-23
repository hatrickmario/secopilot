"""ZIP sintéticos (`SINT-`) y hostiles para las pruebas de la descompresión (S2-02, ADR-008 §3.13).

Todos son deterministas: las entradas llevan siempre la misma fecha y los mismos atributos, así que la misma llamada da
los mismos bytes. No contienen ningún dato real.
"""

import random
import zipfile
from collections.abc import Mapping
from io import BytesIO

from tests.fabricas.pdf import pliego_sint

FECHA = (2026, 1, 1, 0, 0, 0)
ENLACE_UNIX = 0o120000 | 0o777
UNIX = 3
TROZO = 1024
MAXIMO_BOMBA = 8 * 1024 * 1024


def _entrada(nombre: str, *, compresion: int = zipfile.ZIP_DEFLATED, modo: int = 0o100644) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(nombre, date_time=FECHA)
    info.compress_type = compresion
    info.create_system = UNIX
    info.external_attr = modo << 16
    return info


def _escribir(entradas: list[tuple[zipfile.ZipInfo, bytes]]) -> bytes:
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w") as archivo:
        for info, contenido in entradas:
            archivo.writestr(info, contenido)
    return salida.getvalue()


def _pdf(marca: str) -> bytes:
    return pliego_sint(1, f"SINT zip {marca}")


def zip_sint(archivos: Mapping[str, bytes]) -> bytes:
    """Un ZIP con esas rutas y contenidos, en ese orden; un contenido que sea otro ZIP da uno anidado."""
    return _escribir([(_entrada(nombre), contenido) for nombre, contenido in archivos.items()])


def zip_con_ruta_insegura() -> bytes:
    """`../SINT-fuera.pdf`, `/tmp/SINT-absoluto.pdf` y un PDF válido."""
    return zip_sint(
        {
            "../SINT-fuera.pdf": _pdf("fuera"),
            "/tmp/SINT-absoluto.pdf": _pdf("absoluto"),  # noqa: S108 - es la ruta hostil, no se escribe
            "SINT-valido.pdf": _pdf("valido"),
        }
    )


def zip_con_enlace() -> bytes:
    """Una sola entrada, un enlace simbólico de Unix."""
    return _escribir([(_entrada("SINT-enlace", modo=ENLACE_UNIX), b"SINT-destino.pdf")])


def zip_bomba(razon: int) -> bytes:
    """`SINT-bomba.pdf`, con una razón de compresión de al menos `razon`, junto a un PDF válido."""
    tamano = max(razon, 1) * TROZO
    while tamano <= MAXIMO_BOMBA:
        contenido = zip_sint(
            {"SINT-bomba.pdf": b"%PDF-1.7\n" + bytes(tamano), "SINT-valido.pdf": _pdf("junto-a-la-bomba")}
        )
        with zipfile.ZipFile(BytesIO(contenido)) as archivo:
            info = archivo.getinfo("SINT-bomba.pdf")
        if info.file_size >= razon * info.compress_size:
            return contenido
        tamano *= 2
    raise ValueError(f"no se alcanza la razón de compresión {razon}")


def zip_con_entradas(n: int) -> bytes:
    """`n` PDF mínimos, todos distintos."""
    return _escribir(
        [
            (_entrada(f"SINT-{i:05d}.pdf", compresion=zipfile.ZIP_STORED), f"%PDF-1.7 SINT {i}".encode())
            for i in range(n)
        ]
    )


def zip_anidado(niveles: int) -> bytes:
    """`niveles` ZIP uno dentro de otro (el que se adjunta es el 1), cada uno con un PDF distinto en la raíz."""
    contenido = zip_sint({f"SINT-nivel-{niveles}.pdf": _pdf(f"nivel {niveles}")})
    for nivel in range(niveles - 1, 0, -1):
        contenido = zip_sint({f"SINT-nivel-{nivel}.pdf": _pdf(f"nivel {nivel}"), f"SINT-n{nivel + 1}.zip": contenido})
    return contenido


def zip_corrupto() -> bytes:
    """Empieza por `PK\\x03\\x04` (pasa la firma) y sigue con 2 KB que no forman un ZIP."""
    return b"PK\x03\x04" + random.Random(2).randbytes(2048)  # noqa: S311 - relleno reproducible
