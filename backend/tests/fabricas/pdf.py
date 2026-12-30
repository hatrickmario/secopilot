"""PDF sintético (`SINT-`) mínimo, con capa de texto, para las pruebas de adjuntar y leer documentos (S1-04 y S1-05).

Es determinista: el mismo `(paginas, texto)` da siempre los mismos bytes (reportlab con `invariant`), así que dos
llamadas iguales son un duplicado por huella y dos con `texto` distinto no lo son. No contiene ningún dato real.

Un `texto` con saltos de línea se dibuja en varias líneas, una bajo otra.

`tabla` se dibuja con bordes en la primera página con texto; `paginas_sin_texto` son páginas (desde 1) que solo llevan
una imagen PNG de texto rasterizado con Pillow, sin objetos de texto (hay que leerlas con OCR).

`paginas_degradadas` son páginas (desde 1) que se leen mal (FR-05): en vez de `texto` llevan el literal `(cid:N)` en la
mayoría de sus palabras, como un PDF con una fuente sin mapa de caracteres, y la línea legible `LINEA_DEGRADADA`.

`marca_agua` es un texto gris en diagonal (`angulo_marca` grados) sobre la primera página con texto, encima de sus líneas
y de la tabla. `inclinacion_texto` inclina toda la página con texto, como un escaneo torcido. Sin ellos, los bytes no
cambian.

`texto_ocr` y `tablas_ocr` (por número de página) son el texto y la tabla en HTML que devolverá `MotorOcrDeterminista`
para esa página: van en los metadatos `Keywords` del PDF, como `SINT-OCR:` y el JSON en base64.

`tabla_sint` (EBI-135) dibuja una tabla con bordes por variante; `TABLA_INDICADORES_HTML` y `TABLA_SIN_ESTRUCTURA_HTML`
son tablas para `tablas_ocr`. El contenido de cada una está en `aceptacion/test_normalizar_tablas.py`.

`texto_con_fondo_sint` (EBI-159) dibuja una página con rellenos o texto superpuesto por variante. La geometría y el
contenido de cada una están en `aceptacion/test_fondos_y_texto_superpuesto.py`.
"""

import base64
import json
from collections.abc import Callable, Mapping, Sequence
from enum import StrEnum
from io import BytesIO
from itertools import accumulate
from math import cos, radians, sin
from textwrap import wrap

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from secopilot.lectores.ocr import PREFIJO_SINT

PREFIJO = "SINT-"
TEXTO_POR_DEFECTO = "SINT pliego de condiciones sintetico"
LINEA_DEGRADADA = "SINT El proponente debe aportar el certificado escaneado de antecedentes."
# Con el pie «Pagina N de M»: 16 palabras legibles de 19, una calidad de 0,842 (entre 0,80 y 0,90).
TEXTO_CALIDAD_MEDIA = "SINT El proponente debe aportar la oferta firmada por el representante legal xz qk zzt"
ANCHO_COLUMNA = 130
ALTO_FILA = 24
CENTRO_MARCA = 141  # distancia desde arriba de la página: a media altura entre las primeras líneas y la tabla
MEDIO_ALTO_MARCA = 130  # la marca no pasa de aquí: queda entera dentro de la página
MEDIO_ANCHO_MARCA = 240
CUERPO_MAXIMO_MARCA = 48
TOPE_TABLA = 150  # distancia desde arriba de la página al borde superior de la tabla, bajo las dos líneas de texto


def pdf_ilegible() -> bytes:
    """Empieza por `%PDF-1.7` (pasa la firma de S1-04) y sigue con 2 KB fijos que no forman un PDF."""
    return b"%PDF-1.7\n" + bytes((i * 7 + 3) % 256 for i in range(2048))


def pdf_cifrado() -> bytes:
    """Un PDF de una página con texto, cifrado con clave de usuario: `leer_pdf` lo rechaza con `lectura:pdf_cifrado`."""
    salida = BytesIO()
    cifra = StandardEncryption("clave-usuario", ownerPassword="clave-dueno")
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0, encrypt=cifra)
    lienzo.setFont("Helvetica", 12)
    lienzo.drawString(72, LETTER[1] - 72, f"{PREFIJO}secreto")
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _imagen_de_texto(texto: str) -> BytesIO:
    """Un PNG con `texto` rasterizado: determinista y sin objetos de texto al incrustarlo en el PDF."""
    imagen = Image.new("L", (480, 120), 255)
    ImageDraw.Draw(imagen).text((16, 40), texto, fill=0, font=ImageFont.load_default(size=28))
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    salida.seek(0)
    return salida


