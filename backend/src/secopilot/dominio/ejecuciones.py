"""Ejecuciones y llamadas al modelo (ADR-008 §3.10 y §3.12). Reglas puras, sin E/S.

Una ejecución agrupa los trabajos de un ámbito con una misma `version_ambito`. Nace al encolar el primero y termina
cuando ninguno queda `pendiente` ni `en_curso`.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario, Trabajo

_ORDEN_ETAPAS = {etapa: posicion for posicion, etapa in enumerate(Etapa)}


@dataclass(frozen=True)
class ResumenEtapa:
    """Lo que una etapa hizo en la ejecución: elementos hechos, reintentos de la cola y trabajos fallidos."""

    etapa: Etapa
    elementos: int
    duracion_s: float
    reintentos: int
    fallidos: int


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


@dataclass(frozen=True)
class Ejecucion:
    """Fila de `ejecuciones`, con el resumen por etapa que la cola actualiza al cerrar cada trabajo."""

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
    terminada_en: datetime | None
    etapas: tuple[ResumenEtapa, ...]
    precios_fecha: str | None


@dataclass(frozen=True)
class LlamadaModelo:
    """Fila de `llamadas_modelo`: una llamada a `ClienteModelo` de un trabajo."""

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
    inicio: datetime
    fin: datetime | None
    duracion_s: float | None
    etapas: tuple[ResumenEtapa, ...]
    tokens_entrada: int
    tokens_salida: int
    coste_usd: float | None
    precios_fecha: str | None


def propietario_de_ejecucion(tipo: TipoPropietario, owner_id: OwnerId) -> OwnerId:
    """Lo de administración es siempre de `OWNER_ADMINISTRACION` (ADR-008 §3.4); lo de una empresa, de su `owner_id`."""
    return OWNER_ADMINISTRACION if tipo is TipoPropietario.administracion else owner_id


def ejecucion_terminada(trabajos: Iterable[Trabajo]) -> bool:
    """Ningún trabajo `pendiente` ni `en_curso`."""
    return not any(t.estado in (EstadoTrabajo.pendiente, EstadoTrabajo.en_curso) for t in trabajos)


def resumir_etapas(trabajos: Sequence[Trabajo]) -> tuple[ResumenEtapa, ...]:
    """Agrega los trabajos por etapa, en el orden global de las etapas.

    `elementos` cuenta los trabajos `hecho`; `reintentos`, las ejecuciones de más que tuvo cada trabajo (`intentos - 1`);
    `duracion_s`, desde que se encoló el primero hasta la última actualización.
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
            )
        )
    return tuple(resumen)


def componer_registro(ejecucion: Ejecucion, llamadas: Sequence[LlamadaModelo]) -> RegistroEjecucion:
    """El registro que ve el harness. `coste_usd` es `None` si no hay llamadas o alguna no tiene precio."""
    costes = [x.coste_usd for x in llamadas]
    coste = None if not costes or any(c is None for c in costes) else sum(c for c in costes if c is not None)
    fin = ejecucion.terminada_en
    return RegistroEjecucion(
        id=ejecucion.id,
        commit=ejecucion.commit,
        modelos=tuple(sorted({x.modelo for x in llamadas})),
        prompts={x.prompt_id: x.prompt_version for x in llamadas},
        hash_prompts=ejecucion.hash_prompts,
        inicio=ejecucion.iniciada_en,
        fin=fin,
        duracion_s=None if fin is None else max((fin - ejecucion.iniciada_en).total_seconds(), 0.0),
        etapas=ejecucion.etapas,
        tokens_entrada=sum(x.tokens_entrada for x in llamadas),
        tokens_salida=sum(x.tokens_salida for x in llamadas),
        coste_usd=coste,
        precios_fecha=ejecucion.precios_fecha,
    )
