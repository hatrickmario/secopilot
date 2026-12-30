"""Bloques de texto con localizador que produce la etapa `lectura` (FR-05). Reglas puras, sin E/S."""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import TipoPropietario

CAUSA_DOCUMENTO_RETIRADO = "lectura:documento_retirado"


class TipoBloque(StrEnum):
    """Qué es el bloque (valores del contrato).

    PDF: línea de texto, fila de tabla o el texto en diagonal de una marca de agua. Los demás formatos (S2-03) añaden
    nota al pie, celda, fórmula sin valor calculado, pregunta del cuestionario y encabezado.
    """

    texto = "texto"
    fila_tabla = "fila_tabla"
    marca_agua = "marca_agua"
    nota = "nota"
    celda = "celda"
    formula_sin_valor = "formula_sin_valor"
    pregunta = "pregunta"
    encabezado = "encabezado"


@dataclass(frozen=True)
class Bloque:
    """Un fragmento de una unidad de extracción (`pagina`; en un PDF, la página).

    `caja` es `(x0, top, x1, bottom)` en puntos, con el origen arriba a la izquierda, y solo la tiene un PDF.
    `localizador` dice dónde está en su formato (FR-05); `seccion`, el encabezado de una pregunta del cuestionario.
    `texto_extraccion`, solo en una fila de tabla con encabezado, son sus pares `encabezado: valor`: lo que recibe el
    modelo. La cita se verifica contra `texto` y, si no aparece, contra esos pares (`dominio.requisitos`).
    """

    id: UUID
    documento_id: UUID
    pagina: int
    orden: int
    tipo: TipoBloque
    texto: str
    caja: tuple[float, float, float, float] | None
    localizador: str
    seccion: str | None = None
    texto_extraccion: str | None = None


@dataclass(frozen=True)
class ResumenLectura:
    """Lo que se sabe de un documento leído: páginas, las que requieren OCR, fragmentos y calidad de cada página.

    Requiere OCR la página sin texto aparte de una marca de agua.
    """

    paginas: int
    paginas_requieren_ocr: tuple[int, ...]
    fragmentos: int | None = None  # los que dejó `indexacion`; `None` mientras el documento no se ha indexado
    # Una por página y en orden (`dominio.calidad`); `None` en las lecturas anteriores a la calidad.
    calidades: tuple[float | None, ...] | None = None


@dataclass(frozen=True)
class AvanceOcr:
    """El avance del OCR de un documento: páginas hechas de las que lo requieren."""

    hechas: int
    total: int


@dataclass(frozen=True)
class TiemposOcr:
    """Lo que tardó el OCR de una lectura: solo cuentan las páginas que leyó el motor, no las de la caché."""

    segundos: float
    paginas: int
    paralelo: int  # el máximo de páginas en OCR a la vez


@dataclass(frozen=True)
class ResultadoLectura:
    """El resultado de la etapa `lectura`: lo escribe `cerrar` junto con el estado del trabajo (ADR-008 §3.7)."""

    causa_retirado: ClassVar[str] = CAUSA_DOCUMENTO_RETIRADO

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    resumen: ResumenLectura
    bloques: tuple[Bloque, ...]
    ocr: TiemposOcr | None = None
    codigos_aviso: tuple[str, ...] = ()  # solo de un documento de licitación
    revision: int = 1  # la del trabajo: una relectura (2 o más) no se escribe en una publicada
