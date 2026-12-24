"""OCR de las páginas sin texto (FR-05, ADR-006, ADR-008 §3.11): la interfaz, sus dos motores y el render.

Las cajas de `PaginaOcr` van en puntos PDF con el origen arriba a la izquierda, como las del lector de PDF. Lo que
devuelve el servidor no es de fiar: se acota y se valida, y si no cumple es `OcrNoDisponible`.
"""

import base64
import binascii
import json
import math
import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Protocol

import httpx
import pypdfium2  # type: ignore[import-untyped]  # no publica tipos

from secopilot.lectores.comun import Caja, LecturaFallida
from secopilot.lectores.html import filas_de_tablas, texto_de_fragmento

DPI = 300
PUNTOS_POR_PULGADA = 72
CAUSA_ILEGIBLE = "lectura:pdf_ilegible"
# Una página carta a 300 DPI son 8,4 Mpx; con 40 Mpx el mapa de bits pide unos 120 MB.
PIXELES_MAX = 40_000_000
# Topes de la respuesta del servidor para una página.
RESPUESTA_MAX = 5 * 1024 * 1024
BLOQUES_MAX_PAGINA = 2000
TABLAS_MAX_PAGINA = 200
TABLA_HTML_MAX = 200_000
ORDEN_MAX = 1_000_000
# El servidor es local: si no acepta la conexión en este tiempo, no está.
TIEMPO_CONEXION_S = 5.0
# Lectura en el worker: el servidor lee una página cada vez y sigue con la que se abandona, así que una página lenta
# cortada antes de tiempo volvería a fallar en el reintento.
TIEMPO_LECTURA_WORKER_S = 600.0
# Más que cualquier página: con este recorte, lo que pdfium muestra es la `MediaBox`, también la heredada.
_SIN_RECORTE = (-1e6, -1e6, 1e6, 1e6)
VERSION_HTTP = "paddleocr-vl-1.6"
VERSION_DETERMINISTA = "determinista-1"
# Dónde guardan las fábricas `SINT-` el texto de cada página, en los metadatos `Keywords` del PDF.
PREFIJO_SINT = "SINT-OCR:"

# pdfium no admite llamadas a la vez desde varios hilos. No se retiene mientras trabaja el motor.
_CERROJO_PDFIUM = threading.Lock()


class OcrNoDisponible(Exception):
    """El motor no respondió, o lo que respondió no se puede usar."""


@dataclass(frozen=True)
class EntradaOcr:
    """Una página para el motor: su imagen a 300 DPI, su número y el PDF original (solo lo usa el determinista)."""

    imagen_png: bytes
    numero_pagina: int
    documento: bytes


@dataclass(frozen=True)
class BloqueOcr:
    texto: str
    caja: Caja
    orden: int | None = None  # posición en el orden de lectura del motor


@dataclass(frozen=True)
class TablaOcr:
    html: str
    caja: Caja
    orden: int | None = None


@dataclass(frozen=True)
class PaginaOcr:
    bloques: list[BloqueOcr]
    tablas: list[TablaOcr]


class MotorOcr(Protocol):
    """Un motor de OCR. `version` entra en la clave de la caché: otra versión vuelve a leer."""

    version: str

    def reconocer(self, entrada: EntradaOcr) -> PaginaOcr:
        """El texto y las tablas de la página, con las cajas en puntos PDF. `OcrNoDisponible` si no puede."""
        ...


def renderizar(documento: bytes, numero: int) -> bytes | None:
    """La página `numero` (desde 1) en PNG a 300 DPI, con sus campos de formulario.

    La imagen es la de la `MediaBox`, no la de la `CropBox`: así sus coordenadas son las del lector de PDF. `None` si
    pasa de `PIXELES_MAX` o pdfium no puede con esa página; `LecturaFallida` si no puede abrir el documento.
    """
    with _CERROJO_PDFIUM:
        try:
            pdf = pypdfium2.PdfDocument(documento)
        except pypdfium2.PdfiumError:
            raise LecturaFallida(CAUSA_ILEGIBLE) from None
        try:
            with suppress(pypdfium2.PdfiumError):  # un formulario roto no impide leer las páginas
                pdf.init_forms()  # antes de cargar páginas: sin esto, los campos rellenados no se dibujan
            try:
                return _png(pdf, numero - 1)
            except pypdfium2.PdfiumError:
                return None
        finally:
            pdf.close()  # cierra también la página y su mapa de bits


