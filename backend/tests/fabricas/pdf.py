"""PDF sintético (`SINT-`) mínimo, con capa de texto, para las pruebas de adjuntar documentos (S1-04).

Es determinista: el mismo `(paginas, texto)` da siempre los mismos bytes (reportlab con `invariant`), así que dos
llamadas iguales son un duplicado por huella y dos con `texto` distinto no lo son. No contiene ningún dato real.
"""

from io import BytesIO

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

PREFIJO = "SINT-"
TEXTO_POR_DEFECTO = "SINT pliego de condiciones sintetico"


def pliego_sint(paginas: int = 1, texto: str | None = None) -> bytes:
    """Un PDF de `paginas` páginas (al menos una) con `texto` (o el de por defecto) y el número de cada página."""
    if paginas < 1:
        raise ValueError("un PDF tiene al menos una página")
    contenido = texto if texto is not None else TEXTO_POR_DEFECTO
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}pliego")
    alto = LETTER[1]
    for numero in range(1, paginas + 1):
        lienzo.setFont("Helvetica", 12)
        lienzo.drawString(72, alto - 72, contenido)
        lienzo.drawString(72, alto - 96, f"Pagina {numero} de {paginas}")
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()
