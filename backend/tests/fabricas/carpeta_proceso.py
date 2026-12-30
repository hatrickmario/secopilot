"""La carpeta de documentos de un proceso de SECOP II, en sintético (`SINT-`) (EBI-78, change `clasificar-documentos`).

Todo es determinista y no contiene ningún dato real. Cambiar el texto o el nombre de un archivo invalida las grabaciones
de la clasificación (ADR-008 §3.11).
"""

from collections.abc import Sequence
from io import BytesIO
from textwrap import wrap
from typing import Any

from docx import Document
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from secopilot.dominio.documentos import RolDocumento, VersionDocumento
from tests.fabricas.docx import _con_fecha_fija
from tests.fabricas.pdf import CARACTERES_POR_LINEA, PREFIJO, pliego_sint

TITULO_PLIEGO = "PLIEGO DE CONDICIONES SINT-SAMC-001"

PROYECTO = "SINT-PROYECTO PLIEGO DE CONDICIONES.pdf"
DEFINITIVO = "SINT-PLIEGO DE CONDICIONES DEFINITIVO.pdf"
ANEXO_1 = "SINT-ANEXO TECNICO 1.pdf"
ANEXO_2 = "SINT-ANEXO TECNICO 2.pdf"
FORMATO = "SINT-FORMATO 1 CARTA DE PRESENTACION.docx"
ADENDA = "SINT-ADENDA 1.pdf"
INDEX = "SINT-Index.html"

CLASIFICACION_ESPERADA: dict[str, tuple[RolDocumento, VersionDocumento]] = {
    PROYECTO: (RolDocumento.pliego, VersionDocumento.proyecto),
    DEFINITIVO: (RolDocumento.pliego, VersionDocumento.definitivo),
    ANEXO_1: (RolDocumento.anexo_tecnico, VersionDocumento.unica),
    ANEXO_2: (RolDocumento.anexo_tecnico, VersionDocumento.unica),
    FORMATO: (RolDocumento.formato, VersionDocumento.unica),
    ADENDA: (RolDocumento.adenda, VersionDocumento.unica),
    INDEX: (RolDocumento.cuestionario, VersionDocumento.unica),
}


def _pdf(paginas: Sequence[Sequence[str]]) -> bytes:
    """Un PDF con una página por elemento y un párrafo por línea de texto (partido para que quepa)."""
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}documento")
    for parrafos in paginas:
        lienzo.setFont("Helvetica", 12)
        alto = LETTER[1] - 72
        for parrafo in parrafos:
            for linea in wrap(parrafo, CARACTERES_POR_LINEA):
                lienzo.drawString(72, alto, linea)
                alto -= 18
            alto -= 18
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _proyecto() -> bytes:
    return _pdf(
        (
            (
                "PROYECTO DE PLIEGO",
                TITULO_PLIEGO,
                "La Entidad SINT publica este proyecto de pliego de condiciones para que los interesados presenten "
                "observaciones antes de la apertura del proceso.",
                "Objeto: suministro e instalación de equipos de cómputo SINT.",
            ),
            (
                "Requisitos habilitantes",
                "El proponente debe acreditar su existencia y representación legal.",
                "El proponente debe contar con un índice de liquidez mayor o igual a 1,5.",
            ),
        )
    )


def _definitivo() -> bytes:
    return _pdf(
        (
            (
                TITULO_PLIEGO,
                "Versión definitiva, publicada con el acto de apertura del proceso.",
                "Objeto: suministro e instalación de equipos de cómputo SINT.",
            ),
            (
                "Requisitos habilitantes",
                "El proponente puede presentarse de forma individual o en consorcio o unión temporal.",
                "El proponente debe acreditar su existencia y representación legal.",
                "El proponente debe contar con un índice de liquidez mayor o igual a 1,5.",
            ),
            (
                "Presentación de la oferta",
                "El proponente debe responder el cuestionario del proceso en SECOP II.",
                "El proponente debe acreditar experiencia en dos contratos de suministro de equipos.",
            ),
        )
    )


def _anexo(numero: int, lineas: Sequence[str]) -> bytes:
    return _pdf(((f"ANEXO TÉCNICO {numero}", "Especificación técnica de los bienes SINT a suministrar.", *lineas),))


def _formato() -> bytes:
    documento: Any = Document()
    documento.add_heading("SINT Formato 1 - Carta de presentación de la oferta", level=1)
    for texto in (
        "Señores Entidad SINT. Referencia: proceso SINT-SAMC-001.",
        "Yo, ______________________, identificado como aparece al pie de mi firma, actuando en representación de "
        "______________________, presento oferta para el proceso de la referencia.",
        "Declaro que conozco el pliego de condiciones y que no estoy incurso en inhabilidades.",
        "Firma: ______________________   NIT: ______________________",
    ):
        documento.add_paragraph(texto)
    salida = BytesIO()
    documento.save(salida)
    return _con_fecha_fija(salida.getvalue())


def _adenda() -> bytes:
    return _pdf(
        (
            (
                "ADENDA No. 1",
                "Proceso SINT-SAMC-001.",
                "Se modifica el cronograma del pliego de condiciones: el plazo para presentar ofertas se amplía hasta el "
                "20 de enero de 2027.",
                "Las demás condiciones del pliego de condiciones no cambian.",
            ),
        )
    )


def _index() -> bytes:
    return (
        "<!DOCTYPE html>\n<html><head><meta charset='utf-8'><title>SINT proceso SINT-SAMC-001</title></head>\n<body>\n"
        "<h1>SINT Detalle del proceso SINT-SAMC-001</h1>\n<h2>SINT Cuestionario</h2>\n<table>\n"
        "<tr><td>1.1</td><td>SINT Acepta las condiciones del pliego de condiciones?</td></tr>\n"
        "<tr><td>1.2</td><td>SINT Adjunta el certificado de existencia y representación legal?</td></tr>\n"
        "<tr><td>2.1</td><td>SINT Cuál es el índice de liquidez del proponente?</td></tr>\n"
        "</table>\n</body></html>\n"
    ).encode()


def carpeta_proceso_sint() -> list[tuple[str, bytes]]:
    """Los siete archivos de la carpeta, en el orden en que se suben."""
    return [
        (PROYECTO, _proyecto()),
        (DEFINITIVO, _definitivo()),
        (
            ANEXO_1,
            _anexo(1, ("Computador portátil: 16 GB de memoria, disco de 512 GB y garantía de tres años.",)),
        ),
        (ANEXO_2, _anexo(2, ("Impresora láser: 40 páginas por minuto, impresión a doble cara y conexión de red.",))),
        (FORMATO, _formato()),
        (ADENDA, _adenda()),
        (INDEX, _index()),
    ]


def pdf_sin_texto_sint() -> bytes:
    """Una página que solo es una imagen: el `MotorOcrDeterminista` no saca texto de ella."""
    return pliego_sint(1, paginas_sin_texto=(1,))