def _png(pdf: Any, indice: int) -> bytes | None:
    escala = DPI / PUNTOS_POR_PULGADA
    pagina = pdf[indice]
    pagina.set_cropbox(*_SIN_RECORTE)
    pagina.close()
    pagina = pdf[indice]  # las medidas se calculan al cargar la página
    ancho, alto = pagina.get_size()
    if math.ceil(ancho * escala) * math.ceil(alto * escala) > PIXELES_MAX:
        return None
    imagen = pagina.render(scale=escala).to_pil()
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    return salida.getvalue()


def filas_de_tabla(html: str) -> list[str]:
    """Cada `<tr>` con sus celdas unidas por ` | `, sin las filas vacías (EBI-135 lo sustituye)."""
    try:
        filas = filas_de_tablas(html)
    except LecturaFallida:
        raise OcrNoDisponible("tabla fuera de los topes") from None
    return [" | ".join(celdas) for celdas in filas if any(celdas)]


def texto_de_tabla(html: str) -> str:
    """El texto de una tabla de la que no salen filas, para no perderlo."""
    try:
        return texto_de_fragmento(html)
    except LecturaFallida:
        raise OcrNoDisponible("tabla fuera de los topes") from None


def _exigir(condicion: bool) -> None:
    if not condicion:
        raise OcrNoDisponible("respuesta del OCR mal formada")


def _numero(valor: Any) -> float:
    _exigir(isinstance(valor, int | float) and not isinstance(valor, bool))
    try:
        numero = float(valor)
    except OverflowError:
        raise OcrNoDisponible("respuesta del OCR mal formada") from None
    _exigir(math.isfinite(numero))
    return numero


def _caja(valor: Any, puntos: float) -> Caja:
    _exigir(isinstance(valor, list) and len(valor) == 4)
    x0, y0, x1, y1 = (max(_numero(v), 0.0) * puntos for v in valor)
    _exigir(x0 <= x1 and y0 <= y1)
    return Caja(x0, y0, x1, y1)


def _texto(valor: Any) -> str:
    _exigir(isinstance(valor, str))
    try:
        valor.encode()  # un sustituto suelto (`\ud800`) no se puede guardar
    except UnicodeEncodeError:
        raise OcrNoDisponible("respuesta del OCR mal formada") from None
    return str(valor)


def _orden(valor: Any) -> int | None:
    if valor is None:
        return None
    _exigir(type(valor) is int and 0 <= valor < ORDEN_MAX)
    return int(valor)


def _elementos(datos: dict[str, Any], clave: str, maximo: int) -> list[dict[str, Any]]:
    elementos = datos.get(clave)
    _exigir(isinstance(elementos, list) and len(elementos) <= maximo)
    assert isinstance(elementos, list)  # noqa: S101 - ya exigido
    _exigir(all(isinstance(e, dict) for e in elementos))
    return elementos


def pagina_desde_json(datos: Any) -> PaginaOcr:
    """La página del JSON del servidor o de la caché; las cajas en píxeles se pasan a puntos con su `dpi`."""
    _exigir(isinstance(datos, dict))
    dpi = _numero(datos.get("dpi"))
    _exigir(dpi > 0)
    puntos = PUNTOS_POR_PULGADA / dpi
    bloques = [
        BloqueOcr(_texto(b.get("texto")), _caja(b.get("caja"), puntos), _orden(b.get("orden")))
        for b in _elementos(datos, "bloques", BLOQUES_MAX_PAGINA)
    ]
    tablas = []
    for tabla in _elementos(datos, "tablas", TABLAS_MAX_PAGINA):
        html = _texto(tabla.get("html"))
        _exigir(len(html) <= TABLA_HTML_MAX)
        tablas.append(TablaOcr(html, _caja(tabla.get("caja"), puntos), _orden(tabla.get("orden"))))
    return PaginaOcr(bloques, tablas)


def pagina_a_json(pagina: PaginaOcr) -> dict[str, Any]:
    """La página como la guarda la caché: con las cajas ya en puntos (`dpi` 72)."""

    def elemento(clave: str, valor: str, c: Caja, orden: int | None) -> dict[str, Any]:
        datos: dict[str, Any] = {clave: valor, "caja": [c.x0, c.y0, c.x1, c.y1]}
        return datos if orden is None else {**datos, "orden": orden}

    return {
        "bloques": [elemento("texto", b.texto, b.caja, b.orden) for b in pagina.bloques],
        "tablas": [elemento("html", t.html, t.caja, t.orden) for t in pagina.tablas],
        "dpi": PUNTOS_POR_PULGADA,
    }


