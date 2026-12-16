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
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import httpx

from secopilot.contrato.documentos import ListaDocumentos, ResultadoSubida
from secopilot.contrato.licitaciones import FichasProceso, Licitacion

CABECERA_CSRF = {"X-Requested-With": "secopilot-web"}
URL_POR_DEFECTO = "http://127.0.0.1:8000"
RUTA = "/api/v1"
# (usuario, variable con su clave) de las cuentas de `make cuentas`.
CUENTAS = {"admin": "SECOPILOT_CLAVE_ADMIN", "SINT-A": "SECOPILOT_CLAVE_SINT_A"}
TIEMPO_MAXIMO_S = 300.0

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


def rutina_sha(contexto: Contexto, fila: Fila) -> str:
    """S1-04-sha: crea el borrador, adjunta el archivo y compara el SHA-256 del contenido descargado con el del archivo."""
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
    licitacion_id = Licitacion.model_validate(creada.json()).id

    ruta_documentos = f"{RUTA}/licitaciones/{licitacion_id}/documentos"
    subida = cliente.post(ruta_documentos, files=[("archivos", (ruta.name, original, "application/pdf"))])
    _exigir(subida, 201, "adjuntar el archivo")
    resultado = ResultadoSubida.model_validate(subida.json())
    huella = _sha256(original)
    if resultado.guardados:
        documento_id = resultado.guardados[0].id
        previo = "adjuntado ahora"
    elif [r.causa.value for r in resultado.rechazados] == ["duplicado"]:
        listado = cliente.get(ruta_documentos)
        _exigir(listado, 200, "listar los documentos")
        iguales = [d for d in ListaDocumentos.model_validate(listado.json()).elementos if d.huella_sha256 == huella]
        if not iguales:
            raise ComprobacionFallida("la API dice duplicado, pero el listado no tiene esa huella")
        documento_id = iguales[0].id
        previo = "ya estaba adjunto"
    else:
        causas = ", ".join(r.causa.value for r in resultado.rechazados)
        raise ComprobacionFallida(f"el archivo se rechazó: {causas}")

    descarga = cliente.get(f"{ruta_documentos}/{documento_id}/contenido")
    _exigir(descarga, 200, "descargar el contenido")
    iguales_huella = _sha256(descarga.content) == huella
    detalle = (
        f"SHA-256 descargado igual al del archivo: {'sí' if iguales_huella else 'no'}; {len(original)} bytes; {previo}"
    )
    if not iguales_huella:
        raise ComprobacionFallida(detalle)
    return detalle


# Del `Id` de la fila a su rutina. Cada historia añade la suya; una fila sin rutina se salta.
RUTINAS: dict[str, Rutina] = {"S1-04-sha": rutina_sha}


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


def comprobar(filas: Sequence[Fila], contexto: Contexto, rutinas: Mapping[str, Rutina] = RUTINAS) -> list[Resultado]:
    """Ejecuta cada fila con su rutina. Un fallo de una fila no detiene a las demás."""
    resultados: list[Resultado] = []
    for fila in filas:
        rutina = rutinas.get(fila.id)
        if rutina is None:
            resultados.append(Resultado(fila, "sin rutina", "sin rutina, se salta"))
            continue
        try:
            resultados.append(Resultado(fila, "ok", rutina(contexto, fila)))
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
