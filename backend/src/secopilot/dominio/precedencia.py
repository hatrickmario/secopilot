"""Vigencia calculada de los documentos y avisos del borrador (FR-06, PRD §5.5). Reglas puras, sin E/S.

La vigencia no se guarda: se calcula al leer a partir del estado actual, así que no depende del orden de llegada.
"""

import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from secopilot.dominio.documentos import RolDocumento, VersionDocumento, Vigencia

FUENTE_FALTANTE = "fuente_faltante_cuestionario"
VERSIONES_AMBIGUAS = "versiones_ambiguas"
PROPUESTAS_NO_VIGENTES = "propuestas_de_documento_no_vigente"

_ORDEN_DE_ROL = {rol: n for n, rol in enumerate(RolDocumento)}


@dataclass(frozen=True)
class DocumentoPrecedencia:
    """Lo que la precedencia mira de un documento; `rol` y `version` son los efectivos."""

    id: UUID
    rol: RolDocumento | None
    version: VersionDocumento | None
    vigencia_usuario: Vigencia | None
    retirado: bool


@dataclass(frozen=True)
class ReglaAviso:
    """Un aviso de `prompts/reglas/avisos.yaml`; sin `terminos` no se busca en el texto."""

    codigo: str
    texto: str
    terminos: tuple[str, ...]


@dataclass(frozen=True)
class Aviso:
    codigo: str
    texto: str
    detalle: dict[str, Any] | None = None


def _versiones_por_rol(documentos: Sequence[DocumentoPrecedencia]) -> Counter[tuple[RolDocumento, VersionDocumento]]:
    return Counter(
        (d.rol, d.version) for d in documentos if not d.retirado and d.rol is not None and d.version is not None
    )


_COMPARADAS = (VersionDocumento.proyecto, VersionDocumento.definitivo)


def calcular_vigencia(documentos: Sequence[DocumentoPrecedencia]) -> dict[UUID, Vigencia]:
    """La vigencia efectiva de cada documento.

    El proyecto de un rol queda `sustituido` si hay exactamente uno en proyecto y uno en definitivo. La vigencia del
    usuario manda sobre la calculada y `retirado`, sobre todo.
    """
    cuantos = _versiones_por_rol(documentos)
    vigencias: dict[UUID, Vigencia] = {}
    for documento in documentos:
        sustituido = (
            documento.rol is not None
            and documento.version is VersionDocumento.proyecto
            and all(cuantos[documento.rol, version] == 1 for version in _COMPARADAS)
        )
        calculada = Vigencia.sustituido if sustituido else Vigencia.vigente
        vigencias[documento.id] = Vigencia.retirado if documento.retirado else documento.vigencia_usuario or calculada
    return vigencias


def _normalizar(texto: str) -> str:
    """NFKC, minúsculas y espacios colapsados; las tildes se conservan."""
    return " ".join(unicodedata.normalize("NFKC", texto).lower().split())


def codigos_en_texto(texto: str, reglas: Collection[ReglaAviso]) -> frozenset[str]:
    """Los códigos de las reglas con algún término que aparece en el texto, como subcadena."""
    normalizado = _normalizar(texto)
    return frozenset(r.codigo for r in reglas if any(_normalizar(t) in normalizado for t in r.terminos))


def avisos(
    documentos: Sequence[DocumentoPrecedencia],
    vigencias: Mapping[UUID, Vigencia],
    codigos_por_documento: Mapping[UUID, Collection[str]],
    propuestas_no_vigentes: Mapping[UUID, int],
    reglas: Sequence[ReglaAviso],
) -> list[Aviso]:
    """Los avisos del borrador, en el orden de las reglas.

    Los repetidos van por rol (el orden del enumerado) y, a igual rol, en el orden de `documentos`.
    """
    vigentes = [d for d in documentos if vigencias[d.id] is Vigencia.vigente]
    en_pliegos = {c for d in vigentes if d.rol is RolDocumento.pliego for c in codigos_por_documento.get(d.id, ())}
    if any(d.rol is RolDocumento.cuestionario for d in vigentes):
        en_pliegos.discard(FUENTE_FALTANTE)
    resultado: list[Aviso] = []
    for regla in reglas:
        if regla.codigo == VERSIONES_AMBIGUAS:
            cuantos = _versiones_por_rol(documentos)
            roles = {rol for (rol, version), n in cuantos.items() if version in _COMPARADAS and n > 1}
            resultado += [
                Aviso(regla.codigo, regla.texto, {"rol": rol}) for rol in sorted(roles, key=_ORDEN_DE_ROL.__getitem__)
            ]
        elif regla.codigo == PROPUESTAS_NO_VIGENTES:
            afectados = [d for d in documentos if d not in vigentes and propuestas_no_vigentes.get(d.id)]
            afectados.sort(key=lambda d: len(_ORDEN_DE_ROL) if d.rol is None else _ORDEN_DE_ROL[d.rol])
            resultado += [
                Aviso(regla.codigo, regla.texto, {"documento_id": d.id, "propuestas": propuestas_no_vigentes[d.id]})
                for d in afectados
            ]
        elif regla.codigo in en_pliegos:
            resultado.append(Aviso(regla.codigo, regla.texto))
    return resultado
