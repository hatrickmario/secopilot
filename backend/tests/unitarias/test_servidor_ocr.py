"""Lo que se prueba sin PaddleOCR del servidor de `ocr/` (EBI-48): la conversión a `PaginaOcr` y el cliente que se fue."""

import importlib.util
import socket
from pathlib import Path
from typing import Any

from secopilot.lectores import ocr

RUTA = Path(__file__).resolve().parents[3] / "ocr" / "servidor_ocr.py"
_especificacion = importlib.util.spec_from_file_location("servidor_ocr_sint", RUTA)
assert _especificacion is not None
assert _especificacion.loader is not None
servidor = importlib.util.module_from_spec(_especificacion)
_especificacion.loader.exec_module(servidor)

CAJA = [0, 0, 10, 10]


def _bloque(contenido: str, etiqueta: str = "text") -> dict[str, Any]:
    return {"block_content": contenido, "block_label": etiqueta, "block_bbox": CAJA}


def _en_orden(pagina: dict[str, Any]) -> list[tuple[str, str]]:
    elementos = [(e["orden"], "texto", e["texto"]) for e in pagina["bloques"]]
    elementos += [(e["orden"], "tabla", e["html"]) for e in pagina["tablas"]]
    assert sorted(o for o, _, _ in elementos) == list(range(len(elementos)))
    return [(clase, valor) for _, clase, valor in sorted(elementos)]


def test_el_texto_de_fuera_de_la_tabla_y_el_caption_no_se_pierden() -> None:
    contenido = (
        "<div>SINT antes</div><table border=1><caption>SINT titulo &amp; nota</caption>"
        "<tr><td>SINT a<table><tr><td>SINT dentro</td></tr></table></td></tr></table> SINT despues"
    )

    pagina = servidor.a_pagina([_bloque("SINT primero"), _bloque(contenido, "table")])

    assert _en_orden(pagina) == [
        ("texto", "SINT primero"),
        ("texto", "SINT antes"),
        ("texto", "SINT titulo & nota"),
        ("tabla", "<table border=1><tr><td>SINT a<table><tr><td>SINT dentro</td></tr></table></td></tr></table>"),
        ("texto", "SINT despues"),
    ]
    ocr.pagina_desde_json(pagina)


def test_una_tabla_sin_tr_es_texto() -> None:
    pagina = servidor.a_pagina([_bloque("| SINT a | SINT b |\n| 1 | 2 |", "table"), _bloque("SINT x < 5 y > 2")])

    assert _en_orden(pagina) == [("texto", "| SINT a | SINT b |\n| 1 | 2 |"), ("texto", "SINT x < 5 y > 2")]


class _Pipeline:
    def __init__(self) -> None:
        self.llamadas = 0

    def predict(self, ruta: str) -> list[Any]:
        self.llamadas += 1
        return []


def test_una_peticion_cuyo_cliente_se_fue_no_llega_al_modelo() -> None:
    pipeline = _Pipeline()
    motor = servidor.Ocr(pipeline)
    aqui, alla = socket.socketpair()
    with aqui:
        assert servidor.cliente_presente(aqui)
        assert motor.leer(b"SINT", lambda: servidor.cliente_presente(aqui)) is not None
        alla.close()
        assert not servidor.cliente_presente(aqui)
        assert motor.leer(b"SINT", lambda: servidor.cliente_presente(aqui)) is None
    assert pipeline.llamadas == 1