class MotorOcrHttp:
    """El servidor local de OCR (`ocr/`): `POST {url}/ocr` con el PNG (S2-plan §4.5).

    Un error de red, de tiempo o un 5xx se reintenta aquí (`intentos` en total); lo demás falla a la primera.
    """

    version = VERSION_HTTP

    def __init__(self, url: str, timeout_s: float = 120, intentos: int = 2, espera_s: float = 2) -> None:
        self._url = f"{url.rstrip('/')}/ocr"
        self._timeout_s = timeout_s
        self._intentos = intentos
        self._espera_s = espera_s

    def reconocer(self, entrada: EntradaOcr) -> PaginaOcr:
        for intento in range(self._intentos):
            if intento:
                time.sleep(self._espera_s)
            try:
                cuerpo = self._pedir(entrada.imagen_png)
            except httpx.TransportError:
                continue
            except (httpx.HTTPError, httpx.InvalidURL):
                raise OcrNoDisponible("petición al OCR fallida") from None
            if cuerpo is None:  # 5xx
                continue
            try:
                datos = json.loads(cuerpo)
            except (ValueError, RecursionError):
                raise OcrNoDisponible("respuesta del OCR mal formada") from None
            return pagina_desde_json(datos)
        raise OcrNoDisponible("el OCR no responde")

    def _pedir(self, png: bytes) -> bytes | None:
        """El cuerpo de la respuesta, leído con tope; `None` si es un 5xx."""
        cabeceras = {"Content-Type": "image/png", "Accept-Encoding": "identity"}
        # El servidor es local: sin `trust_env`, un proxy del entorno no ve las páginas.
        tiempos = httpx.Timeout(self._timeout_s, connect=min(self._timeout_s, TIEMPO_CONEXION_S))
        with (
            httpx.Client(timeout=tiempos, trust_env=False) as cliente,
            cliente.stream("POST", self._url, content=png, headers=cabeceras) as respuesta,
        ):
            if respuesta.status_code >= 500:
                return None
            if respuesta.status_code != 200:
                raise OcrNoDisponible(f"el OCR respondió {respuesta.status_code}")
            cuerpo = bytearray()
            for trozo in respuesta.iter_bytes():
                cuerpo += trozo
                if len(cuerpo) > RESPUESTA_MAX:
                    raise OcrNoDisponible("respuesta del OCR demasiado grande")
            return bytes(cuerpo)


def _metadatos(documento: bytes) -> str:
    with _CERROJO_PDFIUM:
        try:
            pdf = pypdfium2.PdfDocument(documento)
            try:
                return str(pdf.get_metadata_value("Keywords"))
            finally:
                pdf.close()
        except pypdfium2.PdfiumError:
            return ""


def _pagina_sint(documento: bytes, numero: int) -> PaginaOcr:
    """El texto que la fábrica guardó para esa página; vacía sin metadatos o si no se entienden."""
    claves = _metadatos(documento)
    if not claves.startswith(PREFIJO_SINT):
        return PaginaOcr([], [])
    try:
        paginas = json.loads(base64.b64decode(claves.removeprefix(PREFIJO_SINT), validate=True))
        pagina = paginas.get(str(numero), {})
        lineas = str(pagina.get("texto", "")).split("\n")
        html = str(pagina.get("tabla", ""))
    except (ValueError, binascii.Error, AttributeError):
        return PaginaOcr([], [])
    bloques = [BloqueOcr(linea, Caja(72, 72 + 24 * i, 540, 90 + 24 * i)) for i, linea in enumerate(lineas) if linea]
    return PaginaOcr(bloques, [TablaOcr(html, Caja(72, 400, 540, 600))] if html else [])


class MotorOcrDeterminista:
    """El motor de G1 a G3: devuelve lo que la fábrica guardó en el PDF (ADR-008 §3.11).

    Con `pausa_tras=N`, al entrar en la llamada N+1 espera a `continuar`.
    """

    version = VERSION_DETERMINISTA

    def __init__(self, pausa_tras: int | None = None, continuar: threading.Event | None = None) -> None:
        if pausa_tras is not None and continuar is None:
            raise ValueError("para pausar hace falta `continuar`")
        self._pausa_tras = pausa_tras
        self._continuar = continuar
        self._reconocidas = 0
        self._cerrojo = threading.Lock()

    def reconocer(self, entrada: EntradaOcr) -> PaginaOcr:
        with self._cerrojo:
            anteriores = self._reconocidas
            self._reconocidas += 1
        if self._pausa_tras is not None and anteriores >= self._pausa_tras and self._continuar is not None:
            self._continuar.wait()
        return _pagina_sint(entrada.documento, entrada.numero_pagina)