def _dibujar_tabla(lienzo: Canvas, tabla: Sequence[Sequence[str]], alto_pagina: float) -> None:
    """La tabla con bordes (rejilla completa) desde `TOPE_TABLA` puntos bajo el borde superior."""
    columnas = max(len(fila) for fila in tabla)
    arriba = alto_pagina - TOPE_TABLA
    izquierda = 72
    derecha = izquierda + columnas * ANCHO_COLUMNA
    lienzo.setLineWidth(1)
    for i in range(len(tabla) + 1):
        lienzo.line(izquierda, arriba - i * ALTO_FILA, derecha, arriba - i * ALTO_FILA)
    for j in range(columnas + 1):
        lienzo.line(
            izquierda + j * ANCHO_COLUMNA, arriba, izquierda + j * ANCHO_COLUMNA, arriba - len(tabla) * ALTO_FILA
        )
    lienzo.setFont("Helvetica", 10)
    for i, fila in enumerate(tabla):
        for j, celda in enumerate(fila):
            lienzo.drawString(izquierda + j * ANCHO_COLUMNA + 6, arriba - i * ALTO_FILA - 16, celda)


def _lineas_degradadas() -> list[str]:
    """Cuatro líneas de ocho `(cid:N)` y, en medio, la legible: los glifos son el 70 % de las palabras de la página."""
    glifos = [" ".join(f"(cid:{8 * fila + i + 1})" for i in range(8)) for fila in range(4)]
    return [*glifos[:2], LINEA_DEGRADADA, *glifos[2:]]


def _dibujar_marca(lienzo: Canvas, marca: str, angulo: float) -> None:
    """La marca centrada, con el cuerpo de letra mayor (hasta 48 pt) con el que cabe entera en la página."""
    seno, coseno = abs(sin(radians(angulo))), abs(cos(radians(angulo)))
    ancho_por_punto = stringWidth(marca, "Helvetica", 1)
    cuerpo = min(
        CUERPO_MAXIMO_MARCA,
        2 * MEDIO_ALTO_MARCA / (ancho_por_punto * seno + coseno),
        2 * MEDIO_ANCHO_MARCA / (ancho_por_punto * coseno + seno),
    )
    lienzo.saveState()
    lienzo.translate(LETTER[0] / 2, LETTER[1] - CENTRO_MARCA)
    lienzo.rotate(angulo)
    lienzo.setFillGray(0.7)
    lienzo.setFont("Helvetica", cuerpo)
    lienzo.drawString(-ancho_por_punto * cuerpo / 2, -cuerpo / 3, marca)
    lienzo.restoreState()


def _claves_de_ocr(textos: Mapping[int, str], tablas: Mapping[int, str]) -> str:
    paginas = {
        str(n): {"texto": textos.get(n, ""), "tabla": tablas.get(n, "")} for n in sorted(textos.keys() | tablas.keys())
    }
    return PREFIJO_SINT + base64.b64encode(json.dumps(paginas).encode()).decode("ascii")


def pliego_sint(
    paginas: int = 1,
    texto: str | None = None,
    *,
    tabla: Sequence[Sequence[str]] | None = None,
    paginas_sin_texto: Sequence[int] = (),
    paginas_degradadas: Sequence[int] = (),
    marca_agua: str | None = None,
    angulo_marca: float = 45.0,
    inclinacion_texto: float = 0.0,
    texto_ocr: Mapping[int, str] | None = None,
    tablas_ocr: Mapping[int, str] | None = None,
) -> bytes:
    """Un PDF de `paginas` páginas (al menos una) con `texto` (o el de por defecto) y el número de cada página.

    `tabla` (filas de celdas, que deben ser únicas) va en la primera página con texto. `paginas_sin_texto` son números
    de página, desde 1, que solo llevan una imagen.
    """
    if paginas < 1:
        raise ValueError("un PDF tiene al menos una página")
    sin_texto = set(paginas_sin_texto)
    if any(n < 1 or n > paginas for n in sin_texto):
        raise ValueError("una página sin texto cae fuera del documento")
    degradadas = set(paginas_degradadas)
    if any(n < 1 or n > paginas or n in sin_texto for n in degradadas):
        raise ValueError("una página degradada cae fuera del documento o no tiene texto")
    con_texto = [n for n in range(1, paginas + 1) if n not in sin_texto | degradadas]
    if tabla and not con_texto:
        raise ValueError("la tabla necesita una página con texto")
    pagina_de_tabla = con_texto[0] if tabla else None
    if marca_agua and not con_texto:
        raise ValueError("la marca de agua necesita una página con texto")
    pagina_de_marca = con_texto[0] if marca_agua else None
    textos, tablas = dict(texto_ocr or {}), dict(tablas_ocr or {})
    if any(n < 1 or n > paginas for n in textos | tablas):
        raise ValueError("una página con texto de OCR cae fuera del documento")
    contenido = texto if texto is not None else TEXTO_POR_DEFECTO
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}pliego")
    if textos or tablas:
        lienzo.setKeywords(_claves_de_ocr(textos, tablas))
    alto = LETTER[1]
    for numero in range(1, paginas + 1):
        if numero in sin_texto:
            lienzo.drawImage(
                ImageReader(_imagen_de_texto(f"SINT imagen {numero}")), 72, alto - 200, width=360, height=90
            )
        else:
            if inclinacion_texto:
                lienzo.saveState()
                lienzo.translate(LETTER[0] / 2, alto / 2)
                lienzo.rotate(inclinacion_texto)
                lienzo.translate(-LETTER[0] / 2, -alto / 2)
            lienzo.setFont("Helvetica", 12)
            lineas = _lineas_degradadas() if numero in degradadas else contenido.split("\n")
            for i, linea in enumerate(lineas):
                lienzo.drawString(72, alto - 72 - 24 * i, linea)
            lienzo.drawString(72, alto - 72 - 24 * len(lineas), f"Pagina {numero} de {paginas}")
            if numero == pagina_de_tabla and tabla:
                _dibujar_tabla(lienzo, tabla, alto)
            if inclinacion_texto:
                lienzo.restoreState()
            if numero == pagina_de_marca and marca_agua:
                _dibujar_marca(lienzo, marca_agua, angulo_marca)
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


