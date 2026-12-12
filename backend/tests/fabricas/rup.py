"""Certificado RUP sintético (`SINT-`), con capa de texto y en versión escaneada (S0-11).

Sigue el orden de secciones y los encabezados de tabla de los certificados reales de la carpeta local, sin copiar
ningún dato: la cámara, la empresa, las personas, los NIT, los contratos y las cifras son inventados. Lo usan las
pruebas de la lectura del RUP en la partición de desarrollo (perfil SINT-B), con las dos rutas de extracción: texto
(pdfplumber) y OCR.

Las variantes de la regla 2 del PRD §7.1 que tocan el RUP (vencido, sin firmeza, indicador bajo el umbral) se
construyen cambiando los campos de `DatosRup`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import reportlab
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

PREFIJO = "SINT-"
# Bitstream Vera viene con reportlab y tiene las tildes y la Ñ; la fuente por defecto de Pillow no.
FUENTE_ESCANEO = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"


@dataclass(frozen=True)
class Contrato:
    """Una fila de la experiencia inscrita: el RUP no trae objeto ni fecha de terminación (PRD §5.3)."""

    consecutivo: int
    celebrante: str
    contratista: str
    contratante: str
    valor_smmlv: str
    clasificador: tuple[str, ...]
    participacion: str


@dataclass(frozen=True)
class DatosRup:
    """Contenido del certificado. Los valores por defecto son los del perfil SINT-B."""

    camara: str = "CÁMARA DE COMERCIO SINTÉTICA DE PRUEBAS"
    codigo_verificacion: str = "SINT0000B2"
    fecha_expedicion: date = date(2026, 11, 20)
    razon_social: str = "SINT-B SOLUCIONES DIGITALES S.A.S."
    nit: str = "000.000.002-0"
    inscripcion: str = "SINT-000002"
    fecha_inscripcion: date = date(2019, 3, 4)
    fecha_renovacion: date = date(2026, 4, 2)
    representante: str = "SINT REPRESENTANTE LEGAL B"
    identificacion_representante: str = "C.C. 0000002"
    suplente: str = "SINT SUPLENTE B"
    domicilio: str = "Bogotá D.C."
    tamano: str = "PEQUEÑA EMPRESA"
    fecha_corte: date = date(2025, 12, 31)
    indicadores: tuple[tuple[str, str], ...] = (
        ("Índice de liquidez", "2,35"),
        ("Índice de endeudamiento", "0,41"),
        ("Razón de cobertura de intereses", "12,80"),
        ("Rentabilidad del patrimonio", "0,18"),
        ("Rentabilidad del activo", "0,11"),
    )
    clasificacion: tuple[tuple[str, str, str, str, str], ...] = (
        ("81", "11", "15", "00", "Ingeniería de software o hardware"),
        ("81", "11", "18", "00", "Servicios de sistemas y administración de componentes de sistemas"),
        ("43", "23", "32", "00", "Software de desarrollo"),
    )
    contratos: tuple[Contrato, ...] = (
        Contrato(
            1,
            "CONTRATISTA",
            "SINT-B SOLUCIONES DIGITALES S.A.S.",
            "SINT ENTIDAD PÚBLICA UNO",
            "412,50",
            ("811115", "811118"),
            "100 %",
        ),
        Contrato(2, "CONSORCIO", "CONSORCIO SINT B-C", "SINT ENTIDAD PÚBLICA DOS", "1.250,00", ("811115",), "60 %"),
        Contrato(
            3,
            "CONTRATISTA",
            "SINT-B SOLUCIONES DIGITALES S.A.S.",
            "SINT EMPRESA PRIVADA TRES",
            "96,30",
            ("432332",),
            "100 %",
        ),
    )
    en_firme: bool = True
    fecha_firmeza: date = date(2026, 4, 17)
    reportes: tuple[tuple[str, str], ...] = (
        ("Contratos adjudicados", "0"),
        ("Contratos en ejecución", "1"),
        ("Contratos ejecutados", "2"),
        ("Multas", "0"),
        ("Sanciones", "0"),
    )
    secretario: str = "SINT SECRETARIO DE LA CÁMARA"
    identificacion_secretario: str = "C.C. 0000099"
    contratos_extra: tuple[Contrato, ...] = field(default=())


def _lineas(d: DatosRup) -> list[str]:
    """El certificado como líneas de texto, en el orden de secciones de los RUP reales."""
    f = "%Y/%m/%d"
    lineas = [
        d.camara,
        "CERTIFICADO DE INSCRIPCIÓN Y CLASIFICACIÓN REGISTRO ÚNICO DE PROPONENTES",
        f"Fecha de expedición: {d.fecha_expedicion:{f}}   Código de verificación: {d.codigo_verificacion}",
        "Documento sintético de pruebas (SINT-): no es un certificado real.",
        "",
        "CERTIFICA",
        "",
        "IDENTIFICACIÓN",
        f"Nombre o razón social: {d.razon_social}",
        f"NIT: {d.nit}",
        "",
        "INSCRIPCIÓN Y RENOVACIÓN",
        f"Número de inscripción: {d.inscripcion}",
        f"Fecha de inscripción: {d.fecha_inscripcion:{f}}",
        f"Fecha de la última renovación: {d.fecha_renovacion:{f}}",
        "",
        "CONSTITUCIÓN Y REPRESENTACIÓN LEGAL",
        f"Representante legal: {d.representante}   {d.identificacion_representante}",
        f"Representante legal suplente: {d.suplente}",
        "",
        "DOMICILIO",
        f"Domicilio principal: {d.domicilio}",
        "",
        "TAMAÑO DE LA EMPRESA",
        f"Tamaño: {d.tamano}",
        "",
        "INFORMACIÓN FINANCIERA",
        f"Fecha de corte: {d.fecha_corte:{f}}",
        *(f"{nombre}: {valor}" for nombre, valor in d.indicadores),
        "",
        "CLASIFICACIÓN DE BIENES Y SERVICIOS",
        "SEGM | FAMI | CLAS | PROD | DESCRIPCION",
        *(" | ".join(fila) for fila in d.clasificacion),
        "",
        "EXPERIENCIA",
    ]
    for c in (*d.contratos, *d.contratos_extra):
        lineas += [
            f"Consecutivo del reporte: {c.consecutivo}",
            f"Celebrado por: {c.celebrante}",
            f"Nombre del contratista: {c.contratista}",
            f"Nombre del contratante: {c.contratante}",
            f"Valor del contrato en SMMLV: {c.valor_smmlv}",
            f"Clasificador de bienes y servicios: {', '.join(c.clasificador)}",
            f"Porcentaje de participación: {c.participacion}",
            "",
        ]
    firmeza = (
        f"La información se encuentra en firme desde {d.fecha_firmeza:{f}}."
        if d.en_firme
        else "La información NO se encuentra en firme."
    )
    lineas += [
        "HISTORIAL Y FIRMEZA",
        firmeza,
        "",
        "REPORTE DE LAS ENTIDADES ESTATALES",
        *(f"{nombre}: {valor}" for nombre, valor in d.reportes),
        "",
        "NOMBRE | IDENTIFICACION",
        f"{d.secretario} | {d.identificacion_secretario}",
        "Firma del secretario",
    ]
    return lineas


LINEAS_POR_PAGINA = 48


def _paginas(lineas: list[str]) -> list[list[str]]:
    return [lineas[i : i + LINEAS_POR_PAGINA] for i in range(0, len(lineas), LINEAS_POR_PAGINA)]


def _nombre(destino: Path, nombre: str) -> Path:
    if not nombre.startswith(PREFIJO):
        raise ValueError(f"los documentos sintéticos empiezan por {PREFIJO}: {nombre}")
    destino.mkdir(parents=True, exist_ok=True)
    return destino / nombre


def crear_rup(destino: Path, datos: DatosRup | None = None, nombre: str = "SINT-RUP-B.pdf") -> Path:
    """Escribe el certificado con capa de texto y devuelve su ruta. Mismo contenido, mismos bytes."""
    ruta = _nombre(destino, nombre)
    lienzo = Canvas(str(ruta), pagesize=LETTER, invariant=True, pageCompression=0)
    ancho, alto = LETTER
    for pagina in _paginas(_lineas(datos or DatosRup())):
        y = alto - 54
        for linea in pagina:
            lienzo.setFont("Helvetica-Bold" if linea.isupper() and linea else "Helvetica", 9)
            lienzo.drawString(54, y, linea)
            y -= 14
        lienzo.drawRightString(ancho - 54, 30, PREFIJO + "RUP")
        lienzo.showPage()
    lienzo.save()
    return ruta


def crear_rup_escaneado(
    destino: Path, datos: DatosRup | None = None, nombre: str = "SINT-RUP-B-escaneado.pdf", semilla: int = 2
) -> Path:
    """Escribe el mismo certificado como imágenes sin capa de texto, con giro, desenfoque y ruido de escáner."""
    ruta = _nombre(destino, nombre)
    azar = random.Random(semilla)  # noqa: S311 - ruido reproducible, no criptografía
    fuente = ImageFont.truetype(str(FUENTE_ESCANEO), 22)
    imagenes: list[Image.Image] = []
    for pagina in _paginas(_lineas(datos or DatosRup())):
        hoja = Image.new("L", (1700, 2200), 255)
        dibujo = ImageDraw.Draw(hoja)
        y = 110
        for linea in pagina:
            dibujo.text((110, y), linea, fill=20, font=fuente)
            y += 40
        for _ in range(4000):
            dibujo.point((azar.randrange(1700), azar.randrange(2200)), fill=azar.randrange(120, 200))
        hoja = hoja.rotate(azar.uniform(-0.8, 0.8), fillcolor=255).filter(ImageFilter.GaussianBlur(0.6))
        imagenes.append(hoja.convert("RGB"))
    imagenes[0].save(ruta, "PDF", resolution=200, save_all=True, append_images=imagenes[1:])
    return ruta
