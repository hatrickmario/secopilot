"""Ejecuciones y llamadas al modelo (ADR-008 §3.10 y §3.12). Reglas puras, sin E/S.

Una ejecución agrupa los trabajos de un ámbito con una misma `version_ambito`. Nace al encolar el primero y termina
cuando ninguno queda `pendiente` ni `en_curso`. El resumen por etapa, el término y la duración no se guardan: se
calculan al leer desde los trabajos de la versión, así que ningún cierre ni reencolado los deja viejos.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from secopilot.dominio.bloques import TiemposOcr
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.requisitos import EstadoRevision
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo

# Los dos estados en los que la validación por agente puede dejar un requisito.
ESTADOS_DE_VALIDACION = (EstadoRevision.validado_automaticamente, EstadoRevision.pendiente_revision)

_ORDEN_ETAPAS = {etapa: posicion for posicion, etapa in enumerate(Etapa)}


class EjecucionAjena(Exception):
    """El ámbito y la versión ya tienen una ejecución, pero de otro propietario."""


def siguiente_version(ultima: int | None) -> int:
    """La `version_ambito` de la ejecución que sigue a la última del ámbito (`None` si aún no hay ninguna): empieza en 1."""
    return (ultima or 0) + 1


@dataclass(frozen=True)
class ResumenEtapa:
    """Lo que una etapa hizo en la ejecución: elementos hechos, reintentos de la cola y trabajos fallidos."""

    etapa: Etapa
    elementos: int
    duracion_s: float
    reintentos: int
    fallidos: int
    por_estado: dict[EstadoRevision, int] | None = None  # solo en `validacion`: cuántos requisitos dejó en cada estado


@dataclass(frozen=True)
class NuevaEjecucion:
    """Lo necesario para abrir una ejecución."""

    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito: Ambito
    ambito_id: UUID
    version_ambito: int
    commit: str
    hash_prompts: str
    hash_umbrales: str | None
    hash_precios: str | None
    iniciada_en: datetime
    precios_fecha: str | None = None
    parametros: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Ejecucion:
    """Fila de `ejecuciones`: lo que se fija al abrirla. Etapas y término se derivan de los trabajos al leer."""

    id: UUID
    tipo_propietario: TipoPropietario
    owner_id: OwnerId
    ambito: Ambito
    ambito_id: UUID
    version_ambito: int
    commit: str
    hash_prompts: str
    hash_umbrales: str | None
    hash_precios: str | None
    iniciada_en: datetime
    precios_fecha: str | None
    parametros: dict[str, Any]


@dataclass(frozen=True)
class LlamadaModelo:
    """Fila de `llamadas_modelo`: una llamada a `ClienteModelo` de un trabajo.

    `reintentos_http` solo se mide con los clientes de prueba. Con el cliente real (`ClienteAnthropic`) vale 0 y
    significa «no medido», no «sin reintentos»: el SDK reintenta por su cuenta (`max_retries=2`) y no expone cuántas
    veces lo hizo (decisión de MJ en la revisión del PR 58).
    """

    id: UUID
    ejecucion_id: UUID
    trabajo_id: UUID
    prompt_id: str
    prompt_version: str
    modelo: str
    tokens_entrada: int
    tokens_salida: int
    tokens_cache_lectura: int
    tokens_cache_creacion: int
    coste_usd: float | None
    duracion_s: float
    reintentos_http: int
    creada_en: datetime


@dataclass(frozen=True)
class RegistroEjecucion:
    """Lo que el harness lee de una ejecución: la fila más lo que se agrega de sus llamadas."""

    id: UUID
    commit: str
    modelos: tuple[str, ...]
    prompts: dict[str, str]
    hash_prompts: str
    parametros: dict[str, Any]
    inicio: datetime
    fin: datetime | None
    duracion_s: float | None
    etapas: tuple[ResumenEtapa, ...]
    tokens_entrada: int
    tokens_salida: int
    coste_usd: float | None
    precios_fecha: str | None
    ocr_segundos_por_pagina: float | None = None
    ocr_paginas_en_paralelo: int | None = None


def propietario_de_ejecucion(tipo: TipoPropietario, owner_id: OwnerId) -> OwnerId:
    """Lo de administración es siempre de `OWNER_ADMINISTRACION` (ADR-008 §3.4); lo de una empresa, de su `owner_id`."""
    return OWNER_ADMINISTRACION if tipo is TipoPropietario.administracion else owner_id


def ejecucion_terminada(trabajos: Iterable[Trabajo]) -> bool:
    """Ningún trabajo `pendiente` ni `en_curso`."""
    return not any(t.estado in (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso) for t in trabajos)


def resumir_etapas(
    trabajos: Sequence[Trabajo], por_estado: Mapping[EstadoRevision, int] | None = None
) -> tuple[ResumenEtapa, ...]:
    """Agrega los trabajos por etapa, en el orden global de las etapas.

    `elementos` cuenta los trabajos `hecho`; `reintentos`, las ejecuciones de más que tuvo cada trabajo (`intentos - 1`);
    `duracion_s`, desde que se encoló el primero hasta la última actualización. `por_estado` son los requisitos que la
    validación dejó en cada estado: va en la etapa `validacion`, con cero en los que falten.
    """
    por_etapa: dict[Etapa, list[Trabajo]] = {}
    for trabajo in trabajos:
        por_etapa.setdefault(trabajo.etapa, []).append(trabajo)
    resumen = []
    for etapa in sorted(por_etapa, key=_ORDEN_ETAPAS.__getitem__):
        propios = por_etapa[etapa]
        inicio = min(t.creado_en for t in propios)
        fin = max(t.actualizado_en for t in propios)
        resumen.append(
            ResumenEtapa(
                etapa=etapa,
                elementos=sum(t.estado is EstadoTrabajo.hecho for t in propios),
                duracion_s=max((fin - inicio).total_seconds(), 0.0),
                reintentos=sum(max(t.intentos - 1, 0) for t in propios),
                fallidos=sum(t.estado is EstadoTrabajo.fallido for t in propios),
                por_estado=(
                    {estado: (por_estado or {}).get(estado, 0) for estado in ESTADOS_DE_VALIDACION}
                    if etapa is Etapa.validacion
                    else None
                ),
            )
        )
    return tuple(resumen)


def fin_de_ejecucion(trabajos: Sequence[Trabajo]) -> datetime | None:
    """La hora del último cambio de los trabajos si ya no queda ninguno en marcha; `None` si sigue abierta o está vacía."""
    if not trabajos or not ejecucion_terminada(trabajos):
        return None
    return max(t.actualizado_en for t in trabajos)


def coste_de_llamada_fallida(coste_usd: float | None, tokens: Iterable[int]) -> float | None:
    """Un fallo que no gastó nada (por ejemplo, de transporte) cuesta `0.0`; con tokens y sin coste, falta el precio."""
    if coste_usd is None and not any(tokens):
        return 0.0
    return coste_usd


def componer_registro(
    ejecucion: Ejecucion,
    llamadas: Sequence[LlamadaModelo],
    trabajos: Sequence[Trabajo],
    por_estado: Mapping[EstadoRevision, int] | None = None,
    *,
    tiempos_ocr: Sequence[TiemposOcr] = (),
) -> RegistroEjecucion:
    """El registro que ve el harness, con etapas, término y duración calculados desde `trabajos`.

    `coste_usd` es `0.0` sin llamadas y `None` solo si alguna llamada no tiene precio.
    """
    costes = [x.coste_usd for x in llamadas]
    coste = None if any(c is None for c in costes) else sum(c for c in costes if c is not None)
    fin = fin_de_ejecucion(trabajos)
    parametros: dict[str, Any] = {
        nombre: valor
        for nombre, valor in (("hash_umbrales", ejecucion.hash_umbrales), ("hash_precios", ejecucion.hash_precios))
        if valor is not None
    }
    parametros.update(ejecucion.parametros)
    paginas_ocr = sum(t.paginas for t in tiempos_ocr)
    return RegistroEjecucion(
        id=ejecucion.id,
        commit=ejecucion.commit,
        modelos=tuple(sorted({x.modelo for x in llamadas})),
        prompts={x.prompt_id: x.prompt_version for x in llamadas},
        hash_prompts=ejecucion.hash_prompts,
        parametros=parametros,
        inicio=ejecucion.iniciada_en,
        fin=fin,
        duracion_s=None if fin is None else max((fin - ejecucion.iniciada_en).total_seconds(), 0.0),
        etapas=resumir_etapas(trabajos, por_estado),
        tokens_entrada=sum(x.tokens_entrada for x in llamadas),
        tokens_salida=sum(x.tokens_salida for x in llamadas),
        coste_usd=coste,
        precios_fecha=ejecucion.precios_fecha,
        ocr_segundos_por_pagina=sum(t.segundos for t in tiempos_ocr) / paginas_ocr if paginas_ocr else None,
        ocr_paginas_en_paralelo=max((t.paralelo for t in tiempos_ocr), default=None),
    )
