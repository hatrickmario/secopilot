"""Bloques de texto con localizador que produce la etapa `lectura` (FR-05). Reglas puras, sin E/S."""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import TipoPropietario

CAUSA_DOCUMENTO_RETIRADO = "lectura:documento_retirado"


class TipoBloque(StrEnum):
    """Una línea de texto, una fila de tabla o el texto en diagonal de una marca de agua (valores del contrato)."""

    texto = "texto"
    fila_tabla = "fila_tabla"
    marca_agua = "marca_agua"


@dataclass(frozen=True)
class Bloque:
    """Un fragmento de una página. `caja` es `(x0, top, x1, bottom)` en puntos, con el origen arriba a la izquierda."""

    id: UUID
    documento_id: UUID
    pagina: int
    orden: int
    tipo: TipoBloque
    texto: str
    caja: tuple[float, float, float, float]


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
class ResultadoLectura:
    """El resultado de la etapa `lectura`: lo escribe `cerrar` junto con el estado del trabajo (ADR-008 §3.7)."""

    causa_retirado: ClassVar[str] = CAUSA_DOCUMENTO_RETIRADO

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    resumen: ResumenLectura
    bloques: tuple[Bloque, ...]
