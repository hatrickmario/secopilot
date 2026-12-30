"""Cálculo y presentación del informe del harness (FR-26, FR-27).

Solo lleva valores agregados: nunca texto de los documentos ni del gold, ni siquiera los ids de las propuestas.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from secopilot.contrato.documentos import Bloque, Documento
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.requisitos import Requisito
from secopilot.harness.emparejamiento import Elemento, Par, emparejar
from secopilot.harness.gold import GoldV1, nombre_canonico
from secopilot.harness.metricas import coincidencia, exactitud, precision, razon, recall
from secopilot.harness.precedencia import (
    ORIGENES,
    emparejar_por_documento,
    metricas_celdas,
    metricas_por_origen,
    metricas_precedencia,
    recuento,
    resumen_celdas,
    resumen_precedencia,
)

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


@dataclass(frozen=True)
class Medicion:
    """Las métricas de un proceso contra su gold y las parejas, para sumarlas en la partición."""

    gold: dict[str, Any]
    pares: list[Par]


def medir(
    gold: GoldV1,
    documentos: Sequence[Documento],
    propuestas: Sequence[Requisito],
    estados: Mapping[str, str],
    bloques: Mapping[str, Sequence[Bloque]],
) -> Medicion:
    """`propuestas` son todas las de la API; `bloques`, los de cada documento con celdas, por su nombre."""
    anotados = [a for a in gold.requisitos if gold.mide(a.documento, a.pagina)]
    cuentan = [
        p for p in propuestas if p.documento_vigente and gold.mide(nombre_canonico(p.documento_nombre), p.pagina)
    ]
    resultado = emparejar_por_documento(cuentan, anotados)
    if gold.muestreo_especificaciones:
        # Las especificaciones se anotan por muestreo: una sin pareja no se sabe si sobra.
        muestreadas = {e.id for e in resultado.sin_anotado if e.tipo == "especificacion_tecnica"}
        cuentan = [p for p in cuentan if str(p.id) not in muestreadas]
    sin_anotado = {e.id for e in resultado.sin_anotado}
    validadas = [str(p.id) for p in cuentan if estados.get(str(p.id)) in VALIDADOS]
    paginas_ocr = {nombre_canonico(d.nombre): set(d.paginas_requieren_ocr or ()) for d in documentos}
    celdas = [c for c in gold.celdas if gold.mide(c.documento, c.pagina) and c.pagina in paginas_ocr[c.documento]]
    metricas = {
        **recuento(len(anotados), len(cuentan), len(resultado.pares)),
        "exactitud_tipo": exactitud(resultado.pares, "tipo"),
        "exactitud_categoria": exactitud(resultado.pares, "categoria"),
        "validadas": len(validadas),
        "pendientes": sum(estados.get(str(p.id)) == "pendiente_revision" for p in cuentan),
        "validadas_sin_anotado": sum(i in sin_anotado for i in validadas),
        "por_origen": metricas_por_origen(anotados, cuentan, paginas_ocr),
        "precedencia": metricas_precedencia(anotados, documentos, propuestas),
        "celdas": metricas_celdas(celdas, bloques),
    }
    return Medicion(metricas, resultado.pares)


def _suma(filas: Sequence[Mapping[str, Any]], *claves: str) -> list[int]:
    return [sum(f[clave] for f in filas) for clave in claves]


def agregar(mediciones: Sequence[Medicion]) -> dict[str, Any]:
    """Micropromedio de la partición: suma numeradores y denominadores de todos los procesos."""
    golds = [m.gold for m in mediciones]
    pares = [par for m in mediciones for par in m.pares]
    claves = ("anotados", "propuestas", "emparejados")
    validadas, pendientes, sin_anotado = _suma(golds, "validadas", "pendientes", "validadas_sin_anotado")
    return {
        **recuento(*_suma(golds, *claves)),
        "exactitud_tipo": exactitud(pares, "tipo"),
        "exactitud_categoria": exactitud(pares, "categoria"),
        "validadas": validadas,
        "pendientes": pendientes,
        "validadas_sin_anotado": sin_anotado,
        "por_origen": {o: recuento(*_suma([g["por_origen"][o] for g in golds], *claves)) for o in ORIGENES},
        "precedencia": resumen_precedencia(
            *_suma(
                [g["precedencia"] for g in golds],
                "numerador",
                "denominador",
                "con_propuesta_de_sustituido",
                "propuestas_de_sustituido_sin_contar",
            )
        ),
        "celdas": resumen_celdas(*_suma([g["celdas"] for g in golds], "correctas", "total", "tildes_distintas")),
    }


def metricas_coincidencia_por_documento(repeticiones: Sequence[Mapping[str, list[Elemento]]]) -> dict[str, Any] | None:
    """Como `metricas_coincidencia`, con las propuestas de cada repetición separadas por nombre de documento."""
    if len(repeticiones) < 2:
        return None
    emparejadas = coinciden = 0
    for anterior, siguiente in pairwise(repeticiones):
        for nombre, propuestas in anterior.items():
            parcial = coincidencia(emparejar(propuestas, siguiente.get(nombre, [])).pares)
            emparejadas += parcial.emparejadas
            coinciden += parcial.coinciden
    return {"emparejadas": emparejadas, "coinciden": coinciden, "proporcion": razon(coinciden, emparejadas)}


def _porcentaje(valor: float | None) -> str:
    return "sin datos" if valor is None else f"{100 * valor:.1f} %"


def _lineas_gold(gold: Mapping[str, Any]) -> list[str]:
    return [
        f"- Anotados: {gold['anotados']}; propuestas: {gold['propuestas']}; emparejados: {gold['emparejados']}",
        f"- Precisión: {_porcentaje(gold['precision'])}; recall: {_porcentaje(gold['recall'])}",
        f"- Exactitud de tipo: {_porcentaje(gold['exactitud_tipo'])}; "
        f"de categoría: {_porcentaje(gold['exactitud_categoria'])}",
        f"- Validadas: {gold['validadas']}; pendientes: {gold['pendientes']}; "
        f"validadas sin anotado: {gold['validadas_sin_anotado']}",
        "",
    ]


def _secciones_particion(gold: Mapping[str, Any]) -> list[str]:
    """Precedencia, texto nativo u OCR y celdas."""
    lineas = ["## Precedencia por documento de origen", ""]
    p = gold["precedencia"]
    if p["aplica"]:
        lineas += [
            f"- Con el valor vigente: {p['numerador']} de {p['denominador']} ({_porcentaje(p['proporcion'])})",
            f"- Requisitos con propuesta del sustituido: {p['con_propuesta_de_sustituido']}; "
            f"propuestas del sustituido sin contar: {p['propuestas_de_sustituido_sin_contar']}",
            "",
        ]
    else:
        lineas += ["No aplica: ningún anotado está en un definitivo con un proyecto de su mismo rol.", ""]
    lineas += ["## Texto nativo y OCR", ""]
    for origen, nombre in zip(ORIGENES, ("Texto nativo", "OCR"), strict=True):
        o = gold["por_origen"][origen]
        lineas.append(
            f"- {nombre}: anotados {o['anotados']}; propuestas {o['propuestas']}; emparejados {o['emparejados']}; "
            f"precisión {_porcentaje(o['precision'])}; recall {_porcentaje(o['recall'])}"
        )
    lineas += ["", "## Celdas de tabla leídas por OCR", ""]
    c = gold["celdas"]
    if c["medido"]:
        lineas += [
            f"- Correctas: {c['correctas']} de {c['total']} ({_porcentaje(c['proporcion'])}); "
            f"solo con tildes distintas: {c['tildes_distintas']}",
            "",
        ]
    else:
        lineas += ["Celdas: no medido (el gold no trae celdas de páginas leídas por OCR).", ""]
    return lineas


def _seccion_ocr(repeticiones: Sequence[Mapping[str, Any]]) -> list[str]:
    lineas = ["## Tiempos de OCR", ""]
    for i, r in enumerate(repeticiones, start=1):
        o = r["ocr"]
        segundos = "sin datos" if o["segundos_por_pagina"] is None else f"{o['segundos_por_pagina']:.1f}"
        paralelo = "sin datos" if o["paginas_en_paralelo"] is None else o["paginas_en_paralelo"]
        lineas.append(
            f"- Repetición {i}: páginas de OCR {o['paginas']}; segundos por página {segundos}; "
            f"páginas en paralelo {paralelo}; documentos con fallo {r['documentos_con_fallo']}"
        )
    return [*lineas, ""]


def markdown_conjunto(datos: Mapping[str, Any]) -> str:
    """El informe legible de la partición."""
    agregado = datos["agregado"]
    lineas = [
        f"# Informe del harness: partición {datos['conjunto']} ({datos['fecha']})",
        "",
        "## Procesos",
        "",
        *(f"- {p['proceso']}: {p['informe']}" for p in datos["procesos"]),
        "",
        "## Gold",
        "",
        "Suma de todos los procesos, primera repetición de cada uno.",
        "",
        *_lineas_gold(agregado),
        *_secciones_particion(agregado),
    ]
    return "\n".join(lineas)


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
        medido = (
            f"Páginas {gold['tramo'][0]} a {gold['tramo'][1]}"
            if "tramo" in gold
            else f"Documentos y tramos anotados ({datos['documentos']} archivos subidos)"
        )
        lineas += [f"{medido}, primera repetición.", "", *_lineas_gold(gold)]
        if "por_origen" in gold:
            lineas += [*_secciones_particion(gold), *_seccion_ocr(datos["repeticiones"])]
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
