"""Requisitos extraídos de un documento y verificación de su cita (FR-07, FR-08). Reglas puras, sin E/S."""

import hashlib
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.bloques import Bloque, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import TipoPropietario


class TipoRequisito(StrEnum):
    """Qué efecto tiene el requisito (PRD §5.1)."""

    habilitante = "habilitante"
    documento_obligatorio = "documento_obligatorio"
    criterio_ponderable = "criterio_ponderable"
    especificacion_tecnica = "especificacion_tecnica"


class CategoriaRequisito(StrEnum):
    """De qué trata el requisito (PRD §2)."""

    juridica = "juridica"
    financiera = "financiera"
    tecnica = "tecnica"
    experiencia = "experiencia"
    equipo_de_trabajo = "equipo_de_trabajo"
    documental = "documental"


class EstadoRevision(StrEnum):
    """Estado de revisión de un requisito de una licitación (ADR-008 §3.9). Lo rellena la etapa `validacion`."""

    validado_automaticamente = "validado_automaticamente"
    pendiente_revision = "pendiente_revision"
    confirmado = "confirmado"
    descartado = "descartado"


class CausaDescarte(StrEnum):
    """Por qué una propuesta del modelo no llega a ser un requisito."""

    tipo_desconocido = "tipo_desconocido"
    categoria_desconocida = "categoria_desconocida"
    cita_no_verificada = "cita_no_verificada"


@dataclass(frozen=True)
class Requisito:
    """Una propuesta del borrador con su cita verificada. `bloque_id` es el bloque donde empieza la cita."""

    id: UUID
    documento_id: UUID
    texto_literal: str
    pagina: int
    bloque_id: UUID
    tipo: TipoRequisito
    categoria: CategoriaRequisito
    huella: str
    fragmento_citado: str
    localizador: str  # el de `bloque_id`
    estado_revision: EstadoRevision | None = None
    motivo_revision: str | None = None
    # Sale de una página con «Lectura deficiente» al extraerlo (FR-05): no lo valida el agente.
    lectura_deficiente: bool = False
    # La decisión de administración, si la hay (`Decision`).
    decidido_por: UUID | None = None
    decidido_en: datetime | None = None
    motivo_descarte: str | None = None


@dataclass(frozen=True)
class RequisitoConDocumento:
    """Un requisito con el nombre de su documento."""

    requisito: Requisito
    documento_nombre: str


@dataclass(frozen=True)
class Decision:
    """Lo que administración decidió sobre un requisito pendiente (FR-09, FR-20).

    Se guarda por licitación y huella del requisito, para que sobreviva a una reextracción.
    """

    licitacion_id: UUID
    huella: str
    estado: EstadoRevision  # `confirmado` o `descartado`
    motivo_descarte: str | None
    decidido_por: UUID  # la cuenta
    decidido_en: datetime


class DecisionExistente(Exception):
    """Alguno de esos requisitos ya tiene una decisión."""


# Los requisitos que ve una empresa y que cuentan en una licitación publicada.
ESTADOS_ACTIVOS = (EstadoRevision.validado_automaticamente, EstadoRevision.confirmado)


def con_decision(requisito: Requisito, decision: Decision | None) -> Requisito:
    """El requisito con la decisión de administración unida: su estado manda sobre el de la validación."""
    if decision is None:
        return requisito
    return replace(
        requisito,
        estado_revision=decision.estado,
        decidido_por=decision.decidido_por,
        decidido_en=decision.decidido_en,
        motivo_descarte=decision.motivo_descarte,
    )


def esta_pendiente(requisito: Requisito) -> bool:
    """Sin validar todavía o `pendiente_revision`, y sin decisión."""
    return requisito.estado_revision in (None, EstadoRevision.pendiente_revision)


def para_empresa(requisito: Requisito) -> Requisito:
    """El requisito sin lo que es interno de administración: quién decidió, los motivos y la marca de lectura."""
    return replace(requisito, motivo_revision=None, lectura_deficiente=False, decidido_por=None, motivo_descarte=None)


@dataclass(frozen=True)
class ResumenExtraccion:
    """Lo que se sabe de un documento ya extraído, además de sus requisitos."""

    descartados: int
    paginas_sin_extraer: tuple[int, ...]


@dataclass(frozen=True)
class ResultadoExtraccion:
    """El resultado de la etapa `extraccion` de un documento: lo escribe `cerrar` con el estado del trabajo.

    `paginas_sin_extraer` son las que el modelo se negó a responder: de ellas no hay requisitos.
    """

    causa_retirado: ClassVar[str] = "extraccion:documento_retirado"

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID
    requisitos: tuple[Requisito, ...]
    descartados: int
    paginas_sin_extraer: tuple[int, ...] = ()

    @property
    def resumen(self) -> ResumenExtraccion:
        return ResumenExtraccion(self.descartados, self.paginas_sin_extraer)


def normalizar(texto: str) -> str:
    """Forma común de la página y de la cita: NFKC, minúsculas, espacios colapsados y sin los ` | ` que separan celdas.

    Una celda vacía deja varias barras seguidas y el modelo puede juntar sus espacios al copiarlas: se quita toda barra
    suelta. Una barra pegada a una palabra (`a|b`) es parte del texto.
    """
    palabras = unicodedata.normalize("NFKC", texto).lower().split()
    return " ".join(p for p in palabras if p.strip("|"))