REQUISITO_EXISTENCIA_S1_11 = (
    "El proponente debe aportar el certificado de existencia y representación legal, en el que conste que su objeto "
    "social le permite ejecutar el objeto del contrato y que la duración de la sociedad no es inferior al plazo del "
    "contrato y un año más."
)
REQUISITO_EXPERIENCIA_S1_11 = (
    "El proponente debe acreditar experiencia con máximo tres (3) contratos terminados cuyo objeto esté relacionado con "
    "el desarrollo o el mantenimiento de software."
)
# Sembrado para S1-07: nada en su página dice si es habilitante o ponderable.
REQUISITO_SEMBRADO_S1_07 = "El proponente debe presentar la constancia de visita técnica al sitio de la obra."
PARRAFO_SIN_OBLIGACIONES = (
    "La entidad SINT atiende a la ciudadanía en su sede principal y publica en su página web los informes de gestión de "
    "cada vigencia."
)
MENCION_NO_EXIGIDA = "La entidad podrá solicitar al adjudicatario una póliza de cumplimiento."
CARACTERES_POR_LINEA = 80  # a 12 puntos, una línea así cabe entre los márgenes


def pliego_sint_s1(*, asunto: str | None = None) -> bytes:
    """`SINT-pliego.pdf`: tres páginas con los dos requisitos de S1-11b y el sembrado de S1-07 (`extraer-requisitos`).

    Cambiar su texto invalida las grabaciones de la extracción (ADR-008 §3.11). `asunto` va en los metadatos.
    """
    paginas = (
        (REQUISITO_EXISTENCIA_S1_11, PARRAFO_SIN_OBLIGACIONES),
        (REQUISITO_EXPERIENCIA_S1_11, MENCION_NO_EXIGIDA),
        (REQUISITO_SEMBRADO_S1_07,),
    )
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}pliego")
    if asunto is not None:
        lienzo.setSubject(asunto)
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


def pliego_sint_variante(sufijo: str) -> bytes:
    """El texto de `pliego_sint_s1()` en las mismas páginas, con `sufijo` en los metadatos: otra huella, mismo texto."""
    return pliego_sint_s1(asunto=f"{PREFIJO}{sufijo}")


OBJETO_SOCIAL_SINT_A = "Desarrollo, mantenimiento y soporte de software y consultoría en tecnologías de la información"
OBJETO_CONTRATO_SINT_C_001 = "Desarrollo y mantenimiento de un sistema de información para la gestión documental"


def certificado_existencia_sint_a() -> bytes:
    """El certificado de existencia de `SINT-A`: una página con su objeto social (repositorio-empresa, respuesta 6)."""
    return pliego_sint(1, f"SINT-A certificado de existencia\n{OBJETO_SOCIAL_SINT_A}")


def certificado_experiencia_sint_a() -> bytes:
    """El certificado de experiencia de `SINT-A`: tres páginas, la 2 solo imagen, con el contrato `SINT-C-001`."""
    return pliego_sint(
        3,
        f"SINT-A certificado de experiencia\nContrato SINT-C-001\n{OBJETO_CONTRATO_SINT_C_001}",
        paginas_sin_texto=[2],
    )


class VarianteTabla(StrEnum):
    """Las tablas sintéticas de `normalizar-tablas`."""

    encabezado_arriba = "encabezado_arriba"
    columnas_vacias = "columnas_vacias"
    encabezado_partido = "encabezado_partido"
    encabezado_abajo = "encabezado_abajo"
    encabezado_izquierda = "encabezado_izquierda"
    encabezado_derecha = "encabezado_derecha"
    continuacion = "continuacion"
    numero_de_fila = "numero_de_fila"
    girada_sin_rotate = "girada_sin_rotate"
    celdas_verticales = "celdas_verticales"


