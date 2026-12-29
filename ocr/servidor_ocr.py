"""Servidor local de OCR de SECOPilot: PaddleOCR-VL 1.6 sobre llama-server (ADR-006, S2-04, S2-plan §4.5).

`POST /ocr` recibe un PNG y devuelve `{"bloques": [{texto, caja}], "tablas": [{html, caja}], "dpi": 300}`, con las
cajas en píxeles de esa imagen. `GET /salud` devuelve `{"estado": "ok", "version": …}`. Escucha solo en `127.0.0.1`.

Lo arranca `make ocr`; llama-server se arranca aparte (ver `README.md`). Lo llama `MotorOcrHttp` del backend. No tiene
pruebas en la CI: lo comprueba la fila `S2-04-ocr` de las comprobaciones locales.
"""

from __future__ import annotations

import argparse
import html
import itertools
import json
import logging
import os
import re
import select
import socket
import tempfile
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PUERTO = 8765
LLAMA_URL = "http://127.0.0.1:8080"
VERSION = "paddleocr-vl-1.6"  # la misma que `VERSION_HTTP` del backend: entra en la clave de su caché
DPI = 300
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
# El worker no manda páginas de más de 40 Mpx: ni sin comprimir pasan de esto.
CUERPO_MAX = 128 * 1024 * 1024
PIXELES_MAX = 40_100_000
ESPERA_CLIENTE_S = 120

registro = logging.getLogger("servidor_ocr")

_TABLA = re.compile(r"<(/?)table\b[^>]*>", re.IGNORECASE)
_FILA = re.compile(r"<tr\b", re.IGNORECASE)
_TITULO = re.compile(r"<caption\b[^>]*>(.*?)</caption\s*>", re.IGNORECASE | re.DOTALL)
_MARCA = re.compile(r"</?[a-zA-Z][^<>]*>")


def crear_pipeline() -> Any:
    """La pipeline del spike S0-05: PP-DocLayoutV3 y también el texto de las regiones que toma por imagen."""
    from paddleocr import PaddleOCRVL

    base = os.environ.get("SECOPILOT_LLAMA_URL", LLAMA_URL).rstrip("/")
    return PaddleOCRVL(
        pipeline_version="v1.6",
        vl_rec_backend="llama-cpp-server",
        vl_rec_server_url=f"{base}/v1",
        use_ocr_for_image_block=True,
    )


def _trozos(contenido: str) -> list[str]:
    """El contenido partido en sus tablas de primer nivel y el texto que las rodea, en orden."""
    cortes = [0]
    nivel = 0
    for marca in _TABLA.finditer(contenido):
        if not marca[1]:
            if nivel == 0:
                cortes.append(marca.start())
            nivel += 1
        elif nivel:
            nivel -= 1
            if nivel == 0:
                cortes.append(marca.end())
    cortes.append(len(contenido))
    return [contenido[a:b] for a, b in itertools.pairwise(cortes) if contenido[a:b].strip()]


def _sin_marcas(texto: str) -> str:
    return html.unescape(_MARCA.sub(" ", texto)).strip()


def _partes(contenido: str, etiqueta: str) -> list[tuple[str, str]]:
    """`("texto" | "html", valor)` de un bloque de la pipeline: solo es tabla lo que tiene filas `<tr>`."""
    if etiqueta != "table" and not _TABLA.search(contenido):
        return [("texto", contenido)]
    partes: list[tuple[str, str]] = []
    for trozo in _trozos(contenido):
        if _FILA.search(trozo):
            partes += [("texto", _sin_marcas(titulo)) for titulo in _TITULO.findall(trozo)]
            partes.append(("html", _TITULO.sub("", trozo).strip()))
        else:  # también una tabla en `| a | b |`
            partes.append(("texto", _sin_marcas(trozo)))
    return [(clave, valor) for clave, valor in partes if valor]


def a_pagina(bloques: list[dict[str, Any]]) -> dict[str, Any]:
    """El JSON de `PaginaOcr` a partir de los `parsing_res_list` de la pipeline; lo vacío no sale.

    `orden` es la posición en el orden de lectura de la pipeline, común a los bloques y las tablas.
    """
    pagina: dict[str, Any] = {"bloques": [], "tablas": [], "dpi": DPI}
    orden = 0
    for bloque in bloques:
        contenido = str(bloque.get("block_content") or "").strip()
        if not contenido:
            continue
        caja = [float(v) for v in bloque["block_bbox"]]
        for clave, valor in _partes(contenido, str(bloque.get("block_label"))):
            lista = pagina["tablas" if clave == "html" else "bloques"]
            lista.append({clave: valor, "caja": caja, "orden": orden})
            orden += 1
    return pagina