def huella_requisito(documento_id: UUID, pagina: int, texto_literal: str) -> str:
    """SHA-256 del documento, la página y el texto literal normalizado."""
    return hashlib.sha256(f"{documento_id}|{pagina}|{normalizar(texto_literal)}".encode()).hexdigest()


def bloque_de_cita(cita: str, bloques: Sequence[Bloque]) -> UUID | None:
    """El bloque donde empieza la cita, si es subcadena del texto de la página (sus bloques, en orden); si no, `None`."""
    buscada = normalizar(cita)
    if not buscada:
        return None
    textos = [(b.id, texto) for b in bloques if (texto := normalizar(b.texto))]
    inicio = " ".join(texto for _, texto in textos).find(buscada)
    if inicio < 0:
        return None
    desde, encontrado = 0, textos[0][0]
    for bloque_id, texto in textos:
        if desde > inicio:
            break
        encontrado = bloque_id
        desde += len(texto) + 1  # el espacio que une los bloques
    return encontrado


def _celdas_y_pares(texto: str, pares: str) -> list[tuple[str, str]] | None:
    """Cada celda con texto de la fila junto a su par; `None` si no se pueden alinear sin ambigüedad.

    Un par es `encabezado: valor`, o el valor solo si su columna no tiene encabezado. Fuera de la primera posición, un
    valor solo no se distingue del resto de un valor que lleva el separador: no se adivina.
    """
    celdas = [celda for celda in texto.split(" | ") if celda]
    partes = pares.split(" | ")
    if len(celdas) != len(partes):
        return None
    alineadas = list(zip(celdas, partes, strict=True))
    if all(par.endswith(f": {celda}") or (i == 0 and par == celda) for i, (celda, par) in enumerate(alineadas)):
        return alineadas
    return None


def _cita_en_pares(cita: str, bloques: Sequence[Bloque]) -> tuple[UUID, str] | None:
    """La fila del primer par citado y las celdas cuyo valor toca la cita, si está en los pares de filas seguidas.

    Son los pares que recibió el modelo. `None` si la cita no está, sale de esas filas o solo toca encabezados. De una
    fila que no se puede alinear (`_celdas_y_pares`) se toca y se guarda la fila entera.
    """
    buscada = normalizar(cita)
    trozos: list[str] = []
    valores: list[tuple[int, int, UUID, str]] = []  # inicio y fin en el texto de pares, fila y celda
    largo, union = 0, ""
    for bloque in bloques:
        if not normalizar(bloque.texto):
            continue
        if bloque.tipo is not TipoBloque.fila_tabla or bloque.texto_extraccion is None:
            union = "\n" if trozos else ""  # ninguna cita normalizada lleva un salto de línea: no lo cruza
            continue
        alineadas = _celdas_y_pares(bloque.texto, bloque.texto_extraccion)
        for celda, par in alineadas or [(bloque.texto, bloque.texto_extraccion)]:
            trozo = normalizar(par)
            if not trozo:
                continue
            trozos.append(union + trozo)
            largo += len(union) + len(trozo)
            union = " "
            if valor := normalizar(celda):
                desde = largo - len(valor) if alineadas else largo - len(trozo)
                valores.append((desde, largo, bloque.id, celda))
    inicio = "".join(trozos).find(buscada)
    if inicio < 0:
        return None
    fin = inicio + len(buscada)
    citados = [(fila, celda) for desde, hasta, fila, celda in valores if desde < fin and hasta > inicio]
    if not citados:
        return None
    return citados[0][0], " | ".join(celda for _, celda in citados)


def fragmento_de_cita(bloque_id: UUID, bloques: Sequence[Bloque]) -> str:
    """El bloque donde empieza la cita, el anterior y el siguiente de su página, uno por línea (FR-30)."""
    posicion = next(i for i, b in enumerate(bloques) if b.id == bloque_id)
    return "\n".join(b.texto for b in bloques[max(posicion - 1, 0) : posicion + 2])


def verificar_propuesta(
    requisito_id: UUID,
    documento_id: UUID,
    *,
    texto_literal: str,
    pagina: int,
    tipo: str,
    categoria: str,
    bloques: Sequence[Bloque],
) -> Requisito | CausaDescarte:
    """El requisito, si su tipo y su categoría existen y su cita está en la página citada; si no, por qué se descarta.

    La cita se busca en el texto de la página y, si no aparece, en los pares `encabezado: valor` de sus filas de tabla:
    entonces el literal del requisito son las celdas citadas, no lo que copió el modelo. `bloques` son los de la página
    citada, en orden.
    """
    if tipo not in TipoRequisito:
        return CausaDescarte.tipo_desconocido
    if categoria not in CategoriaRequisito:
        return CausaDescarte.categoria_desconocida
    bloque_id = bloque_de_cita(texto_literal, bloques)
    if bloque_id is None:
        en_pares = _cita_en_pares(texto_literal, bloques) if normalizar(texto_literal) else None
        if en_pares is None:
            return CausaDescarte.cita_no_verificada
        bloque_id, texto_literal = en_pares
    return Requisito(
        id=requisito_id,
        documento_id=documento_id,
        texto_literal=texto_literal,
        pagina=pagina,
        bloque_id=bloque_id,
        tipo=TipoRequisito(tipo),
        categoria=CategoriaRequisito(categoria),
        huella=huella_requisito(documento_id, pagina, texto_literal),
        fragmento_citado=fragmento_de_cita(bloque_id, bloques),
        localizador=next(b.localizador for b in bloques if b.id == bloque_id),
    )