_INDICADORES = (
    ("SINT Indicador", "SINT Formula", "SINT Minimo"),
    ("SINT liquidez", "SINT activo sobre pasivo", "1,50"),
    ("SINT endeudamiento", "SINT pasivo sobre activo", "0,70"),
    ("SINT cobertura", "SINT utilidad sobre intereses", "2,00"),
)
# Las filas de cada página de cada variante.
_TABLAS: dict[VarianteTabla, tuple[tuple[tuple[str, ...], ...], ...]] = {
    VarianteTabla.encabezado_arriba: (_INDICADORES,),
    VarianteTabla.girada_sin_rotate: (_INDICADORES,),
    VarianteTabla.columnas_vacias: (
        (
            ("SINT Documento", "", "SINT Responsable"),
            ("SINT acta", "", "SINT gerente"),
            ("SINT poliza", "", "SINT contador"),
        ),
    ),
    VarianteTabla.encabezado_partido: (
        (
            ("SINT Nombre", "SINT Valor", "SINT Puntaje"),
            ("SINT del indicador", "SINT minimo", "SINT maximo"),
            ("SINT liquidez", "1,50", "10"),
            ("SINT endeudamiento", "0,70", "20"),
        ),
    ),
    VarianteTabla.encabezado_abajo: (
        (("SINT liquidez", "1,50"), ("SINT endeudamiento", "0,70"), ("SINT Indicador", "SINT Minimo")),
    ),
    VarianteTabla.encabezado_izquierda: (
        (
            ("SINT Minimo", "1,50", "0,70"),
            ("SINT Indicador", "SINT liquidez", "SINT endeudamiento"),
            ("SINT Puntaje", "10", "20"),
        ),
    ),
    VarianteTabla.encabezado_derecha: (
        (
            ("1,50", "0,70", "SINT Minimo"),
            ("SINT liquidez", "SINT endeudamiento", "SINT Indicador"),
            ("10", "20", "SINT Puntaje"),
        ),
    ),
    VarianteTabla.continuacion: (
        (
            ("SINT Item", "SINT Indicador", "SINT Minimo"),
            ("1", "SINT liquidez", "1,50"),
            ("2", "SINT endeudamiento", "0,70"),
        ),
        (("3", "SINT cobertura", "2,00"), ("4", "SINT capital", "3,00")),
    ),
    VarianteTabla.numero_de_fila: (
        (
            ("SINT N", "SINT Requisito", "SINT Soporte"),
            ("1", "SINT garantia de seriedad", "SINT poliza"),
            ("2", "SINT registro mercantil", "SINT certificado"),
        ),
    ),
    VarianteTabla.celdas_verticales: (
        (
            ("SINT riesgo", "SINT causa", "SINT efecto"),
            ("SINT demora", "SINT lluvia", "SINT sobrecosto"),
            ("SINT paro", "SINT huelga", "SINT retraso"),
        ),
    ),
}
# Las variantes cuyo encabezado va en negrita.
_EN_NEGRITA = frozenset({VarianteTabla.encabezado_arriba, VarianteTabla.columnas_vacias, VarianteTabla.continuacion})


def _tabla_con_bordes(
    lienzo: Canvas, variante: VarianteTabla, filas: Sequence[Sequence[str]], pagina: int, arriba: float
) -> None:
    """Una línea de texto y, debajo, la tabla desde `arriba` (coordenada `y` del lienzo)."""
    verticales = variante is VarianteTabla.celdas_verticales
    numerada = variante is VarianteTabla.numero_de_fila
    anchos = [60.0] * 3 if verticales else [60.0, 170.0, 130.0] if numerada else [160.0] * len(filas[0])
    alto = 130.0 if verticales else float(ALTO_FILA)
    equis = list(accumulate(anchos, initial=72.0))
    lienzo.setFont("Helvetica", 10)
    lienzo.drawString(72, arriba + 30, f"{PREFIJO}anexo de prueba, hoja {pagina}")
    for i in range(len(filas) + 1):
        lienzo.line(equis[0], arriba - i * alto, equis[-1], arriba - i * alto)
    for j, x in enumerate(equis):
        # En `numero_de_fila` la línea entre el número y el requisito solo está en la fila de encabezado.
        lienzo.line(x, arriba, x, arriba - (alto if numerada and j == 1 else alto * len(filas)))
    for i, fila in enumerate(filas):
        negrita = i == 0 and pagina == 1 and variante in _EN_NEGRITA
        lienzo.setFont("Helvetica-Bold" if negrita else "Helvetica", 10)
        for j, texto in enumerate(fila):
            if not verticales:
                lienzo.drawString(equis[j] + 6, arriba - i * alto - 16, texto)
                continue
            lienzo.saveState()
            lienzo.translate(equis[j] + 34, arriba - (i + 1) * alto + 10)
            lienzo.rotate(90)
            lienzo.drawString(0, 0, texto)
            lienzo.restoreState()


def tabla_sint(variante: VarianteTabla) -> bytes:
    """El PDF de la variante: una tabla con bordes por página. `girada_sin_rotate` gira todo, sin `/Rotate`."""
    variante = VarianteTabla(variante)
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}tabla")
    ancho, alto = LETTER
    for pagina, filas in enumerate(_TABLAS[variante], start=1):
        if variante is VarianteTabla.girada_sin_rotate:
            lienzo.translate(ancho, 0)
            lienzo.rotate(90)  # el lienzo queda apaisado: `ancho` de alto
            _tabla_con_bordes(lienzo, variante, filas, pagina, ancho - TOPE_TABLA)
        else:
            _tabla_con_bordes(lienzo, variante, filas, pagina, alto - TOPE_TABLA)
        lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _tabla_html(filas: Sequence[Sequence[str]], etiqueta: str = "td") -> str:
    return "".join("<tr>" + "".join(f"<{etiqueta}>{c}</{etiqueta}>" for c in fila) + "</tr>" for fila in filas)


