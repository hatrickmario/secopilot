"""DOCX sintético (`SINT-`) para las pruebas de la lectura (S2-03, ADR-008 §3.13).

Es determinista: las entradas del ZIP se reescriben con una fecha fija. No contiene ningún dato real. python-docx no
escribe notas al pie, así que `word/footnotes.xml` y su relación se añaden aquí.
"""

from io import BytesIO
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.opc.constants import CONTENT_TYPE, RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml.ns import nsdecls, qn
from docx.oxml.parser import OxmlElement

FECHA = (2026, 1, 1, 0, 0, 0)
NOTAS = [
    "SINT nota sobre la vigencia del certificado de existencia.",
    "SINT nota sobre la garantia de seriedad de la oferta.",
    "SINT nota sobre la experiencia acreditada en contratos terminados.",
]
# (fragmento, localizador esperado) por clase de bloque.
FRAGMENTOS_DOCX: dict[str, list[tuple[str, str]]] = {
    "parrafo": [
        ("objeto del contrato sintetico", "párrafo 2"),
        ("garantia de cumplimiento del diez por ciento", "párrafo 3"),
        ("plazo de ejecucion de cuatro meses", "párrafo 5"),
    ],
    "fila": [
        ("Indice de liquidez", "tabla 1, fila 2"),
        ("Nivel de endeudamiento", "tabla 1, fila 3"),
        ("Rentabilidad del patrimonio", "tabla 1, fila 4"),
    ],
    "nota": [
        ("vigencia del certificado", "nota 1"),
        ("garantia de seriedad", "nota 2"),
        ("experiencia acreditada", "nota 3"),
    ],
}
_PARRAFOS = [
    "SINT El objeto del contrato sintetico es el suministro de equipos de computo.",
    "SINT El proponente constituye una garantia de cumplimiento del diez por ciento.",
    "SINT Los indicadores financieros exigidos son los siguientes.",
    "SINT El contrato tiene un plazo de ejecucion de cuatro meses.",
]
_TABLA = [
    ["SINT Indicador", "SINT Exigido", "SINT Grupo"],
    ["SINT Indice de liquidez", "SINT mayor o igual a 1,5", "SINT Financiero"],
    ["SINT Nivel de endeudamiento", "SINT menor o igual a 0,6", ""],
    ["SINT Rentabilidad del patrimonio", "", ""],
]


def _referencia(parrafo: Any, numero: int) -> None:
    run = parrafo.add_run()
    marca = OxmlElement("w:footnoteReference")
    marca.set(qn("w:id"), str(numero))
    run._r.append(marca)


def _anadir_notas(documento: Any) -> None:
    separador = '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
    notas = "".join(
        f'<w:footnote w:id="{n}"><w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:footnote>'
        for n, texto in enumerate(NOTAS, start=1)
    )
    xml = f"<w:footnotes {nsdecls('w')}>{separador}{notas}</w:footnotes>"
    parte = Part(PackURI("/word/footnotes.xml"), CONTENT_TYPE.WML_FOOTNOTES, xml.encode(), documento.part.package)
    documento.part.relate_to(parte, RELATIONSHIP_TYPE.FOOTNOTES)


def _con_fecha_fija(contenido: bytes) -> bytes:
    salida = BytesIO()
    with ZipFile(BytesIO(contenido)) as origen, ZipFile(salida, "w") as destino:
        for nombre in origen.namelist():
            info = ZipInfo(nombre, date_time=FECHA)
            info.compress_type = ZIP_DEFLATED
            destino.writestr(info, origen.read(nombre))
    return salida.getvalue()


def docx_sint() -> bytes:
    """Un título, cuatro párrafos, una tabla con dos celdas combinadas (horizontal y vertical) y tres notas al pie."""
    documento: Any = Document()
    documento.add_heading("SINT Anexo tecnico del proceso", level=1)
    parrafos = [documento.add_paragraph(texto) for texto in _PARRAFOS]
    for numero, parrafo in enumerate(parrafos[:3], start=1):
        _referencia(parrafo, numero)
    tabla = documento.add_table(rows=len(_TABLA), cols=3)
    for fila, textos in enumerate(_TABLA):
        for columna, texto in enumerate(textos):
            tabla.cell(fila, columna).text = texto
    tabla.cell(3, 1).merge(tabla.cell(3, 2)).text = "SINT sin minimo exigido"
    tabla.cell(1, 2).merge(tabla.cell(2, 2)).text = "SINT Financiero"
    _anadir_notas(documento)
    salida = BytesIO()
    documento.save(salida)
    return _con_fecha_fija(salida.getvalue())
