"""Corrida de evaluación del harness (EBI-114, FR-26 y FR-27): `python -m secopilot.harness.eval`.

Sube un pliego a la API, espera a la extracción y la validación, empareja las propuestas con el gold (si lo hay) y entre
repeticiones, y escribe `<salida>/<fecha>-<proceso>.md` y `.json` con valores agregados. Con `--conjunto dev` hace lo
mismo con todos los documentos de cada proceso de la partición y añade `<fecha>-dev.md` y `.json` (EBI-102). Lo lanza `make eval` (entorno
propio por repetición) o `tools/humo.py` con `--humo --api <url>` (una API ya levantada). Habla con la API solo por HTTP.
"""

import argparse
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

from secopilot.contrato.documentos import Bloque, Documento
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.requisitos import Requisito
from secopilot.harness.cliente import ClienteApi, ErrorHarness
from secopilot.harness.conjunto import CARPETA_PLIEGOS, ProcesoGold, carpeta_de_pliegos, procesos_de
from secopilot.harness.emparejamiento import Elemento
from secopilot.harness.entorno import Api, api_existente, entorno_propio
from secopilot.harness.gold import GoldInvalido, GoldV1, leer_gold, leer_gold_v1, nombre_canonico
from secopilot.harness.informe import (
    Medicion,
    Repeticion,
    agregar,
    markdown,
    markdown_conjunto,
    medir,
    metricas_coincidencia,
    metricas_coincidencia_por_documento,
    metricas_gold,
    resumen_repeticion,
)
from secopilot.harness.precedencia import propuesta_como_elemento

PROCESO_HUMO = "SINT-HUMO-001"
REPETICIONES_POR_DEFECTO = 2
ESPERA_MAXIMA_S = 3600.0
EN_CURSO = frozenset({"en_cola", "en_procesamiento"})
USUARIO = "admin"
CLAVE_ADMIN = "SECOPILOT_CLAVE_ADMIN"
CARPETA_GOLD = "SECOPILOT_GOLD_DIR"

AbrirApi = Callable[[], AbstractContextManager[Api]]


def _tramo(texto: str) -> tuple[int, int]:
    try:
        desde, hasta = (int(parte) for parte in texto.split("-"))
    except ValueError:
        raise argparse.ArgumentTypeError("el tramo es <desde>-<hasta>, con páginas desde 1") from None
    if not 1 <= desde <= hasta:
        raise argparse.ArgumentTypeError("el tramo es <desde>-<hasta>, con páginas desde 1")
    return desde, hasta


def _argumentos(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="secopilot.harness.eval", description=__doc__)
    parser.add_argument("--proceso", help="código del proceso de SECOP II")
    parser.add_argument("--pliego", type=Path, help="ruta del PDF del pliego")
    parser.add_argument("--gold", type=Path, help="gold con el formato de eval/guia-anotacion.md §8 (opcional)")
    parser.add_argument("--tramo", type=_tramo, help="<desde>-<hasta>: páginas del gold que se miden")
    parser.add_argument("--repeticiones", type=int, default=REPETICIONES_POR_DEFECTO)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--api", help="API ya levantada; sin ella se crea un entorno propio por repetición")
    parser.add_argument("--humo", action="store_true", help=f"--proceso {PROCESO_HUMO} --repeticiones 2, sin gold")
    parser.add_argument("--conjunto", help="dev: todos los procesos de esa partición del gold set")
    args = parser.parse_args(argv)
    if args.conjunto is not None:
        if args.humo or any(v is not None for v in (args.proceso, args.pliego, args.gold, args.tramo)):
            parser.error("--conjunto no se combina con --proceso, --pliego, --gold, --tramo ni --humo")
        if args.conjunto == "test":
            parser.error("la partición test solo se ejecuta una vez, en S8-02")
        if args.conjunto != "dev":
            parser.error("--conjunto solo admite dev")
        if args.repeticiones < 1:
            parser.error("--repeticiones es al menos 1")
        return args
    if args.humo:
        if args.api is None or args.pliego is None:
            parser.error("--humo exige --api y --pliego")
        args.proceso, args.repeticiones, args.gold, args.tramo = PROCESO_HUMO, 2, None, None
    if args.proceso is None or args.pliego is None:
        parser.error("faltan --proceso y --pliego")
    if args.repeticiones < 1:
        parser.error("--repeticiones es al menos 1")
    if args.tramo is not None and args.gold is None:
        parser.error("--tramo exige --gold")
    # El gold solo es exhaustivo dentro de su tramo: medido sobre todo el pliego, cada propuesta correcta de fuera
    # contaría como falso positivo.
    if args.gold is not None and args.tramo is None:
        parser.error("--gold exige --tramo (<desde>-<hasta>, las páginas que el gold anota de forma exhaustiva)")
    return args


