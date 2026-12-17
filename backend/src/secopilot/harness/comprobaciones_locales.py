"""Comprobaciones locales de `eval/comprobaciones-locales.md` contra la API levantada (S1-04, decisión P2).

`make comprobar-local RAIZ=<carpeta local del gold set>` lanza `python -m secopilot.harness.comprobaciones_locales`. Lo
ejecuta un ingeniero, nunca la CI ni un agente. Cada fila de la tabla se resuelve con la rutina de `RUTINAS` que
lleva su `Id`; una fila sin rutina sale como «sin rutina, se salta». El resultado va a
`<salida>/comprobaciones-<fecha>.md` y solo lleva valores agregados (recuentos, huellas iguales o no), nunca texto de los
documentos ni las huellas.

La carpeta del gold set llega por `--raiz`: este módulo no lee ninguna variable de entorno que la nombre. Habla con la
API solo por HTTP y solo importa `contrato` (ADR-008 §3.15).
"""

import argparse
import hashlib
import os
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal

import httpx

from secopilot.contrato.documentos import Documento, ListaDocumentos, ResultadoSubida
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.licitaciones import FichasProceso, Licitacion
from secopilot.contrato.requisitos import ListaRequisitos

CABECERA_CSRF = {"X-Requested-With": "secopilot-web"}
URL_POR_DEFECTO = "http://127.0.0.1:8000"
RUTA = "/api/v1"
# (usuario, variable con su clave) de las cuentas de `make cuentas`.
CUENTAS = {"admin": "SECOPILOT_CLAVE_ADMIN", "SINT-A": "SECOPILOT_CLAVE_SINT_A"}
TIEMPO_MAXIMO_S = 300.0
# Un pliego de decenas de páginas son varios minutos de llamadas al modelo, una por página.
ESPERA_PROCESAMIENTO_S = 3600.0
INTERVALO_CONSULTA_S = 5.0
LIMITE_PAGINA = 200
MISMO_ARCHIVO = re.compile(r"El mismo pliego de (\S+)")

Estado = Literal["ok", "falla", "sin rutina"]


class ComprobacionFallida(Exception):
    """La comprobación no dio el valor esperado; el mensaje va al informe, sin texto de documentos."""


@dataclass(frozen=True)
class Fila:
    """Una fila de la tabla: sus seis columnas, sin las comillas invertidas de los códigos."""

    id: str
    issue: str
    perfil: str
    archivo: str
    orden: str
    esperado: str


@dataclass(frozen=True)
class Resultado:
    fila: Fila
    estado: Estado
    detalle: str


class Contexto:
    """Lo que una rutina usa: la carpeta local, las claves del entorno y los clientes HTTP con sesión (uno por cuenta)."""

    def __init__(self, raiz: Path, entorno: Mapping[str, str], crear_cliente: Callable[[], httpx.Client]) -> None:
        self.raiz = raiz
        self._entorno = entorno
        self._crear_cliente = crear_cliente
        self._clientes: dict[str, httpx.Client] = {}

    def cliente(self, usuario: str) -> httpx.Client:
        """El cliente con la sesión iniciada de `usuario` (`admin` o `SINT-A`), con la clave de `make cuentas`."""
        if usuario not in self._clientes:
            variable = CUENTAS[usuario]
            clave = self._entorno.get(variable)
            if not clave:
                raise ComprobacionFallida(f"falta la variable {variable}")
            cliente = self._crear_cliente()
            respuesta = cliente.post(f"{RUTA}/sesion", json={"usuario": usuario, "clave": clave})
            _exigir(respuesta, 200, f"iniciar sesión como {usuario}")
            self._clientes[usuario] = cliente
        return self._clientes[usuario]

    def archivo(self, relativo: str) -> Path:
        """La ruta de `relativo` bajo la carpeta local; no puede salir de ella."""
        raiz = self.raiz.resolve()
        ruta = (raiz / relativo).resolve()
        if not ruta.is_relative_to(raiz):
            raise ComprobacionFallida("el archivo de la fila sale de la carpeta indicada")
        if not ruta.is_file():
            raise ComprobacionFallida("el archivo de la fila no existe bajo la carpeta indicada")
        return ruta

    def cerrar(self) -> None:
        for cliente in self._clientes.values():
            cliente.close()


Rutina = Callable[[Contexto, Fila], str]


def _exigir(respuesta: httpx.Response, esperados: int | tuple[int, ...], paso: str) -> None:
    validos = (esperados,) if isinstance(esperados, int) else esperados
    if respuesta.status_code not in validos:
        raise ComprobacionFallida(f"{paso}: la API respondió {respuesta.status_code}")


def _sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


