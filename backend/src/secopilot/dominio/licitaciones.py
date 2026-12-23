"""Licitaciones y la ficha de SECOP II (FR-01, FR-28). Reglas puras, sin E/S.

La fuente es una fila de la API SODA (`docs/spikes/secop-ficha.md`); aquí se decide qué fila es del código y cómo se
leen sus datos sin suponer los que no informa.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, TypedDict
from uuid import UUID

# Colombia no tiene horario de verano: la fuente da la hora local sin zona y siempre es UTC-5.
ZONA_BOGOTA = timezone(timedelta(hours=-5), "America/Bogota")

NO_DEFINIDO = "no definido"
CIFRAS_ENTERAS_DEL_PRESUPUESTO = 22  # `Numeric(24, 2)`
PRESUPUESTO_MAXIMO = Decimal(10) ** CIFRAS_ENTERAS_DEL_PRESUPUESTO
_CODIGO_VALIDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,63}")


class EstadoLicitacion(StrEnum):
    """Estado de una licitación: solo el borrador puede editarse y las empresas solo ven las publicadas."""

    borrador = "borrador"
    publicada = "publicada"


@dataclass(frozen=True)
class FichaSecop:
    """Los datos de FR-28 de un proceso. Lo que la fuente no informa es `None`, nunca un valor supuesto."""

    codigo: str
    nombre: str | None
    descripcion: str | None
    referencia: str | None
    entidad: str | None
    fase: str | None
    fecha_cierre: datetime | None
    presupuesto_oficial: Decimal | None
    url: str


@dataclass(frozen=True)
class Licitacion:
    """Una licitación tal como la guarda el repositorio. Las horas son UTC con zona."""

    id: UUID
    codigo: str
    estado: EstadoLicitacion
    ficha: FichaSecop
    creada_en: datetime
    publicada_en: datetime | None
    # Versión del ámbito de la extracción: la `version_ambito` de los trabajos de sus documentos (S1-04).
    version_extraccion: int = 1
    # Sube con cada escritura sobre el borrador; `publicar` exige que no cambie desde que comprobó (EBI-141).
    version_cambios: int = 0
    # Lo que corrigió administración (FR-28, EBI-81); `ficha` sigue siendo lo que dio SECOP II.
    fecha_cierre_usuario: datetime | None = None
    presupuesto_usuario: Decimal | None = None

    @property
    def fecha_cierre_efectiva(self) -> datetime | None:
        """La del usuario si la hay; si no, la de la fuente."""
        return self.ficha.fecha_cierre if self.fecha_cierre_usuario is None else self.fecha_cierre_usuario

    @property
    def presupuesto_efectivo(self) -> Decimal | None:
        """El del usuario si lo hay; si no, el de la fuente."""
        return self.ficha.presupuesto_oficial if self.presupuesto_usuario is None else self.presupuesto_usuario


class CorreccionUsuario(TypedDict, total=False):
    """Los valores del usuario que cambian: un campo ausente no cambia y `None` borra la corrección."""

    fecha_cierre: datetime | None
    presupuesto_oficial: Decimal | None


def validar_fecha_usuario(fecha: datetime) -> datetime:
    """La fecha con un desfase fijo, si se puede guardar y devolver igual; `ValueError` si no.

    Exige zona, un desfase en minutos enteros y que en UTC quepa en un `DATETIME` de MariaDB (año 1000 o posterior).
    """
    desfase = fecha.utcoffset()
    if desfase is None:
        raise ValueError("la fecha debe llevar zona horaria")
    if desfase % timedelta(minutes=1):
        raise ValueError("el desfase de la fecha debe ser de minutos enteros")
    try:
        anio = fecha.astimezone(UTC).year
    except OverflowError:
        raise ValueError("la fecha está fuera de rango") from None
    if anio < 1000:
        raise ValueError("la fecha está fuera de rango")
    return fecha.replace(tzinfo=timezone(desfase))


def validar_presupuesto_usuario(valor: Decimal) -> Decimal:
    """El presupuesto sin ceros sobrantes, si es mayor que 0, tiene hasta 2 decimales y cabe; `ValueError` si no.

    No se redondea: se mira el valor original cifra a cifra, sin la aritmética del contexto, que a partir de 28
    cifras redondearía más decimales de los que guarda la columna hasta un valor admisible.
    """
    if not valor.is_finite():
        raise ValueError("el presupuesto debe ser un número finito")
    signo, cifras, exponente = valor.as_tuple()
    assert isinstance(exponente, int)  # noqa: S101 - es finito
    texto = "".join(map(str, cifras))
    significativas = texto.rstrip("0")
    exponente += len(texto) - len(significativas)
    if signo or not significativas:
        raise ValueError("el presupuesto debe ser mayor que 0")
    if exponente < -2:
        raise ValueError("el presupuesto admite como mucho 2 decimales")
    if len(significativas) + exponente > CIFRAS_ENTERAS_DEL_PRESUPUESTO:
        raise ValueError("el presupuesto debe ser menor que 10^22")
    ceros = max(exponente, 0)  # un entero se escribe sin notación científica
    return Decimal((0, tuple(map(int, significativas)) + (0,) * ceros, exponente - ceros))


class LicitacionExistente(Exception):
    """Ya hay una licitación con ese código."""


class LicitacionPublicada(Exception):
    """La licitación ya está publicada: es de solo lectura."""


def normalizar_codigo(codigo: str) -> str:
    """El código como se busca y se guarda: sin espacios en los extremos y en mayúsculas.

    Así la memoria (distingue mayúsculas) y MariaDB (su collation no las distingue) tratan igual `co1.ntc.1` y
    `CO1.NTC.1`.
    """
    return codigo.strip().upper()


def codigo_valido(codigo: str) -> bool:
    """Un código de proceso: letras, cifras, puntos y guiones, sin espacios ni comillas ni comodines."""
    return _CODIGO_VALIDO.fullmatch(codigo) is not None


def coincide_codigo(url: str, codigo: str) -> bool:
    """El código aparece en la URL sin un alfanumérico ni un punto pegado a ninguno de sus dos lados."""
    return re.search(rf"(?<![A-Za-z0-9.]){re.escape(codigo)}(?![A-Za-z0-9])", url) is not None


def texto_informado(valor: Any) -> str | None:
    """El texto de la fuente, o `None` si no lo informa: ausente, vacío o «No Definido» (sin distinguir mayúsculas)."""
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto or texto.lower() == NO_DEFINIDO:
        return None
    return texto


def normalizar_decimal(valor: Decimal) -> Decimal:
    """Sin ceros a la derecha ni notación científica: `170000000.00` es `170000000`.

    Un entero se reconstruye desde `int`, que no depende de la precisión del contexto (con más de 28 dígitos,
    `quantize` lanzaría `InvalidOperation`).
    """
    if valor == valor.to_integral_value():
        return Decimal(int(valor))
    return valor.normalize()


def leer_presupuesto(valor: Any) -> Decimal | None:
    """El presupuesto de la fuente (texto o número JSON); `None` si no lo informa o no se puede guardar.

    No se informa lo que no es un número, no es finito o no cabe en la columna (`|valor| >= 10**22`). Un 0 es un 0.
    """
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int | float):
        texto: str | None = repr(valor)
    else:
        texto = texto_informado(valor)
    if texto is None:
        return None
    try:
        numero = Decimal(texto)
        if not numero.is_finite() or abs(numero) >= PRESUPUESTO_MAXIMO:
            return None
        return normalizar_decimal(numero)
    except (InvalidOperation, OverflowError, ValueError):
        return None


def leer_fecha(valor: Any) -> datetime | None:
    """La fecha de la fuente (hora de Bogotá, sin zona) como un `datetime` con zona; `None` si no la informa."""
    texto = texto_informado(valor)
    if texto is None:
        return None
    try:
        fecha = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return fecha.replace(tzinfo=ZONA_BOGOTA) if fecha.tzinfo is None else fecha


def url_de_fila(fila: Mapping[str, Any]) -> str | None:
    """`urlproceso.url` de una fila de la fuente, o `None`."""
    urlproceso = fila.get("urlproceso")
    url = urlproceso.get("url") if isinstance(urlproceso, Mapping) else urlproceso
    return url if isinstance(url, str) and url else None


def filas_del_codigo(filas: list[dict[str, Any]], codigo: str) -> list[dict[str, Any]]:
    """Las filas cuya URL contiene el código exacto, en el orden de la fuente."""
    return [fila for fila in filas if (url := url_de_fila(fila)) is not None and coincide_codigo(url, codigo)]


def ficha_desde_fila(codigo: str, fila: Mapping[str, Any]) -> FichaSecop:
    """La ficha de una fila de la fuente (columnas de `docs/spikes/secop-ficha.md`)."""
    return FichaSecop(
        codigo=codigo,
        nombre=texto_informado(fila.get("nombre_del_procedimiento")),
        descripcion=texto_informado(fila.get("descripci_n_del_procedimiento")),
        referencia=texto_informado(fila.get("referencia_del_proceso")),
        entidad=texto_informado(fila.get("entidad")),
        fase=texto_informado(fila.get("fase")),
        fecha_cierre=leer_fecha(fila.get("fecha_de_recepcion_de")),
        presupuesto_oficial=leer_presupuesto(fila.get("precio_base")),
        url=url_de_fila(fila) or "",
    )


def en_utc(momento: datetime) -> datetime:
    """El momento en UTC con zona (un `datetime` sin zona se toma como UTC)."""
    return momento.astimezone(UTC) if momento.tzinfo else momento.replace(tzinfo=UTC)