def _esperar[T](api: Api, consulta: Callable[[], T | None], paso: str) -> T:
    """Repite `consulta` hasta que dé un valor, llamando a `api.esperar` entre dos consultas."""
    limite = time.monotonic() + ESPERA_MAXIMA_S
    while (valor := consulta()) is None:
        if time.monotonic() >= limite:
            raise ErrorHarness(f"{paso}: no terminó al agotarse la espera")
        api.esperar()
    return valor


def _documento_procesado(
    cliente: ClienteApi, licitacion_id: UUID, documento_id: UUID
) -> Callable[[], Documento | None]:
    def consulta() -> Documento | None:
        documento = next((d for d in cliente.documentos(licitacion_id) if d.id == documento_id), None)
        if documento is None:
            raise ErrorHarness("el documento ya no está en la licitación")
        if documento.estado.value == "procesado":
            return documento
        if documento.estado.value not in EN_CURSO:
            causa = f": {documento.causa_fallo}" if documento.causa_fallo is not None else ""
            raise ErrorHarness(f"el documento quedó {documento.estado.value}{causa}")
        return None

    return consulta


def _ejecucion_terminada(cliente: ClienteApi, licitacion_id: UUID) -> Callable[[], Ejecucion | None]:
    def consulta() -> Ejecucion | None:
        ejecucion_id = cliente.licitacion(licitacion_id).ultima_ejecucion_id
        if ejecucion_id is None:
            return None
        ejecucion = cliente.ejecucion(licitacion_id, ejecucion_id)
        return ejecucion if ejecucion.fin is not None else None

    return consulta


def _repetir(api: Api, proceso: str, pliego: Path, clave: str) -> Repeticion:
    """Una repetición: sesión, borrador, adjunto, espera de la extracción y la validación, y lectura de los resultados."""
    cliente = ClienteApi(api.http)
    cliente.iniciar_sesion(USUARIO, clave)
    licitacion = cliente.crear_licitacion(proceso, cliente.url_de_la_ficha(proceso))
    adjunto = cliente.adjuntar(licitacion.id, pliego.name, pliego.read_bytes())
    documento = _esperar(api, _documento_procesado(cliente, licitacion.id, adjunto.id), "procesar el documento")
    ejecucion = _esperar(api, _ejecucion_terminada(cliente, licitacion.id), "terminar la ejecución")
    if documento.paginas is None or documento.requisitos_descartados is None:
        raise ErrorHarness("el documento está procesado, pero no tiene datos de la extracción")
    orden = cliente.orden_de_bloques(licitacion.id, documento.id)
    requisitos = cliente.requisitos(licitacion.id, documento.id)
    guardadas = [
        Elemento(
            id=str(r.id),
            pagina=r.pagina,
            texto=r.texto_literal,
            orden=orden.get(r.bloque_id, 0),
            tipo=r.tipo.value,
            categoria=r.categoria.value,
        )
        for r in requisitos
    ]
    estados = {str(r.id): r.estado_revision.value for r in requisitos if r.estado_revision is not None}
    return Repeticion(
        paginas=documento.paginas,
        descartados=documento.requisitos_descartados,
        paginas_sin_extraer=None if documento.paginas_sin_extraer is None else len(documento.paginas_sin_extraer),
        guardadas=guardadas,
        estados=estados,
        ejecucion=ejecucion,
    )


@dataclass(frozen=True)
class _RepeticionDeProceso:
    """Una repetición del modo partición: lo que resume el informe y lo que se mide contra el gold."""

    resumen: Repeticion
    documentos: list[Documento]
    propuestas: list[Requisito]
    bloques: dict[str, list[Bloque]]
    por_documento: dict[str, list[Elemento]]


def _sin_nombres_repetidos(nombres: Sequence[str]) -> None:
    """El gold nombra cada documento como queda en la API: dos con el mismo nombre no se pueden emparejar."""
    repetidos = sum(veces > 1 for veces in Counter(map(nombre_canonico, nombres)).values())
    if repetidos:
        raise ErrorHarness(f"{repetidos} nombre(s) con más de un documento: en la API quedan con el mismo nombre")


def _todo_procesado(cliente: ClienteApi, licitacion_id: UUID) -> Callable[[], tuple[list[Documento], Ejecucion] | None]:
    """Los documentos (también los de los ZIP) y la ejecución, cuando ya no queda nada en curso."""
    ejecucion_terminada = _ejecucion_terminada(cliente, licitacion_id)

    def consulta() -> tuple[list[Documento], Ejecucion] | None:
        ejecucion = ejecucion_terminada()
        if ejecucion is None:
            return None
        documentos = cliente.documentos(licitacion_id)
        if any(d.estado.value in EN_CURSO for d in documentos):
            return None
        return documentos, ejecucion

    return consulta


