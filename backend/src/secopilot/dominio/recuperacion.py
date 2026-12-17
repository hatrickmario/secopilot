"""Fusión de las dos ramas de búsqueda de evidencias (FR-11, ADR-003 §2.2). Reglas puras, sin E/S."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from secopilot.dominio.fragmentos import Hit, ResultadoBusqueda

# Parámetros congelados de ADR-003 §2.2.
CANDIDATOS_POR_RAMA = 30
PESO_DENSO = 0.2
CANDIDATOS_FUSIONADOS = 20
FRAGMENTOS_AL_MODELO = 6
DECIMALES = 4  # a más precisión, dos máquinas pueden ordenar distinto y cambiaría la huella de la grabación


@dataclass(frozen=True)
class FragmentoRecuperado:
    """Un fragmento de un documento asociado al requisito."""

    documento_id: UUID
    pagina: int
    texto: str


def _normalizadas(hits: Sequence[Hit]) -> dict[str, float]:
    """Las puntuaciones de una rama llevadas a [0, 1] por mín-máx; si todas son iguales, 1."""
    if not hits:
        return {}
    puntuaciones = [h.puntuacion for h in hits]
    minimo, maximo = min(puntuaciones), max(puntuaciones)
    if maximo == minimo:
        return {h.id: 1.0 for h in hits}
    return {h.id: (h.puntuacion - minimo) / (maximo - minimo) for h in hits}


def fusionar(busqueda: ResultadoBusqueda, documento_ids: Sequence[UUID]) -> list[FragmentoRecuperado]:
    """Los mejores candidatos por `0,2·densa + 0,8·léxica`; un fragmento ausente de una rama suma 0 en ella.

    A igual puntuación (redondeada) manda el orden del documento en `documento_ids`, la página y el texto. No se desempata
    por el id del fragmento: cambia en cada carga y la petición al modelo dejaría de ser reproducible.
    """
    densa, lexica = _normalizadas(busqueda.densa), _normalizadas(busqueda.lexica)
    orden_documento = {d: i for i, d in enumerate(documento_ids)}
    candidatos = []
    for hit in {h.id: h for h in (*busqueda.densa, *busqueda.lexica)}.values():
        puntuacion = PESO_DENSO * densa.get(hit.id, 0.0) + (1 - PESO_DENSO) * lexica.get(hit.id, 0.0)
        fragmento = FragmentoRecuperado(
            UUID(hit.payload["documento_id"]), int(hit.payload["pagina"]), str(hit.payload["texto"])
        )
        candidatos.append((-round(puntuacion, DECIMALES), fragmento))
    candidatos.sort(key=lambda c: (c[0], orden_documento[c[1].documento_id], c[1].pagina, c[1].texto))
    return [fragmento for _, fragmento in candidatos[:CANDIDATOS_FUSIONADOS]]
