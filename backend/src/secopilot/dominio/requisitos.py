"""Requisitos extraídos de un documento y verificación de su cita (FR-07, FR-08). Reglas puras, sin E/S."""

import hashlib
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from secopilot.dominio.bloques import CAUSA_DOCUMENTO_RETIRADO, Bloque, TipoBloque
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
    # La revisión del documento cuya extracción lo propuso por última vez, y si es la de su última extracción: se
    # calcula al leer, y una propuesta que ya no aparece se conserva, pero no cuenta (EBI-156).
    revision_extraccion: int = 1
    en_ultima_extraccion: bool = True


@dataclass(frozen=True)
class EtapaOmitida:
    """Una etapa de un documento retirado, que no se ejecuta: `cerrar` borra el trabajo sin escribir ni encadenar."""

    causa_retirado: ClassVar[str] = CAUSA_DOCUMENTO_RETIRADO

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito_id: UUID
    documento_id: UUID


@dataclass(frozen=True)
class ExtraccionOmitida(EtapaOmitida):
    """La etapa `extraccion` de un documento que ya no está vigente: `cerrar` borra el trabajo (EBI-79)."""


@dataclass(frozen=True)
class RequisitoConDocumento:
    """Un requisito con el nombre de su documento."""

    requisito: Requisito
    documento_nombre: str
    documento_vigente: bool = True  # se une al leer (`dominio.precedencia`); uno no vigente no cuenta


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
    revision: int = 1  # la del documento que se extrajo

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


def huella_requisito(linaje_id: UUID, pagina: int, texto_literal: str, pares: str | None = None) -> str:
    """SHA-256 del linaje del documento, la unidad (`pagina`) y el texto literal normalizado.

    El linaje es el id del primer documento de la cadena de reemplazos: así un reemplazo conserva las decisiones.

    `pares` son los pares citados, ya normalizados, de una cita que no cubre filas enteras: dos requisitos de una misma
    fila tienen el mismo literal y siguen siendo dos.
    """
    base = f"{linaje_id}|{pagina}|{normalizar(texto_literal)}"
    if pares is not None:
        base += f"\n{pares}"  # un texto normalizado no lleva saltos de línea
    return hashlib.sha256(base.encode()).hexdigest()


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


@dataclass(frozen=True)
class _CitaEnPares:
    """Las filas que cita una cita copiada de los pares."""

    bloque_id: UUID  # el de la primera fila citada
    textos: tuple[str, ...]
    parte: str | None  # los pares citados, si no cubren filas enteras


def _cita_en_pares(cita: str, bloques: Sequence[Bloque]) -> _CitaEnPares | None:
    """Las filas cuyos pares, los que recibió el modelo, contienen la cita como uno o varios pares completos y seguidos.

    Si está así en varios sitios, deciden los que cubren filas enteras. `None` si no está en ninguno, o si los que
    deciden son filas con distintos pares normalizados.
    """
    buscada = normalizar(cita)
    trozos: list[str] = []
    filas: list[tuple[Bloque, int, int]] = []  # cada fila con el inicio y el fin de sus pares en `en_pares`
    inicios: dict[int, int] = {}  # dónde empieza cada par y de qué fila es
    finales: dict[int, int] = {}  # dónde acaba
    largo, union = 0, ""
    for bloque in bloques:
        if not normalizar(bloque.texto):
            continue
        if bloque.tipo is not TipoBloque.fila_tabla or bloque.texto_extraccion is None:
            union = "\n"  # ninguna cita normalizada lleva un salto de línea: no lo cruza
            continue
        pares = [par for trozo in bloque.texto_extraccion.split(" | ") if (par := normalizar(trozo))]
        if not pares:
            continue
        desde = largo + len(union)
        for par in pares:
            trozos.append(union + par)
            inicios[largo + len(union)] = len(filas)
            largo += len(union) + len(par)
            finales[largo] = len(filas)
            union = " "
        filas.append((bloque, desde, largo))

    en_pares = "".join(trozos)
    # La primera cita de cada clase (cubre filas enteras o no), con todos los pares de sus filas.
    halladas: dict[bool, tuple[_CitaEnPares, str]] = {}
    ambiguas: set[bool] = set()
    # Solo se compara donde empieza un par y acabaría otro: un par cortado no vale.
    for inicio, primera in inicios.items():
        fin = inicio + len(buscada)
        ultima = finales.get(fin)
        if ultima is None or not en_pares.startswith(buscada, inicio):
            continue
        desde, hasta = filas[primera][1], filas[ultima][2]
        pares_de_filas = en_pares[desde:hasta]  # y no su `texto`: normalizado, pierde la columna de cada valor
        enteras = inicio == desde and fin == hasta
        if enteras not in halladas:
            textos = tuple(bloque.texto for bloque, _, _ in filas[primera : ultima + 1])
            cita_en_pares = _CitaEnPares(filas[primera][0].id, textos, None if enteras else buscada)
            halladas[enteras] = cita_en_pares, pares_de_filas
        elif pares_de_filas != halladas[enteras][1]:
            ambiguas.add(enteras)
    deciden = True in halladas
    if not halladas or deciden in ambiguas:
        return None
    return halladas[deciden][0]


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
    linaje_id: UUID | None = None,
) -> Requisito | CausaDescarte:
    """El requisito, si su tipo y su categoría existen y su cita está en la página citada; si no, por qué se descarta.

    La cita se busca en el texto de la página y, si no aparece, en los pares `encabezado: valor` de sus filas de tabla:
    entonces el literal del requisito es el texto de las filas citadas enteras, no lo que copió el modelo. `bloques` son
    los de la página citada, en orden. `linaje_id` es el del documento (sin él, su propio id) y solo entra en la huella.
    """
    if tipo not in TipoRequisito:
        return CausaDescarte.tipo_desconocido
    if categoria not in CategoriaRequisito:
        return CausaDescarte.categoria_desconocida
    bloque_id = bloque_de_cita(texto_literal, bloques)
    parte = None
    if bloque_id is None:
        en_pares = _cita_en_pares(texto_literal, bloques)
        if en_pares is None:
            return CausaDescarte.cita_no_verificada
        bloque_id, texto_literal, parte = en_pares.bloque_id, " | ".join(en_pares.textos), en_pares.parte
    return Requisito(
        id=requisito_id,
        documento_id=documento_id,
        texto_literal=texto_literal,
        pagina=pagina,
        bloque_id=bloque_id,
        tipo=TipoRequisito(tipo),
        categoria=CategoriaRequisito(categoria),
        huella=huella_requisito(linaje_id or documento_id, pagina, texto_literal, parte),
        fragmento_citado=fragmento_de_cita(bloque_id, bloques),
        localizador=next(b.localizador for b in bloques if b.id == bloque_id),
    )
