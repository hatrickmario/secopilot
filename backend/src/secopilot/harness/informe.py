"""Cálculo y presentación del informe del harness (FR-26, FR-27).

Solo lleva valores agregados: nunca texto de los documentos ni del gold, ni siquiera los ids de las propuestas.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.harness.emparejamiento import Elemento, emparejar
from secopilot.harness.metricas import coincidencia, exactitud, precision, razon, recall

VALIDADOS = {"validado_automaticamente", "confirmado"}


@dataclass(frozen=True)
class Repeticion:
    """Lo que dejó una repetición: el documento, sus propuestas guardadas y el registro de la ejecución."""

    paginas: int
    descartados: int
    paginas_sin_extraer: int | None
    guardadas: list[Elemento]
    estados: Mapping[str, str]
    ejecucion: Ejecucion


def resumen_repeticion(r: Repeticion) -> dict[str, Any]:
    validacion = next((e for e in r.ejecucion.etapas if e.etapa == "validacion"), None)
    por_estado = validacion.por_estado.model_dump() if validacion and validacion.por_estado else {}
    return {
        "paginas": r.paginas,
        "propuestas": len(r.guardadas) + r.descartados,
        "guardados": len(r.guardadas),
        "descartados": r.descartados,
        "paginas_sin_extraer": r.paginas_sin_extraer,
        "por_estado": por_estado,
        "etapas": [
            {"etapa": e.etapa, "duracion_s": float(e.duracion_s), "elementos": e.elementos} for e in r.ejecucion.etapas
        ],
        "duracion_s": r.ejecucion.duracion_s,
        "tokens_entrada": r.ejecucion.tokens_entrada,
        "tokens_salida": r.ejecucion.tokens_salida,
        "coste_usd": r.ejecucion.coste_usd,
    }


def metricas_gold(r: Repeticion, anotados: Sequence[Elemento], tramo: tuple[int, int]) -> dict[str, Any]:
    """Las métricas de la repetición contra el gold, solo con las páginas del tramo (inclusive)."""
    desde, hasta = tramo
    extraidos = [e for e in r.guardadas if desde <= e.pagina <= hasta]
    del_tramo = [a for a in anotados if desde <= a.pagina <= hasta]
    resultado = emparejar(extraidos, del_tramo)
    validadas = [e for e in extraidos if r.estados.get(e.id) in VALIDADOS]
    sin_anotado = {e.id for e in resultado.sin_anotado}
    return {
        "tramo": [desde, hasta],
        "anotados": len(del_tramo),
        "propuestas": len(extraidos),
        "emparejados": len(resultado.pares),
        "precision": precision(len(resultado.pares), len(extraidos)),
        "recall": recall(len(resultado.pares), len(del_tramo)),
        "exactitud_tipo": exactitud(resultado.pares, "tipo"),
        "exactitud_categoria": exactitud(resultado.pares, "categoria"),
        "validadas": len(validadas),
        "pendientes": sum(r.estados.get(e.id) == "pendiente_revision" for e in extraidos),
        "validadas_sin_anotado": sum(e.id in sin_anotado for e in validadas),
    }


def metricas_coincidencia(repeticiones: Sequence[Repeticion]) -> dict[str, Any] | None:
    """Las propuestas guardadas de cada repetición contra las de la siguiente; `None` con una sola repetición."""
    if len(repeticiones) < 2:
        return None
    emparejadas = coinciden = 0
    for anterior, siguiente in pairwise(repeticiones):
        parcial = coincidencia(emparejar(anterior.guardadas, siguiente.guardadas).pares)
        emparejadas += parcial.emparejadas
        coinciden += parcial.coinciden
    return {"emparejadas": emparejadas, "coinciden": coinciden, "proporcion": razon(coinciden, emparejadas)}


def _porcentaje(valor: float | None) -> str:
    return "sin datos" if valor is None else f"{100 * valor:.1f} %"


def markdown(datos: Mapping[str, Any]) -> str:
    """El informe legible de los datos que se guardan en el JSON."""
    procedencia = datos["procedencia"]
    lineas = [
        f"# Informe del harness: {datos['proceso']} ({datos['fecha']})",
        "",
        "## Procedencia",
        "",
        f"- Commit: {procedencia['commit']}",
        f"- Modelos: {', '.join(procedencia['modelos']) or '-'}",
        f"- Prompts: {', '.join(f'{k} {v}' for k, v in sorted(procedencia['prompts'].items())) or '-'}",
        f"- Hash de los prompts: {procedencia['hash_prompts']}",
        f"- Parámetros: {', '.join(f'{k}={v}' for k, v in sorted(procedencia['parametros'].items()))}",
        "",
    ]
    if datos["entorno_compartido"]:
        lineas += [
            "Las repeticiones compartieron entorno (la misma API, licitación y documento): "
            "la coincidencia entre ellas no es independiente.",
            "",
        ]
    lineas += ["## Repeticiones", ""]
    for i, r in enumerate(datos["repeticiones"], start=1):
        etapas = "; ".join(f"{e['etapa']} {e['elementos']} elementos en {e['duracion_s']:.1f} s" for e in r["etapas"])
        sin_extraer = "sin dato" if r["paginas_sin_extraer"] is None else r["paginas_sin_extraer"]
        coste = "sin precio" if r["coste_usd"] is None else f"{r['coste_usd']:.4f} USD"
        lineas += [
            f"### Repetición {i}",
            "",
            f"- Páginas: {r['paginas']}; sin extraer (rechazadas por el modelo): {sin_extraer}",
            f"- Propuestas del pliego completo: {r['propuestas']} ({r['guardados']} guardadas, {r['descartados']} descartadas)",
            f"- Por estado de revisión: {', '.join(f'{k} {v}' for k, v in r['por_estado'].items()) or 'sin validación'}",
            f"- Etapas: {etapas}",
            f"- Duración: {r['duracion_s']} s; tokens: {r['tokens_entrada']} de entrada y {r['tokens_salida']} de salida; "
            f"coste {coste}",
            "",
        ]
    lineas += ["## Gold", ""]
    gold = datos["gold"]
    if gold is None:
        lineas += ["Sin métricas contra el gold: falta el gold (`--gold`).", ""]
    else:
        lineas += [
            f"Páginas {gold['tramo'][0]} a {gold['tramo'][1]}, primera repetición.",
            "",
            f"- Anotados: {gold['anotados']}; propuestas: {gold['propuestas']}; emparejados: {gold['emparejados']}",
            f"- Precisión: {_porcentaje(gold['precision'])}; recall: {_porcentaje(gold['recall'])}",
            f"- Exactitud de tipo: {_porcentaje(gold['exactitud_tipo'])}; "
            f"de categoría: {_porcentaje(gold['exactitud_categoria'])}",
            f"- Validadas: {gold['validadas']}; pendientes: {gold['pendientes']}; "
            f"validadas sin anotado: {gold['validadas_sin_anotado']}",
            "",
        ]
    lineas += ["## Coincidencia entre ejecuciones", ""]
    c = datos["coincidencia"]
    if c is None and datos["entorno_compartido"]:
        lineas += [
            "Coincidencia: no medida. Con `--api` las repeticiones leen la misma ejecución, por eso no se mide.",
            "",
        ]
    elif c is None:
        lineas += ["Coincidencia: no medida (una sola repetición).", ""]
    else:
        lineas += [
            f"- Emparejadas: {c['emparejadas']}; coinciden en tipo y categoría: {c['coinciden']} "
            f"({_porcentaje(c['proporcion'])})",
            "",
        ]
    return "\n".join(lineas)