_ENCABEZADO_OCR = ("Proceso", "Indicador", "Formula", "Minimo", "Maximo", "Unidad", "Puntaje", "Observacion")
_FILAS_OCR = (
    ("MC-032", "liquidez", "activo sobre pasivo", "1,50", "3,00", "veces", "10", "cumple"),
    ("MC-033", "endeudamiento", "pasivo sobre activo", "0,10", "0,70", "pct", "20", "revisar"),
    ("MC-034", "cobertura", "utilidad neta", "2,00", "5,00", "veces", "30", "pendiente"),
)


def _sint(celda: str) -> str:
    """Las palabras llevan el prefijo; las cifras, no."""
    if celda[0].isdigit():
        return celda
    return f"SINT-{celda}" if celda.startswith("MC-") else f"SINT {celda}"


TABLA_INDICADORES_HTML = (
    "<table>"
    + _tabla_html([[_sint(c) for c in _ENCABEZADO_OCR]], "th")
    + _tabla_html([[_sint(c) for c in fila] for fila in _FILAS_OCR])
    + "</table>"
)
TABLA_SIN_ESTRUCTURA_HTML = (
    "<table>"
    + _tabla_html(
        [[f"SINT-{fila}{n}" for n in range(1, celdas + 1)] for fila, celdas in zip("abcd", (4, 4, 1, 7), strict=True)]
    )
    + "</table>"
)


class VarianteFondo(StrEnum):
    """Los PDF sintéticos de `fondos-y-texto-superpuesto`."""

    parrafo = "parrafo"
    celda_de_varios_renglones = "celda_de_varios_renglones"
    fondo_gris_por_renglon = "fondo_gris_por_renglon"
    celdas_de_color = "celdas_de_color"
    lineas_de_relleno = "lineas_de_relleno"
    recuadro = "recuadro"
    numero_encima = "numero_encima"
    filas_alternas = "filas_alternas"


_X_FONDO = 72.0
_ARRIBA_FONDO = 700.0
_RENGLON_PT = 14.0
# Las celdas de una tabla de bordes finos son tuplas de renglones; la primera fila es el encabezado.
FilasDeRenglones = Sequence[Sequence[tuple[str, ...]]]
# Pinta el fondo del renglón de la celda (fila, columna): recibe la `x` y el ancho de la celda y la `y` del relleno.
FondoDeRenglon = Callable[[int, int, float, float, float], None]


def _relleno(
    lienzo: Canvas, color: float | tuple[float, float, float], caja: tuple[float, float, float, float]
) -> None:
    """Un rectángulo (`x`, `y`, ancho, alto) con relleno (gris o RGB) y sin trazo."""
    lienzo.saveState()
    if isinstance(color, tuple):
        lienzo.setFillColorRGB(*color)
    else:
        lienzo.setFillGray(color)
    lienzo.rect(*caja, stroke=0, fill=1)
    lienzo.restoreState()


def _renglon(lienzo: Canvas, x: float, y: float, texto: str, negrita: bool = False) -> None:
    lienzo.setFont("Helvetica-Bold" if negrita else "Helvetica", 10)
    lienzo.drawString(x, y, texto)


def _bordes_finos(
    lienzo: Canvas, arriba: float, anchos: Sequence[float], altos: Sequence[float]
) -> tuple[list[float], list[float]]:
    """Una rejilla de rellenos negros de 0,5 pt; devuelve las `x` de las columnas y las `y` de las filas."""
    equis = list(accumulate(anchos, initial=_X_FONDO))
    yes = [arriba - alto for alto in accumulate(altos, initial=0.0)]
    for y in yes:
        _relleno(lienzo, 0, (equis[0], y - 0.25, equis[-1] - equis[0], 0.5))
    for x in equis:
        _relleno(lienzo, 0, (x - 0.25, yes[-1], 0.5, yes[0] - yes[-1]))
    return equis, yes


def _tabla_de_bordes_finos(
    lienzo: Canvas,
    arriba: float,
    anchos: Sequence[float],
    altos: Sequence[float],
    filas: FilasDeRenglones,
    fondo: FondoDeRenglon | None = None,
) -> None:
    equis, yes = _bordes_finos(lienzo, arriba, anchos, altos)
    for i, fila in enumerate(filas):
        for j, celda in enumerate(fila):
            for k, linea in enumerate(celda):
                base = yes[i] - 15 - _RENGLON_PT * k
                if fondo:
                    fondo(i, j, equis[j], anchos[j], base - 4)
                _renglon(lienzo, equis[j] + 6, base, linea, negrita=i == 0)


def _tabla_sin_lineas(
    lienzo: Canvas,
    ancho: float,
    filas: Sequence[Sequence[str]],
    colores: Sequence[float | tuple[float, float, float]],
) -> None:
    """Celdas contiguas de `ancho` x 24, cada una un relleno del color de su fila."""
    for i, (fila, color) in enumerate(zip(filas, colores, strict=True)):
        for j, celda in enumerate(fila):
            x, y = _X_FONDO + ancho * j, _ARRIBA_FONDO - ALTO_FILA * (i + 1)
            _relleno(lienzo, color, (x, y, ancho, ALTO_FILA))
            _renglon(lienzo, x + 6, y + 8, celda, negrita=i == 0)


