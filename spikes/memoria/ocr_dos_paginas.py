"""OCR de 2 páginas con PaddleOCR-VL 1.6 para el spike S0-04 (memoria con todo cargado).

Arranca llama-server con los pesos GGUF oficiales (como hijo, para que su memoria cuente en este proceso), espera a
que responda y pasa por la pipeline v1.6 (detector PP-DocLayoutV3) las páginas 1 y 2 de `FIJACION DE INDICADORES.pdf`
a 300 DPI (ADR-006). No escribe el texto reconocido en ningún sitio. Lo lanza `make spike-memoria`.

Necesita `llama-server` en el PATH (Homebrew: llama.cpp) y los pesos en $SPIKE_PADDLE_GGUF_DIR
(por defecto ~/.cache/secopilot/modelos/paddleocr-vl-1.6). Este código es de un spike (ADR-007 §7.1).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PDF_RELATIVO = "CO1.NTC.10633812/1-Pliegos/FIJACION DE INDICADORES.pdf"
PAGINAS = [1, 2]
DPI = 300


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def arrancar_llama(puerto: int, paralelo: int = 1) -> subprocess.Popen[bytes]:
    carpeta = Path(os.environ.get("SPIKE_PADDLE_GGUF_DIR", "~/.cache/secopilot/modelos/paddleocr-vl-1.6")).expanduser()
    modelo, proyector = carpeta / "PaddleOCR-VL-1.6-GGUF.gguf", carpeta / "PaddleOCR-VL-1.6-GGUF-mmproj.gguf"
    if not modelo.exists() or not proyector.exists():
        sys.exit(f"Faltan los pesos GGUF en {carpeta} (ver spikes/memoria/README.md).")
    proc = subprocess.Popen(
        ["llama-server", "-m", str(modelo), "--mmproj", str(proyector), "--host", "127.0.0.1",
         "--port", str(puerto), "--temp", "0", "-np", str(paralelo)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    for _ in range(240):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/health", timeout=2) as r:
                if r.status == 200:
                    return proc
        except OSError:
            pass
        time.sleep(0.5)
    proc.kill()
    sys.exit("llama-server no respondió en 2 minutos.")


def main() -> None:
    import pypdfium2
    from paddleocr import PaddleOCRVL

    carpeta = os.environ.get("SECOPILOT_GOLD_DIR")
    if not carpeta:
        sys.exit("Falta SECOPILOT_GOLD_DIR.")
    puerto = puerto_libre()
    llama = arrancar_llama(puerto)
    try:
        pipeline = PaddleOCRVL(
            pipeline_version="v1.6",
            vl_rec_backend="llama-cpp-server",
            vl_rec_server_url=f"http://127.0.0.1:{puerto}/v1",
        )
        doc = pypdfium2.PdfDocument(Path(carpeta) / PDF_RELATIVO)
        with tempfile.TemporaryDirectory() as tmp:
            for n in PAGINAS:
                imagen = Path(tmp) / f"p{n}.png"
                doc[n - 1].render(scale=DPI / 72).to_pil().save(imagen)
                for _ in pipeline.predict(str(imagen)):
                    pass
    finally:
        llama.terminate()
        llama.wait(timeout=30)


if __name__ == "__main__":
    main()
