"""XLSX sintético (`SINT-`) para las pruebas de la lectura (S2-03, ADR-008 §3.13).

Es determinista (fechas fijas) y no contiene ningún dato real. openpyxl guarda las fórmulas sin su valor calculado.
"""

from datetime import datetime
from io import BytesIO
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import Workbook

FECHA = datetime(2026, 1, 1)  # noqa: DTZ001 - openpyxl no admite zona en las fechas del libro
# (valor, localizador esperado)
FRAGMENTOS_XLSX: list[tuple[str, str]] = [
    ("SINT computador portatil", "Cotizaciones!A2"),
    ("3500000", "Cotizaciones!C2"),
    ("SINT impresora laser", "Cotizaciones!A3"),
    ("SINT plazo de entrega de treinta dias", "Condiciones!A1"),
]


def _con_fecha_fija(contenido: bytes) -> bytes:
    salida = BytesIO()
    with ZipFile(BytesIO(contenido)) as origen, ZipFile(salida, "w") as destino:
        for nombre in origen.namelist():
            info = ZipInfo(nombre, date_time=FECHA.timetuple()[:6])
            info.compress_type = ZIP_DEFLATED
            destino.writestr(info, origen.read(nombre))
    return salida.getvalue()


def xlsx_sint() -> bytes:
    """Dos hojas, `Cotizaciones` (con un total por fórmula) y `Condiciones`."""
    libro: Any = Workbook()
    libro.properties.created = libro.properties.modified = FECHA
    cotizaciones = libro.active
    cotizaciones.title = "Cotizaciones"
    for fila in (
        ["SINT articulo", "SINT cantidad", "SINT valor unitario"],
        ["SINT computador portatil", 10, 3500000],
        ["SINT impresora laser", 2, 1200000.5],
        ["SINT total", "=SUM(B2:B3)"],
    ):
        cotizaciones.append(fila)
    condiciones = libro.create_sheet("Condiciones")
    condiciones["A1"] = "SINT plazo de entrega de treinta dias"
    condiciones["A2"] = "SINT garantia de doce meses"
    salida = BytesIO()
    libro.save(salida)
    return _con_fecha_fija(salida.getvalue())