def _en_una_linea(filas: Sequence[Sequence[str]]) -> list[list[tuple[str, ...]]]:
    return [[(celda,) for celda in fila] for fila in filas]


def _fondo_parrafo(lienzo: Canvas) -> None:
    lineas = (
        "SINT Condiciones generales del proceso",
        "SINT El proponente debe presentar la oferta completa y firmada por su representante",
        "SINT legal dentro del plazo previsto en el cronograma del proceso, junto con todos",
        "SINT los anexos que la entidad publica para este proceso de seleccion abreviada.",
    )
    for i, linea in enumerate(lineas):
        base = _ARRIBA_FONDO - _RENGLON_PT * i
        for x in (_X_FONDO, _X_FONDO + 234):
            _relleno(lienzo, 1, (x, base - 4, 234, _RENGLON_PT))
        _renglon(lienzo, _X_FONDO, base, linea)


def _fondo_celda_de_varios_renglones(lienzo: Canvas) -> None:
    def fondo(i: int, j: int, x: float, ancho: float, y: float) -> None:
        if (i, j) == (1, 1):
            _relleno(lienzo, 1, (x + 0.5, y, ancho - 1, _RENGLON_PT))

    renglones = (
        "SINT El proponente debe constituir la garantia",
        "SINT de seriedad de la oferta por el diez",
        "SINT por ciento del presupuesto oficial.",
    )
    filas = (
        (("SINT Item",), ("SINT Requisito",), ("SINT Soporte",)),
        (("1",), renglones, ("SINT poliza",)),
        (("2",), ("SINT registro mercantil",), ("SINT certificado",)),
    )
    _tabla_de_bordes_finos(lienzo, _ARRIBA_FONDO, (60, 300, 108), (24, 52, 24), filas, fondo)


def _fondo_gris_por_renglon(lienzo: Canvas) -> None:
    def fondo(i: int, j: int, x: float, ancho: float, y: float) -> None:
        if i and j in (0, 2):
            _relleno(lienzo, 0.85 if j == 0 else 0.75, (x + 5.5, y, ancho - 11, _RENGLON_PT))

    filas = (
        (("SINT Rotulo",), ("SINT Exigencia",), ("SINT Soporte",)),
        (("SINT capacidad", "SINT financiera"), ("SINT liquidez de 1,50",), ("SINT balance", "SINT auditado")),
        (("SINT capacidad", "SINT juridica"), ("SINT vigencia de 2 anios",), ("SINT certificado", "SINT vigente")),
    )
    _tabla_de_bordes_finos(lienzo, _ARRIBA_FONDO, (150, 168, 150), (24, 38, 38), filas, fondo)


def _fondo_celdas_de_color(lienzo: Canvas) -> None:
    filas = (("SINT Cargo", "SINT Cantidad", "SINT Anios"), ("SINT director", "1", "5"), ("SINT analista", "2", "3"))
    _tabla_sin_lineas(lienzo, 150, filas, ((0.6, 0.75, 0.9), 0.85, 0.85))


def _fondo_lineas_de_relleno(lienzo: Canvas) -> None:
    filas = (("SINT Equipo", "SINT Cantidad", "SINT Meses"), ("SINT servidor", "2", "12"), ("SINT portatil", "4", "6"))
    _tabla_de_bordes_finos(lienzo, _ARRIBA_FONDO, (150, 150, 150), (24, 24, 24), _en_una_linea(filas))


def _fondo_filas_alternas(lienzo: Canvas) -> None:
    filas = (
        ("SINT Indicador", "SINT Minimo"),
        ("SINT liquidez", "1,50"),
        ("SINT endeudamiento", "0,70"),
        ("SINT cobertura", "2,00"),
    )
    _tabla_sin_lineas(lienzo, 200, filas, (0.75, 1, 0.85, 1))


def _fondo_recuadro(lienzo: Canvas) -> None:
    aviso = (
        "SINT Aviso importante para los interesados",
        "SINT las ofertas se reciben solo por la plataforma",
        "SINT no se admiten propuestas entregadas en papel",
    )
    lienzo.setLineWidth(1)
    for i, linea in enumerate(aviso):
        y = _ARRIBA_FONDO - ALTO_FILA * (i + 1)
        lienzo.rect(_X_FONDO, y, 20, ALTO_FILA, stroke=1, fill=0)
        lienzo.rect(_X_FONDO + 20, y, 448, ALTO_FILA, stroke=1, fill=0)
        _renglon(lienzo, _X_FONDO + 26, y + 8, linea)
    documentos = (("SINT Documento", "SINT Folios"), ("SINT acta", "3"), ("SINT poliza", "8"))
    _tabla_de_bordes_finos(lienzo, 560, (234, 234), (24, 24, 24), _en_una_linea(documentos))


