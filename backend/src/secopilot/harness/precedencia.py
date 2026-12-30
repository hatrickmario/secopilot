"""Precedencia entre documentos, desglose por origen de la página y celdas de OCR (PRD §7.2, EBI-102). Puro: sin E/S.

Con varios documentos la página sola es ambigua: las propuestas y los anotados se emparejan dentro de cada documento.
"""

import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any

from secopilot.contrato.documentos import Bloque, Documento
from secopilot.contrato.requisitos import Requisito
from secopilot.harness.emparejamiento import UMBRAL, Elemento, Emparejamiento, emparejar, solape
from secopilot.harness.gold import Celda, ElementoDoc, nombre_canonico
from secopilot.harness.metricas import precision, razon, recall

ORIGENES = ("nativo", "ocr")
SEPARADOR_CELDAS = " | "  # el de `texto_extraccion` (`normalizar-tablas`)


def propuesta_como_elemento(requisito: Requisito, orden: int) -> Elemento:
    return Elemento(
        id=str(requisito.id),
        pagina=requisito.pagina,
        texto=requisito.texto_literal,
        orden=orden,
        tipo=requisito.tipo.value,
        categoria=requisito.categoria.value,
    )


def emparejar_por_documento(propuestas: Sequence[Requisito], anotados: Sequence[ElementoDoc]) -> Emparejamiento:
    """El emparejamiento de `harness-v0`, documento a documento. A igualdad, gana lo que viene antes en su lista."""
    por_documento: dict[str, tuple[list[Elemento], list[Elemento]]] = {}
    for orden, r in enumerate(propuestas):
        nombre = nombre_canonico(r.documento_nombre)
        por_documento.setdefault(nombre, ([], []))[0].append(propuesta_como_elemento(r, orden))
    for orden, a in enumerate(anotados):
        elemento = Elemento(a.id, a.pagina, a.texto, orden, a.tipo, a.categoria)
        por_documento.setdefault(a.documento, ([], []))[1].append(elemento)
    total = Emparejamiento([], [], [])
    for extraidos, del_documento in por_documento.values():
        parcial = emparejar(extraidos, del_documento)
        total.pares.extend(parcial.pares)
        total.sin_anotado.extend(parcial.sin_anotado)
        total.sin_propuesta.extend(parcial.sin_propuesta)
    return total


def recuento(anotados: int, propuestas: int, emparejados: int) -> dict[str, Any]:
    return {
        "anotados": anotados,
        "propuestas": propuestas,
        "emparejados": emparejados,
        "precision": precision(emparejados, propuestas),
        "recall": recall(emparejados, anotados),
    }


def resumen_precedencia(numerador: int, denominador: int, con: int, sin_contar: int) -> dict[str, Any]:
    return {
        "aplica": denominador > 0,
        "numerador": numerador,
        "denominador": denominador,
        "proporcion": razon(numerador, denominador),
        "con_propuesta_de_sustituido": con,
        "propuestas_de_sustituido_sin_contar": sin_contar,
    }


def metricas_precedencia(
    anotados: Sequence[ElementoDoc], documentos_api: Sequence[Documento], propuestas: Sequence[Requisito]
) -> dict[str, Any]:
    """De los anotados en un definitivo con proyecto de su rol, cuántos salen solo del definitivo.

    Se empareja por texto, sin mirar la página. `propuestas` son todas las de la API, también las que no cuentan.
    """
    roles: dict[str, str] = {}
    definitivos: set[str] = set()
    proyectos: dict[str, set[str]] = {}
    for d in documentos_api:
        rol = None if d.rol is None else d.rol.efectivo
        version = None if d.version is None else d.version.efectivo
        if rol is None or version is None:
            continue
        nombre = nombre_canonico(d.nombre)
        roles[nombre] = rol.value
        if version.value == "definitivo":
            definitivos.add(nombre)
        elif version.value == "proyecto":
            proyectos.setdefault(rol.value, set()).add(nombre)

    numerador = denominador = con_sustituido = 0
    sin_contar: set[str] = set()
    for anotado in anotados:
        rol_del_anotado = roles.get(anotado.documento)
        if anotado.documento not in definitivos or rol_del_anotado not in proyectos:
            continue
        denominador += 1
        parejas = [p for p in propuestas if solape(p.texto_literal, anotado.texto) >= UMBRAL]
        del_proyecto = [p for p in parejas if nombre_canonico(p.documento_nombre) in proyectos[rol_del_anotado]]
        sin_contar.update(str(p.id) for p in del_proyecto if not p.documento_vigente)
        if any(p.documento_vigente for p in del_proyecto):
            con_sustituido += 1
        elif any(p.documento_vigente and nombre_canonico(p.documento_nombre) == anotado.documento for p in parejas):
            numerador += 1
    return resumen_precedencia(numerador, denominador, con_sustituido, len(sin_contar))