def cliente_presente(conexion: socket.socket) -> bool:
    """Si el otro extremo sigue ahí: un socket legible sin datos es uno que el cliente cerró."""
    legible, _, _ = select.select([conexion], [], [], 0)
    if not legible:
        return True
    try:
        return conexion.recv(1, socket.MSG_PEEK) != b""
    except OSError:
        return False


class Ocr:
    """La pipeline, que no admite dos páginas a la vez."""

    def __init__(self, pipeline: Any) -> None:
        """`pipeline` es la de `crear_pipeline`."""
        self._pipeline = pipeline
        self._cerrojo = threading.Lock()

    def leer(self, png: bytes, sigue: Callable[[], bool] = lambda: True) -> dict[str, Any] | None:
        """La página del PNG; `None`, sin llamar al modelo, si al llegar su turno ya no la espera nadie (`sigue`)."""
        with tempfile.TemporaryDirectory() as carpeta:
            imagen = Path(carpeta) / "pagina.png"
            imagen.write_bytes(png)
            with self._cerrojo:
                if not sigue():
                    return None
                resultados = list(self._pipeline.predict(str(imagen)))
        return a_pagina([b for r in resultados for b in r.json["res"]["parsing_res_list"]])


def _pixeles(png: bytes) -> int:
    """Ancho por alto según la cabecera `IHDR`."""
    return int.from_bytes(png[16:20], "big") * int.from_bytes(png[20:24], "big")


def crear_servidor(ocr: Ocr, puerto: int) -> ThreadingHTTPServer:
    """El servidor HTTP en `127.0.0.1:puerto` (0 para un puerto libre), sin arrancar."""

    class Peticiones(BaseHTTPRequestHandler):
        timeout = ESPERA_CLIENTE_S  # un cliente que no termina de mandar no ocupa un hilo para siempre

        def _responder(self, estado: int, cuerpo: dict[str, Any]) -> None:
            datos = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8", errors="replace")
            self.send_response(estado)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def _host_local(self) -> bool:
            # Una página web que apunte su nombre a 127.0.0.1 trae otro `Host`.
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            return host in (HOST, "localhost")

        def do_GET(self) -> None:
            if self.path != "/salud" or not self._host_local():
                self._responder(404, {"error": "no existe"})
                return
            self._responder(200, {"estado": "ok", "version": VERSION})

        def do_POST(self) -> None:
            if self.path != "/ocr" or not self._host_local():
                self._responder(404, {"error": "no existe"})
                return
            largo = self.headers.get("Content-Length", "")
            if not (largo.isascii() and largo.isdigit()):
                self._responder(411, {"error": "falta Content-Length"})
                return
            if int(largo) > CUERPO_MAX:
                self._responder(413, {"error": "cuerpo demasiado grande"})
                return
            png = self.rfile.read(int(largo))
            if len(png) < 24 or not png.startswith(FIRMA_PNG) or _pixeles(png) > PIXELES_MAX:
                self._responder(400, {"error": "no es un PNG admitido"})
                return
            try:
                pagina = ocr.leer(png, lambda: cliente_presente(self.connection))
            except Exception as error:  # el worker reintenta un 5xx
                # Sin el mensaje: podría llevar texto del documento.
                registro.error("fallo del OCR: %s", type(error).__name__)
                self._responder(500, {"error": "fallo del OCR"})
                return
            if pagina is None:  # el cliente se fue mientras esperaba el turno
                self.close_connection = True
                return
            self._responder(200, pagina)

    return ThreadingHTTPServer((HOST, puerto), Peticiones)


def main() -> None:
    """Carga la pipeline y atiende hasta que se interrumpa."""
    logging.basicConfig(level=logging.INFO)
    analizador = argparse.ArgumentParser(prog="servidor_ocr")
    analizador.add_argument("--puerto", type=int, default=PUERTO)
    argumentos = analizador.parse_args()
    servidor = crear_servidor(Ocr(crear_pipeline()), argumentos.puerto)
    registro.info("OCR en http://%s:%s", HOST, argumentos.puerto)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