@dataclass(frozen=True)
class Adjunto:
    """El archivo de la fila ya adjunto a su borrador."""

    ruta_licitacion: str
    documento: Documento
    original: bytes
    previo: str


def _adjuntar(contexto: Contexto, fila: Fila) -> Adjunto:
    """Crea (o recupera) el borrador del proceso y adjunta el archivo; si ya estaba, usa el que hay."""
    ruta = contexto.archivo(fila.archivo)
    codigo = fila.archivo.split("/", 1)[0]
    original = ruta.read_bytes()
    cliente = contexto.cliente("admin")

    consulta = cliente.get(f"{RUTA}/secop/procesos", params={"codigo": codigo})
    _exigir(consulta, 200, "consultar el proceso")
    fichas = FichasProceso.model_validate(consulta.json()).fichas
    if not fichas:
        raise ComprobacionFallida("SECOP II no devolvió fichas del proceso")
    creada = cliente.post(f"{RUTA}/licitaciones", json={"codigo": codigo, "url_proceso": fichas[0].url})
    _exigir(creada, (200, 201), "crear el borrador")
    ruta_licitacion = f"{RUTA}/licitaciones/{Licitacion.model_validate(creada.json()).id}"

    subida = cliente.post(
        f"{ruta_licitacion}/documentos", files=[("archivos", (ruta.name, original, "application/pdf"))]
    )
    _exigir(subida, 201, "adjuntar el archivo")
    resultado = ResultadoSubida.model_validate(subida.json())
    if resultado.guardados:
        return Adjunto(ruta_licitacion, resultado.guardados[0], original, "adjuntado ahora")
    if [r.causa.value for r in resultado.rechazados] == ["duplicado"]:
        huella = _sha256(original)
        iguales = [d for d in _documentos(cliente, ruta_licitacion) if d.huella_sha256 == huella]
        if not iguales:
            raise ComprobacionFallida("la API dice duplicado, pero el listado no tiene esa huella")
        return Adjunto(ruta_licitacion, iguales[0], original, "ya estaba adjunto")
    causas = ", ".join(r.causa.value for r in resultado.rechazados)
    raise ComprobacionFallida(f"el archivo se rechazó: {causas}")


def _documentos(cliente: httpx.Client, ruta_licitacion: str) -> list[Documento]:
    listado = cliente.get(f"{ruta_licitacion}/documentos")
    _exigir(listado, 200, "listar los documentos")
    return ListaDocumentos.model_validate(listado.json()).elementos


def rutina_sha(contexto: Contexto, fila: Fila) -> str:
    """S1-04-sha: crea el borrador, adjunta el archivo y compara el SHA-256 del contenido descargado con el del archivo."""
    adjunto = _adjuntar(contexto, fila)
    descarga = contexto.cliente("admin").get(f"{adjunto.ruta_licitacion}/documentos/{adjunto.documento.id}/contenido")
    _exigir(descarga, 200, "descargar el contenido")
    iguales = _sha256(descarga.content) == _sha256(adjunto.original)
    detalle = (
        f"SHA-256 descargado igual al del archivo: {'sí' if iguales else 'no'}; "
        f"{len(adjunto.original)} bytes; {adjunto.previo}"
    )
    if not iguales:
        raise ComprobacionFallida(detalle)
    return detalle


def _esperar_ejecucion(cliente: httpx.Client, ruta_licitacion: str) -> Ejecucion:
    """La última ejecución cuando ya no le quedan trabajos. La validación sigue después de que el documento se procese."""
    limite = time.monotonic() + ESPERA_PROCESAMIENTO_S
    while (ejecucion := _ultima_ejecucion(cliente, ruta_licitacion)).fin is None:
        if time.monotonic() >= limite:
            raise ComprobacionFallida("la ejecución no terminó al agotarse la espera")
        time.sleep(INTERVALO_CONSULTA_S)
    return ejecucion


def _recuento_validacion(ejecucion: Ejecucion) -> str:
    """Los requisitos en cada estado de revisión, o que la validación no corrió."""
    etapa = next((e for e in ejecucion.etapas if e.etapa == "validacion"), None)
    if etapa is None or etapa.por_estado is None:
        return "sin validación"
    return (
        f"validación: {etapa.por_estado.validado_automaticamente} validados automáticamente y "
        f"{etapa.por_estado.pendiente_revision} pendientes de revisión ({etapa.fallidos} por fallo), "
        f"{etapa.duracion_s:.0f} s"
    )