def _fondo_numero_encima(lienzo: Canvas) -> None:
    carta = "SINT El proponente debe firmar la carta de presentacion"
    _renglon(lienzo, _X_FONDO, 730, carta)
    _renglon(lienzo, _X_FONDO + stringWidth("SINT El proponente debe f", "Helvetica", 10), 730, "14", negrita=True)
    requisitos = (
        ("SINT Requisito", "SINT Soporte"),
        ("SINT garantia de seriedad de la oferta", "SINT poliza"),
        ("SINT registro mercantil vigente", "SINT certificado"),
    )
    _tabla_de_bordes_finos(lienzo, _ARRIBA_FONDO, (318, 150), (24, 24, 24), _en_una_linea(requisitos))
    x = _X_FONDO + 6 + stringWidth("SINT garantia de s", "Helvetica", 10)
    _renglon(lienzo, x, _ARRIBA_FONDO - ALTO_FILA - 15, "27", negrita=True)


_FONDOS: dict[VarianteFondo, Callable[[Canvas], None]] = {
    VarianteFondo.parrafo: _fondo_parrafo,
    VarianteFondo.celda_de_varios_renglones: _fondo_celda_de_varios_renglones,
    VarianteFondo.fondo_gris_por_renglon: _fondo_gris_por_renglon,
    VarianteFondo.celdas_de_color: _fondo_celdas_de_color,
    VarianteFondo.lineas_de_relleno: _fondo_lineas_de_relleno,
    VarianteFondo.recuadro: _fondo_recuadro,
    VarianteFondo.numero_encima: _fondo_numero_encima,
    VarianteFondo.filas_alternas: _fondo_filas_alternas,
}


def texto_con_fondo_sint(variante: VarianteFondo) -> bytes:
    """El PDF de una página de la variante."""
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setTitle(f"{PREFIJO}fondo")
    _FONDOS[VarianteFondo(variante)](lienzo)
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


class VarianteEntrePaginas(StrEnum):
    """Las tablas entre páginas de EBI-160. Las medidas están en `test_encabezados_entre_paginas`."""

    encabezado_al_final = "encabezado_al_final"
    tabla_independiente = "tabla_independiente"
    fila_cortada = "fila_cortada"
    titulo_combinado = "titulo_combinado"
    fila_total = "fila_total"
    columnas_desplazadas = "columnas_desplazadas"


_COLUMNAS_ENTRE = (72, 222, 372, 522)
_COLUMNAS_CORTADA = (72, 142, 402, 522)
# (alto, verticales, celdas); una celda es un texto o sus renglones.
_FilaEntre = tuple[float, tuple[float, ...], tuple[str | tuple[str, ...], ...]]


def _fila_entre(
    *celdas: str | tuple[str, ...], xs: tuple[float, ...] = _COLUMNAS_ENTRE, alto: float = 24
) -> _FilaEntre:
    return alto, xs, celdas


def _texto_entre(lienzo: Canvas, x: float, y: float, texto: str, negrita: bool = False) -> None:
    lienzo.setFont("Helvetica-Bold" if negrita else "Helvetica", 10)
    lienzo.drawString(x, y, texto)


def _tabla_entre(lienzo: Canvas, arriba: float, filas: Sequence[_FilaEntre], negritas: Sequence[int] = ()) -> None:
    y = arriba
    lienzo.line(72, y, 522, y)
    for n, (alto, xs, celdas) in enumerate(filas):
        for x in xs:
            lienzo.line(x, y, x, y - alto)
        for x, celda in zip(xs, celdas, strict=False):
            for k, renglon in enumerate((celda,) if isinstance(celda, str) else celda):
                if renglon:
                    _texto_entre(lienzo, x + 6, y - 16 - 14 * k, renglon, n in negritas)
        y -= alto
        lienzo.line(72, y, 522, y)


def _entre_encabezado_al_final(c: Canvas) -> None:
    _texto_entre(c, 72, 720, "SINT Equipo de trabajo minimo del proceso")
    _tabla_entre(c, 130, [_fila_entre("SINT Cargo", "SINT Perfil", "SINT Cantidad")])
    c.showPage()
    _tabla_entre(
        c,
        720,
        [
            _fila_entre("SINT director", "SINT ingeniero", "SINT uno"),
            _fila_entre("SINT analista", "SINT tecnologo", "2"),
            _fila_entre("SINT gestor", "SINT administrador", "3"),
        ],
    )
    _texto_entre(c, 72, 610, "SINT Fin del equipo de trabajo")