def _repetir_proceso(api: Api, proceso: ProcesoGold, gold: GoldV1, clave: str) -> _RepeticionDeProceso:
    """Un borrador con todos los documentos del proceso, la espera y la lectura de los resultados."""
    cliente = ClienteApi(api.http)
    cliente.iniciar_sesion(USUARIO, clave)
    licitacion = cliente.crear_licitacion(proceso.codigo, cliente.url_de_la_ficha(proceso.codigo))
    carpeta = carpeta_de_pliegos(proceso)
    for ruta in proceso.documentos:
        try:
            contenido = ruta.read_bytes()
        except OSError:
            raise ErrorHarness("no se pudo leer un documento del proceso") from None
        cliente.adjuntar(licitacion.id, ruta.relative_to(carpeta).as_posix(), contenido)
    documentos, ejecucion = _esperar(api, _todo_procesado(cliente, licitacion.id), "procesar los documentos")
    _sin_nombres_repetidos([d.nombre for d in documentos])
    nombres = {d.id: nombre_canonico(d.nombre) for d in documentos}
    ausentes = set(gold.documentos) - set(nombres.values())
    if ausentes:
        raise ErrorHarness(f"el gold anota {len(ausentes)} documento(s) que no están en la API")

    propuestas = cliente.requisitos(licitacion.id)
    con_bloques = {p.documento_id for p in propuestas} | {
        d.id for d in documentos if nombres[d.id] in {c.documento for c in gold.celdas}
    }
    bloques = {d: cliente.bloques(licitacion.id, d) for d in con_bloques}
    orden = {b.id: b.orden for del_documento in bloques.values() for b in del_documento}
    propuestas.sort(key=lambda p: (nombres[p.documento_id], p.pagina, orden.get(p.bloque_id, 0)))
    guardadas = [propuesta_como_elemento(p, orden.get(p.bloque_id, 0)) for p in propuestas]
    por_documento: dict[str, list[Elemento]] = {}
    for propuesta, elemento in zip(propuestas, guardadas, strict=True):
        por_documento.setdefault(nombres[propuesta.documento_id], []).append(elemento)
    sin_extraer = [len(d.paginas_sin_extraer) for d in documentos if d.paginas_sin_extraer is not None]
    resumen = Repeticion(
        paginas=sum(d.paginas or 0 for d in documentos),
        descartados=sum(d.requisitos_descartados or 0 for d in documentos),
        paginas_sin_extraer=sum(sin_extraer) if sin_extraer else None,
        guardadas=guardadas,
        estados={str(p.id): p.estado_revision.value for p in propuestas if p.estado_revision is not None},
        ejecucion=ejecucion,
    )
    return _RepeticionDeProceso(
        resumen=resumen,
        documentos=documentos,
        propuestas=propuestas,
        bloques={nombres[d]: b for d, b in bloques.items()},
        por_documento=por_documento,
    )


def _resumen_de_proceso(repeticion: _RepeticionDeProceso) -> dict[str, Any]:
    ejecucion = repeticion.resumen.ejecucion
    return {
        **resumen_repeticion(repeticion.resumen),
        "documentos_con_fallo": sum(d.estado.value != "procesado" for d in repeticion.documentos),
        "ocr": {
            "paginas": sum(len(d.paginas_requieren_ocr or ()) for d in repeticion.documentos),
            "segundos_por_pagina": ejecucion.ocr_segundos_por_pagina,
            "paginas_en_paralelo": ejecucion.ocr_paginas_en_paralelo,
        },
    }


def _procedencia(ejecucion: Ejecucion) -> dict[str, Any]:
    return {
        "commit": ejecucion.commit,
        "modelos": ejecucion.modelos,
        "prompts": ejecucion.prompts,
        "hash_prompts": ejecucion.hash_prompts,
        "parametros": ejecucion.parametros,
    }


def _escribir(salida: Path, nombre: str, datos: Mapping[str, Any], texto: str) -> Path:
    """Escribe `<nombre>.md` y `.json` y devuelve la ruta del primero."""
    salida.mkdir(parents=True, exist_ok=True)
    destino = salida / f"{nombre}.md"
    destino.write_text(texto, encoding="utf-8")
    destino.with_suffix(".json").write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return destino