def _esperar_procesado(cliente: httpx.Client, adjunto: Adjunto) -> Documento:
    """El documento cuando deja de procesarse. Falla si termina en un estado de error o se agota la espera."""
    limite = time.monotonic() + ESPERA_PROCESAMIENTO_S
    while True:
        documento = next(
            (d for d in _documentos(cliente, adjunto.ruta_licitacion) if d.id == adjunto.documento.id), None
        )
        if documento is None:
            raise ComprobacionFallida("el documento ya no está en la licitación")
        if documento.estado.value == "procesado":
            return documento
        if documento.causa_fallo is not None:
            raise ComprobacionFallida(f"el documento quedó {documento.estado.value}: {documento.causa_fallo}")
        if time.monotonic() >= limite:
            raise ComprobacionFallida(f"el documento sigue {documento.estado.value} al agotarse la espera")
        time.sleep(INTERVALO_CONSULTA_S)


def _paginas_de_requisitos(cliente: httpx.Client, adjunto: Adjunto) -> list[int]:
    """La página de cada requisito guardado del documento."""
    paginas: list[int] = []
    while True:
        respuesta = cliente.get(
            f"{adjunto.ruta_licitacion}/requisitos",
            params={
                "documento_id": str(adjunto.documento.id),
                "limite": LIMITE_PAGINA,
                "desplazamiento": len(paginas),
            },
        )
        _exigir(respuesta, 200, "listar los requisitos")
        lote = ListaRequisitos.model_validate(respuesta.json())
        paginas += [r.pagina for r in lote.elementos]
        if not lote.elementos or len(paginas) >= lote.total:
            return paginas


def _ultima_ejecucion(cliente: httpx.Client, ruta_licitacion: str) -> Ejecucion:
    licitacion = cliente.get(ruta_licitacion)
    _exigir(licitacion, 200, "consultar la licitación")
    ejecucion_id = Licitacion.model_validate(licitacion.json()).ultima_ejecucion_id
    if ejecucion_id is None:
        raise ComprobacionFallida("la licitación no tiene ninguna ejecución")
    registro = cliente.get(f"{ruta_licitacion}/ejecuciones/{ejecucion_id}")
    _exigir(registro, 200, "consultar la ejecución")
    return Ejecucion.model_validate(registro.json())


def rutina_extraccion(contexto: Contexto, fila: Fila) -> str:
    """S1-06-extraccion: espera a que terminen la extracción y la validación (S1-07) e informa de los recuentos.

    No tiene valor esperado. El tiempo, los tokens y la validación son de toda la ejecución de la licitación.
    Los requisitos repetidos se guardan una vez, así que las propuestas son los guardados más los descartados.
    """
    adjunto = _adjuntar(contexto, fila)
    cliente = contexto.cliente("admin")
    documento = _esperar_procesado(cliente, adjunto)
    if documento.paginas is None or documento.requisitos_descartados is None:
        raise ComprobacionFallida("el documento está procesado, pero no tiene datos de la extracción")
    ejecucion = _esperar_ejecucion(cliente, adjunto.ruta_licitacion)
    segundos = next((e.duracion_s for e in ejecucion.etapas if e.etapa == "extraccion"), None)
    if segundos is None:
        raise ComprobacionFallida("la última ejecución no tiene la etapa de extracción")

    por_pagina = Counter(_paginas_de_requisitos(cliente, adjunto))
    guardados, descartados = por_pagina.total(), documento.requisitos_descartados
    propuestas = guardados + descartados
    verificadas = f"{100 * guardados / propuestas:.1f} %" if propuestas else "sin propuestas"
    rechazadas = documento.paginas_sin_extraer or []
    sin_extraer = (
        f"{len(rechazadas)} páginas sin extraer (rechazadas por el modelo): {', '.join(map(str, rechazadas))}; "
        if rechazadas
        else ""
    )
    reparto = ", ".join(f"p. {pagina}: {n}" for pagina, n in sorted(por_pagina.items())) or "ninguno"
    return (
        f"{documento.paginas} páginas; {propuestas} propuestas ({propuestas / documento.paginas:.2f} por página); "
        f"{guardados} con cita verificada ({verificadas}); {descartados} descartadas; "
        f"{sin_extraer}"
        f"{segundos / documento.paginas:.1f} s por página ({segundos:.0f} s en total); "
        f"{_recuento_validacion(ejecucion)}; "
        f"tokens de toda la ejecución: {ejecucion.tokens_entrada} de entrada y {ejecucion.tokens_salida} de salida; "
        f"modelo {', '.join(ejecucion.modelos) or '-'}; {adjunto.previo}. Verificadas por página: {reparto}"
    )


# Del `Id` de la fila a su rutina. Cada historia añade la suya; una fila sin rutina se salta.
RUTINAS: dict[str, Rutina] = {"S1-04-sha": rutina_sha, "S1-06-extraccion": rutina_extraccion}


