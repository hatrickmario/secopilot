"""Respuesta sintética (`SINT-`) del servidor de OCR, para probar `MotorOcrHttp` sin servidor ni red (EBI-48)."""

from typing import Any


def ocr_respuesta_sint() -> dict[str, Any]:
    """El JSON de `POST /ocr`: un bloque de texto y una tabla, con las cajas en píxeles a 300 DPI."""
    return {
        "bloques": [{"texto": "SINT texto reconocido por el servidor", "caja": [300, 300, 2250, 400]}],
        "tablas": [
            {
                "html": "<table><tr><th>SINT concepto</th><th>SINT valor</th></tr>"
                "<tr><td>SINT patrimonio</td><td>SINT cien</td></tr></table>",
                "caja": [300, 600, 2250, 900],
            }
        ],
        "dpi": 300,
    }