def _leer_particion(variables: Mapping[str, str], conjunto: str) -> list[tuple[ProcesoGold, GoldV1]]:
    """Todos los procesos y sus gold, comprobados antes de crear el primer borrador."""
    carpeta = variables.get(CARPETA_GOLD)
    if not carpeta or not Path(carpeta).is_dir():
        raise ErrorHarness(f"falta la carpeta del gold set: define {CARPETA_GOLD} con una carpeta que exista")
    try:
        procesos = procesos_de(Path(carpeta), conjunto)
    except OSError:
        raise ErrorHarness(f"no se pudo leer la carpeta de {CARPETA_GOLD}") from None
    if not procesos:
        raise ErrorHarness(f"la carpeta de {CARPETA_GOLD} no tiene procesos anotados en {conjunto}")
    leidos = []
    for proceso in procesos:
        if not proceso.documentos:
            raise ErrorHarness(f"proceso {proceso.codigo}: no tiene documentos en {CARPETA_PLIEGOS}/")
        try:
            _sin_nombres_repetidos([ruta.name for ruta in proceso.documentos])
            leidos.append((proceso, leer_gold_v1(proceso.gold)))
        except ErrorHarness as error:
            raise ErrorHarness(f"proceso {proceso.codigo}: {error}") from None
        except GoldInvalido as error:
            raise GoldInvalido(f"proceso {proceso.codigo}: {error}") from None
    return leidos


def _ejecutar_conjunto(
    args: argparse.Namespace, abrir_api: AbrirApi, variables: Mapping[str, str], clave: str, fecha: str
) -> Path:
    procesos = _leer_particion(variables, args.conjunto)
    mediciones: list[Medicion] = []
    informes: list[dict[str, str]] = []
    for proceso, gold in procesos:
        repeticiones: list[_RepeticionDeProceso] = []
        for _ in range(args.repeticiones):
            with abrir_api() as api:
                try:
                    repeticiones.append(_repetir_proceso(api, proceso, gold, clave))
                except ErrorHarness as error:
                    raise ErrorHarness(f"proceso {proceso.codigo}: {error}") from None
        primera = repeticiones[0]
        medicion = medir(gold, primera.documentos, primera.propuestas, primera.resumen.estados, primera.bloques)
        datos = {
            "proceso": proceso.codigo,
            "conjunto": args.conjunto,
            "fecha": fecha,
            "documentos": len(proceso.documentos),
            "entorno_compartido": args.api is not None,
            "procedencia": _procedencia(primera.resumen.ejecucion),
            "repeticiones": [_resumen_de_proceso(r) for r in repeticiones],
            "gold": medicion.gold,
            "coincidencia": None
            if args.api is not None
            else metricas_coincidencia_por_documento([r.por_documento for r in repeticiones]),
        }
        informe = _escribir(args.salida, f"{fecha}-{proceso.codigo}", datos, markdown(datos))
        mediciones.append(medicion)
        informes.append({"proceso": proceso.codigo, "informe": informe.with_suffix(".json").name})
    resumen = {"conjunto": args.conjunto, "fecha": fecha, "procesos": informes, "agregado": agregar(mediciones)}
    return _escribir(args.salida, f"{fecha}-{args.conjunto}", resumen, markdown_conjunto(resumen))


def ejecutar(
    argv: Sequence[str],
    *,
    abrir_api: AbrirApi | None = None,
    variables: Mapping[str, str] | None = None,
    hoy: date | None = None,
) -> Path:
    """Hace la corrida y devuelve la ruta del informe Markdown; el JSON queda junto a él."""
    args = _argumentos(argv)
    variables = os.environ if variables is None else variables
    clave = variables.get(CLAVE_ADMIN)
    if not clave:
        raise ErrorHarness(f"falta la variable {CLAVE_ADMIN}")
    if abrir_api is None:
        url = args.api
        abrir_api = (lambda: api_existente(url)) if url else (lambda: entorno_propio(variables))
    fecha = (hoy or date.today()).isoformat()  # noqa: DTZ011 - la fecha local del ingeniero que lo ejecuta
    if args.conjunto is not None:
        return _ejecutar_conjunto(args, abrir_api, variables, clave, fecha)
    anotados = leer_gold(args.gold) if args.gold else None

    repeticiones: list[Repeticion] = []
    for _ in range(args.repeticiones):
        with abrir_api() as api:
            repeticiones.append(_repetir(api, args.proceso, args.pliego, clave))

    primera = repeticiones[0]
    tramo = args.tramo
    datos = {
        "proceso": args.proceso,
        "fecha": fecha,
        "entorno_compartido": args.api is not None,
        "procedencia": _procedencia(primera.ejecucion),
        "repeticiones": [resumen_repeticion(r) for r in repeticiones],
        "gold": None if anotados is None else metricas_gold(primera, anotados, tramo),
        # Con una API compartida las repeticiones releen la misma ejecución: la coincidencia sería siempre 1,0.
        "coincidencia": None if args.api is not None else metricas_coincidencia(repeticiones),
    }
    return _escribir(args.salida, f"{fecha}-{args.proceso}", datos, markdown(datos))


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada. 0 si la corrida terminó; 1 si el flujo falló."""
    try:
        destino = ejecutar(sys.argv[1:] if argv is None else argv)
    except (ErrorHarness, GoldInvalido) as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{destino}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