def leer_filas(texto: str) -> list[Fila]:
    """Las filas de datos de la tabla de comprobaciones (las que tienen seis columnas y un `Id` que no es el encabezado)."""
    filas: list[Fila] = []
    for linea in texto.splitlines():
        if not linea.startswith("|"):
            continue
        celdas = [re.sub(r"^`(.*)`$", r"\1", c.strip()) for c in linea.strip().strip("|").split("|")]
        if len(celdas) != 6 or celdas[0] in {"Id", ""} or set(celdas[0]) <= {"-", ":"}:
            continue
        filas.append(Fila(*celdas))
    return filas


def _con_archivo(fila: Fila, filas: Sequence[Fila]) -> Fila:
    """La fila con su ruta: «El mismo pliego de <Id>» es el archivo de esa otra fila."""
    referencia = MISMO_ARCHIVO.fullmatch(fila.archivo)
    if referencia is None:
        return fila
    archivo = next((f.archivo for f in filas if f.id == referencia[1]), None)
    if archivo is None:
        raise ComprobacionFallida(f"la tabla no tiene la fila {referencia[1]}")
    return replace(fila, archivo=archivo)


def comprobar(filas: Sequence[Fila], contexto: Contexto, rutinas: Mapping[str, Rutina] = RUTINAS) -> list[Resultado]:
    """Ejecuta cada fila con su rutina. Un fallo de una fila no detiene a las demás."""
    resultados: list[Resultado] = []
    for fila in filas:
        rutina = rutinas.get(fila.id)
        if rutina is None:
            resultados.append(Resultado(fila, "sin rutina", "sin rutina, se salta"))
            continue
        try:
            resultados.append(Resultado(fila, "ok", rutina(contexto, _con_archivo(fila, filas))))
        except ComprobacionFallida as error:
            resultados.append(Resultado(fila, "falla", str(error)))
        except httpx.HTTPError as error:
            resultados.append(Resultado(fila, "falla", f"error de red: {type(error).__name__}"))
    return resultados


def informe(resultados: Sequence[Resultado], fecha: date) -> str:
    """El informe en Markdown: una línea por fila, con valores agregados y nunca texto de los documentos."""
    lineas = [
        f"# Comprobaciones locales {fecha.isoformat()}",
        "",
        "| Id | Issue | Resultado | Detalle |",
        "|---|---|---|---|",
    ]
    lineas += [f"| {r.fila.id} | {r.fila.issue} | {r.estado} | {r.detalle} |" for r in resultados]
    return "\n".join(lineas) + "\n"


def ejecutar(
    tabla: Path,
    raiz: Path,
    salida: Path,
    *,
    url: str = URL_POR_DEFECTO,
    entorno: Mapping[str, str] | None = None,
    hoy: date | None = None,
    crear_cliente: Callable[[], httpx.Client] | None = None,
) -> tuple[Path, list[Resultado]]:
    """Lee la tabla, ejecuta las filas y escribe `<salida>/comprobaciones-<fecha>.md`. Devuelve la ruta y los resultados."""
    fabrica = crear_cliente or (lambda: httpx.Client(base_url=url, headers=CABECERA_CSRF, timeout=TIEMPO_MAXIMO_S))
    contexto = Contexto(raiz, os.environ if entorno is None else entorno, fabrica)
    try:
        resultados = comprobar(leer_filas(tabla.read_text(encoding="utf-8")), contexto)
    finally:
        contexto.cerrar()
    fecha = hoy or date.today()  # noqa: DTZ011 - la fecha local del ingeniero que lo ejecuta
    salida.mkdir(parents=True, exist_ok=True)
    destino = salida / f"comprobaciones-{fecha.isoformat()}.md"
    destino.write_text(informe(resultados, fecha), encoding="utf-8")
    return destino, resultados


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada. 0 si ninguna fila falla; 1 si alguna falla."""
    parser = argparse.ArgumentParser(prog="secopilot.harness.comprobaciones_locales")
    parser.add_argument("--raiz", type=Path, required=True, help="carpeta local del gold set (la da el ingeniero)")
    parser.add_argument("--tabla", type=Path, default=Path("../eval/comprobaciones-locales.md"))
    parser.add_argument("--salida", type=Path, default=Path("../eval/corridas"))
    parser.add_argument("--url", default=URL_POR_DEFECTO, help="la API levantada en local")
    args = parser.parse_args(argv)
    destino, resultados = ejecutar(args.tabla, args.raiz, args.salida, url=args.url)
    sys.stdout.write(f"{destino}\n")
    for resultado in resultados:
        sys.stdout.write(f"{resultado.fila.id}: {resultado.estado}\n")
    return 1 if any(r.estado == "falla" for r in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