def metricas_por_origen(
    anotados: Sequence[ElementoDoc], propuestas: Sequence[Requisito], paginas_ocr: Mapping[str, Collection[int]]
) -> dict[str, Any]:
    """Precisión y recall de las propuestas que cuentan, según su página tenga texto nativo o se leyera por OCR."""
    documento_de = {str(p.id): nombre_canonico(p.documento_nombre) for p in propuestas}

    def origen(documento: str, pagina: int) -> str:
        return "ocr" if pagina in paginas_ocr.get(documento, ()) else "nativo"

    de_anotados = [origen(a.documento, a.pagina) for a in anotados]
    de_propuestas = [origen(documento_de[str(p.id)], p.pagina) for p in propuestas]
    # Una pareja está en el mismo documento y página: el origen de la propuesta es el del anotado.
    pares = emparejar_por_documento(propuestas, anotados).pares
    de_pares = [origen(documento_de[p.extraido.id], p.extraido.pagina) for p in pares]
    return {o: recuento(de_anotados.count(o), de_propuestas.count(o), de_pares.count(o)) for o in ORIGENES}


def _normalizar(texto: str) -> str:
    return " ".join(unicodedata.normalize("NFC", texto).casefold().split())


def _sin_tildes(texto: str) -> str:
    """Quita los acentos agudo y grave; la eñe y la diéresis se quedan."""
    descompuesto = unicodedata.normalize("NFD", _normalizar(texto))
    return unicodedata.normalize("NFC", descompuesto.replace("\u0301", "").replace("\u0300", ""))


def _celda_en(celda: Celda, bloques: Sequence[Bloque], forma: Callable[[str], str]) -> bool:
    """Si una fila de su página contiene `fila` (en palabras completas) y tiene el par `encabezado: valor`."""
    fila = re.compile(rf"(?<!\w){re.escape(forma(celda.fila))}(?!\w)")
    par = forma(f"{celda.encabezado}: {celda.valor}")
    for bloque in bloques:
        if bloque.pagina != celda.pagina or bloque.tipo.value != "fila_tabla" or bloque.texto_extraccion is None:
            continue
        pares = {forma(parte) for parte in bloque.texto_extraccion.split(SEPARADOR_CELDAS)}
        if par in pares and (fila.search(forma(bloque.texto)) or fila.search(forma(bloque.texto_extraccion))):
            return True
    return False


def resumen_celdas(correctas: int, total: int, tildes_distintas: int) -> dict[str, Any]:
    return {
        "medido": total > 0,
        "correctas": correctas,
        "total": total,
        "proporcion": razon(correctas, total),
        "tildes_distintas": tildes_distintas,
    }


def metricas_celdas(celdas: Sequence[Celda], bloques: Mapping[str, Sequence[Bloque]]) -> dict[str, Any]:
    """Las celdas leídas con su valor bajo su encabezado y en su fila; aparte, las que solo fallan por las tildes.

    `celdas` son las de páginas leídas por OCR y `bloques`, los de cada documento por su nombre.
    """
    correctas = tildes = 0
    for celda in celdas:
        del_documento = bloques.get(celda.documento, ())
        if _celda_en(celda, del_documento, _normalizar):
            correctas += 1
        elif _celda_en(celda, del_documento, _sin_tildes):
            tildes += 1
    return resumen_celdas(correctas, len(celdas), tildes)