def _entre_tabla_independiente(c: Canvas) -> None:
    cab = _fila_entre("SINT Indicador", "SINT Formula", "SINT Minimo")
    _tabla_entre(c, 700, [cab, _fila_entre("SINT liquidez", "SINT activo", "1,50")], negritas=(0,))
    c.showPage()
    _texto_entre(c, 72, 680, "SINT Documentos que acompanan la oferta")
    _tabla_entre(
        c,
        650,
        [
            _fila_entre("SINT acta", "SINT gerente", "SINT original"),
            _fila_entre("SINT poliza", "SINT contador", "SINT copia"),
        ],
    )
    c.showPage()
    _texto_entre(c, 72, 680, "SINT Cronograma de la seleccion")
    _tabla_entre(
        c,
        650,
        [_fila_entre("SINT Etapa", "SINT Lugar", "SINT Dias"), _fila_entre("SINT cierre", "SINT plataforma", "5")],
        negritas=(0,),
    )
    c.showPage()
    xs = (72, 172, 422, 522)
    _tabla_entre(
        c,
        720,
        [
            _fila_entre("SINT anexo", "SINT carta de compromiso", "SINT firmado", xs=xs),
            _fila_entre("SINT formato", "SINT declaracion juramentada", "SINT escaneado", xs=xs),
        ],
    )


_COLUMNAS_CORTADA = (72, 142, 402, 522)


def _marco_entre(lienzo: Canvas, n: int) -> None:
    _texto_entre(lienzo, 72, 690, "SINT Entidad Alfa - pliego de condiciones")
    _texto_entre(lienzo, 72, 100, f"SINT pagina {n} de 9")


def _entre_fila_cortada(c: Canvas) -> None:
    _marco_entre(c, 1)
    _tabla_entre(
        c,
        230,
        [
            _fila_entre("SINT Item", "SINT Requisito", "SINT Soporte", xs=_COLUMNAS_CORTADA),
            _fila_entre("1", "SINT registro mercantil vigente", "SINT certificado", xs=_COLUMNAS_CORTADA),
            _fila_entre(
                "2",
                ("SINT El proponente debe constituir la garantia", "SINT de seriedad de la oferta por el diez"),
                "SINT poliza",
                xs=_COLUMNAS_CORTADA,
                alto=52,
            ),
        ],
        negritas=(0,),
    )
    c.showPage()
    _marco_entre(c, 2)
    _tabla_entre(
        c,
        660,
        [
            _fila_entre(
                "",
                ("SINT por ciento del presupuesto oficial y por", "SINT todo el plazo del proceso."),
                "SINT original",
                xs=_COLUMNAS_CORTADA,
                alto=38,
            ),
            _fila_entre("3", "SINT carta de presentacion", "SINT formato", xs=_COLUMNAS_CORTADA),
        ],
    )


def _titulo_entre() -> _FilaEntre:
    return _fila_entre("SINT Capacidad financiera del proponente", xs=(72, 522))


def _entre_titulo_combinado(c: Canvas) -> None:
    cab = _fila_entre("SINT Indicador", "SINT Formula", "SINT Minimo")
    _tabla_entre(
        c,
        700,
        [
            _titulo_entre(),
            cab,
            _fila_entre("SINT liquidez", "SINT activo sobre pasivo", "1,50"),
            _fila_entre("SINT endeudamiento", "SINT pasivo sobre activo", "0,70"),
        ],
        negritas=(0, 1),
    )
    c.showPage()
    _tabla_entre(
        c,
        720,
        [
            _titulo_entre(),
            cab,
            _fila_entre("SINT cobertura", "SINT utilidad sobre gasto", "2,00"),
            _fila_entre("SINT capital", "SINT activo menos pasivo", "3,00"),
        ],
        negritas=(0, 1),
    )


def _entre_fila_total(c: Canvas) -> None:
    _tabla_entre(
        c,
        700,
        [
            _fila_entre("SINT Presupuesto oficial del proceso", xs=(72, 522)),
            _fila_entre("SINT Numero rubro", "SINT Nombre", "SINT Valor"),
            _fila_entre("SINT 2.1", "SINT licencias", "1.000.000"),
            _fila_entre("SINT 2.2", "SINT soporte", "2.500.000"),
            _fila_entre("SINT TOTAL presupuesto oficial", "3.500.000", xs=(72, 372, 522)),
        ],
        negritas=(0, 1),
    )


def _entre_columnas_desplazadas(c: Canvas) -> None:
    xs = (72, 227, 366, 522)
    _tabla_entre(
        c,
        700,
        [
            _fila_entre("SINT Equipo", "SINT Cantidad", "SINT Meses"),
            _fila_entre("SINT servidor", "2", "12", xs=xs),
            _fila_entre("SINT portatil", "4", "6", xs=xs),
            _fila_entre("SINT impresora", "1", "3", xs=xs),
        ],
        negritas=(0,),
    )


def tabla_entre_paginas_sint(variante: VarianteEntrePaginas) -> bytes:
    """PDF sintético de tablas a caballo entre páginas (change `encabezados-entre-paginas`)."""
    dibujos: dict[VarianteEntrePaginas, Callable[[Canvas], None]] = {
        VarianteEntrePaginas.encabezado_al_final: _entre_encabezado_al_final,
        VarianteEntrePaginas.tabla_independiente: _entre_tabla_independiente,
        VarianteEntrePaginas.fila_cortada: _entre_fila_cortada,
        VarianteEntrePaginas.titulo_combinado: _entre_titulo_combinado,
        VarianteEntrePaginas.fila_total: _entre_fila_total,
        VarianteEntrePaginas.columnas_desplazadas: _entre_columnas_desplazadas,
    }
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    dibujos[variante](lienzo)
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()
