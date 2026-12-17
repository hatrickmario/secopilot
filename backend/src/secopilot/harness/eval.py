"""Corrida de evaluación del harness (EBI-114, FR-26 y FR-27): `python -m secopilot.harness.eval`.

Sube un pliego a la API, espera a la extracción y la validación, empareja las propuestas con el gold (si lo hay) y entre
repeticiones, y escribe `<salida>/<fecha>-<proceso>.md` y `.json` con valores agregados. Lo lanza `make eval` (entorno
propio por repetición) o `tools/humo.py` con `--humo --api <url>` (una API ya levantada). Habla con la API solo por HTTP.
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path
from uuid import UUID

from secopilot.contrato.documentos import Documento
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.harness.cliente import ClienteApi, ErrorHarness
from secopilot.harness.emparejamiento import Elemento
from secopilot.harness.entorno import Api, api_existente, entorno_propio
from secopilot.harness.gold import leer_gold
from secopilot.harness.informe import (
    Repeticion,
    markdown,
    metricas_coincidencia,
    metricas_gold,
    resumen_repeticion,
)

PROCESO_HUMO = "SINT-HUMO-001"
REPETICIONES_POR_DEFECTO = 2
ESPERA_MAXIMA_S = 3600.0
EN_CURSO = frozenset({"en_cola", "en_procesamiento"})
USUARIO = "admin"
CLAVE_ADMIN = "SECOPILOT_CLAVE_ADMIN"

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
    args = parser.parse_args(argv)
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
    anotados = leer_gold(args.gold) if args.gold else None

    repeticiones: list[Repeticion] = []
    for _ in range(args.repeticiones):
        with abrir_api() as api:
            repeticiones.append(_repetir(api, args.proceso, args.pliego, clave))

    primera = repeticiones[0]
    ejecucion = primera.ejecucion
    tramo = args.tramo
    fecha = hoy or date.today()  # noqa: DTZ011 - la fecha local del ingeniero que lo ejecuta
    datos = {
        "proceso": args.proceso,
        "fecha": fecha.isoformat(),
        "entorno_compartido": args.api is not None,
        "procedencia": {
            "commit": ejecucion.commit,
            "modelos": ejecucion.modelos,
            "prompts": ejecucion.prompts,
            "hash_prompts": ejecucion.hash_prompts,
            "parametros": ejecucion.parametros,
        },
        "repeticiones": [resumen_repeticion(r) for r in repeticiones],
        "gold": None if anotados is None else metricas_gold(primera, anotados, tramo),
        # Con una API compartida las repeticiones releen la misma ejecución: la coincidencia sería siempre 1,0.
        "coincidencia": None if args.api is not None else metricas_coincidencia(repeticiones),
    }
    args.salida.mkdir(parents=True, exist_ok=True)
    destino: Path = args.salida / f"{fecha.isoformat()}-{args.proceso}.md"
    destino.write_text(markdown(datos), encoding="utf-8")
    destino.with_suffix(".json").write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return destino


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada. 0 si la corrida terminó; 1 si el flujo falló."""
    try:
        destino = ejecutar(sys.argv[1:] if argv is None else argv)
    except ErrorHarness as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{destino}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
