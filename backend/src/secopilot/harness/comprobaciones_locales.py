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
import html
import os
import re
import statistics
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx

from secopilot.contrato.documentos import Bloque, Documento, ListaBloques, ListaDocumentos, ResultadoSubida
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.licitaciones import FichasProceso, Licitacion
from secopilot.contrato.postulaciones import ListaResultados, Postulacion
from secopilot.contrato.postulaciones import Resultado as ResultadoValoracion
from secopilot.contrato.requisitos import ListaRequisitos, Requisito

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
RUTA_REPOSITORIO = f"{RUTA}/repositorio"
MISMO_ARCHIVO = re.compile(r"El mismo pliego de (\S+)")
DOCUMENTOS_DE = re.compile(r"Los documentos de ([\w.-]+)")
POR_COMPLETAR = "<por completar>"
PLIEGO_Y_OTRO = re.compile(r"El pliego de (\S+) y, desde S2-04, `([^`]+)`")
# La celda «Los 12 archivos de `carpeta/` (…)» y, en el valor esperado, «`archivo`: rol, versión».
CARPETA_DE_LA_CELDA = re.compile(r"`([^`]+)/`")
CLASIFICACION_DE_LA_CELDA = re.compile(r"`([^`]+)`: (\w+)(?:, (proyecto|definitivo|unica))?")
PAGINAS_ESPERADAS = re.compile(r"(\d+) páginas leídas, (\d+) marcadas")
# La licitación de S1-11b es la del pliego que extrae S1-06 (decisión de MJ en el PR #76).
FILA_DEL_PLIEGO = "S1-06-extraccion"
# Las comprobaciones del spike S0-05 y las de celda e identificador, con su texto ya versionado: la rutina de OCR solo
# informa de sus números.
COMPROBACIONES_OCR = Path(__file__).resolve().parents[4] / "docs" / "spikes" / "ocr-comprobaciones.md"
VENTANA_ASOCIACION = 300  # caracteres entre las dos partes de una comprobación, como en el spike

Estado = Literal["ok", "falla", "sin rutina"]


class ComprobacionFallida(Exception):
    """La comprobación no dio el valor esperado; el mensaje va al informe, sin texto de documentos."""


class ArchivoNoAdjuntable(ComprobacionFallida):
    """La licitación ya está publicada sin el archivo, así que no se puede adjuntar."""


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

    def __init__(
        self,
        raiz: Path,
        entorno: Mapping[str, str],
        crear_cliente: Callable[[], httpx.Client],
        *,
        espera_s: float = ESPERA_PROCESAMIENTO_S,
        intervalo_s: float = INTERVALO_CONSULTA_S,
    ) -> None:
        self.raiz = raiz
        self.espera_s = espera_s  # lo más que se espera al worker
        self.intervalo_s = intervalo_s  # entre consultas mientras tanto
        self._entorno = entorno
        self._crear_cliente = crear_cliente
        self._clientes: dict[str, httpx.Client] = {}
        # Toda la tabla, para las rutinas que usan el archivo de otra fila; la pone `comprobar`.
        self.filas: Sequence[Fila] = ()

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

    def _ruta(self, relativo: str) -> Path:
        if POR_COMPLETAR in relativo:
            raise ComprobacionFallida("la columna «Archivo» de la fila está por completar")
        raiz = self.raiz.resolve()
        ruta = (raiz / relativo).resolve()
        if not ruta.is_relative_to(raiz):
            raise ComprobacionFallida("el archivo de la fila sale de la carpeta indicada")
        return ruta

    def archivo(self, relativo: str) -> Path:
        """La ruta de `relativo` bajo la carpeta local; no puede salir de ella."""
        ruta = self._ruta(relativo)
        if not ruta.is_file():
            raise ComprobacionFallida("el archivo de la fila no existe bajo la carpeta indicada")
        return ruta

    def archivos(self, relativo: str) -> list[Path]:
        """Los PDF de `relativo`: el archivo, o los `.pdf` de la carpeta (sin subcarpetas) por orden de nombre."""
        ruta = self._ruta(relativo)
        if ruta.is_file():
            return [ruta]
        if not ruta.is_dir():
            raise ComprobacionFallida("el archivo de la fila no existe bajo la carpeta indicada")
        pdfs = sorted(p for p in ruta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
        if not pdfs:
            raise ComprobacionFallida("la carpeta de la fila no tiene ningún PDF")
        return pdfs

    def carpeta(self, relativo: str) -> list[Path]:
        """Todos los archivos de la carpeta `relativo`, sin subcarpetas ni ocultos, por orden de nombre."""
        ruta = self._ruta(relativo)
        if not ruta.is_dir():
            raise ComprobacionFallida("la carpeta de la fila no existe bajo la carpeta indicada")
        archivos = sorted(p for p in ruta.iterdir() if p.is_file() and not p.name.startswith("."))
        if not archivos:
            raise ComprobacionFallida("la carpeta de la fila está vacía")
        return archivos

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
    licitacion = Licitacion.model_validate(creada.json())
    ruta_licitacion = f"{RUTA}/licitaciones/{licitacion.id}"
    if licitacion.estado.value == "publicada":  # S1-11b la publica; ya no admite documentos
        documento = _por_huella(_documentos(cliente, ruta_licitacion), _sha256(original))
        if documento is None:
            raise ArchivoNoAdjuntable("la licitación está publicada y no tiene el archivo")
        return Adjunto(ruta_licitacion, documento, original, "ya estaba adjunto (licitación publicada)")

    subida = cliente.post(
        f"{ruta_licitacion}/documentos", files=[("archivos", (ruta.name, original, "application/pdf"))]
    )
    _exigir(subida, 201, "adjuntar el archivo")
    resultado = ResultadoSubida.model_validate(subida.json())
    if resultado.guardados:
        return Adjunto(ruta_licitacion, resultado.guardados[0], original, "adjuntado ahora")
    if [r.causa.value for r in resultado.rechazados] == ["duplicado"]:
        documento = _por_huella(_documentos(cliente, ruta_licitacion), _sha256(original))
        if documento is None:
            raise ComprobacionFallida("la API dice duplicado, pero el listado no tiene esa huella")
        return Adjunto(ruta_licitacion, documento, original, "ya estaba adjunto")
    causas = ", ".join(r.causa.value for r in resultado.rechazados)
    raise ComprobacionFallida(f"el archivo se rechazó: {causas}")


def _por_huella(documentos: Sequence[Documento], huella: str) -> Documento | None:
    return next((d for d in documentos if d.huella_sha256 == huella), None)


def _documentos(cliente: httpx.Client, ruta_licitacion: str) -> list[Documento]:
    """Los documentos de una licitación, o los del repositorio de la empresa con `ruta_licitacion=RUTA_REPOSITORIO`."""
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


def _esperar_ejecucion(contexto: Contexto, cliente: httpx.Client, ruta_licitacion: str) -> Ejecucion:
    """La última ejecución cuando ya no le quedan trabajos. La validación sigue después de que el documento se procese."""
    limite = time.monotonic() + contexto.espera_s
    while (ejecucion := _ultima_ejecucion(cliente, ruta_licitacion)).fin is None:
        if time.monotonic() >= limite:
            raise ComprobacionFallida("la ejecución no terminó al agotarse la espera")
        time.sleep(contexto.intervalo_s)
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


def _esperar_procesado(contexto: Contexto, cliente: httpx.Client, adjunto: Adjunto) -> Documento:
    """El documento cuando deja de procesarse. Falla si termina en un estado de error o se agota la espera."""
    limite = time.monotonic() + contexto.espera_s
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
        time.sleep(contexto.intervalo_s)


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


def _paginas_sin_extraer(paginas: Sequence[int] | None) -> str:
    """Las páginas que el modelo rechazó (EBI-138), también cuando no hay ninguna o la API no da el dato."""
    if paginas is None:
        return "páginas sin extraer: sin dato"
    if not paginas:
        return "páginas sin extraer: ninguna"
    return f"{len(paginas)} páginas sin extraer (rechazadas por el modelo): {', '.join(map(str, paginas))}"


def rutina_extraccion(contexto: Contexto, fila: Fila) -> str:
    """S1-06-extraccion: espera a que terminen la extracción y la validación (S1-07) e informa de los recuentos.

    No tiene valor esperado. El tiempo, los tokens y la validación son de toda la ejecución de la licitación.
    Los requisitos repetidos se guardan una vez, así que las propuestas son los guardados más los descartados.
    """
    adjunto = _adjuntar(contexto, fila)
    cliente = contexto.cliente("admin")
    documento = _esperar_procesado(contexto, cliente, adjunto)
    if documento.paginas is None or documento.requisitos_descartados is None:
        raise ComprobacionFallida("el documento está procesado, pero no tiene datos de la extracción")
    ejecucion = _esperar_ejecucion(contexto, cliente, adjunto.ruta_licitacion)
    segundos = next((e.duracion_s for e in ejecucion.etapas if e.etapa == "extraccion"), None)
    if segundos is None:
        raise ComprobacionFallida("la última ejecución no tiene la etapa de extracción")

    por_pagina = Counter(_paginas_de_requisitos(cliente, adjunto))
    guardados, descartados = por_pagina.total(), documento.requisitos_descartados
    propuestas = guardados + descartados
    verificadas = f"{100 * guardados / propuestas:.1f} %" if propuestas else "sin propuestas"
    reparto = ", ".join(f"p. {pagina}: {n}" for pagina, n in sorted(por_pagina.items())) or "ninguno"
    return (
        f"{documento.paginas} páginas; {propuestas} propuestas ({propuestas / documento.paginas:.2f} por página); "
        f"{guardados} con cita verificada ({verificadas}); {descartados} descartadas; "
        f"{_paginas_sin_extraer(documento.paginas_sin_extraer)}; "
        f"{segundos / documento.paginas:.1f} s por página ({segundos:.0f} s en total); "
        f"{_recuento_validacion(ejecucion)}; "
        f"tokens de toda la ejecución: {ejecucion.tokens_entrada} de entrada y {ejecucion.tokens_salida} de salida; "
        f"modelo {', '.join(ejecucion.modelos) or '-'}; {adjunto.previo}. Verificadas por página: {reparto}"
    )


def _cargar_repositorio(contexto: Contexto, fila: Fila) -> tuple[list[Documento], int]:
    """Sube cada PDF de la fila al repositorio de `SINT-A`. Devuelve sus documentos, en orden, y cuántos ya estaban."""
    cliente = contexto.cliente("SINT-A")
    documentos: list[Documento] = []
    previos = 0
    for ruta in contexto.archivos(fila.archivo):
        original = ruta.read_bytes()
        subida = cliente.post(
            f"{RUTA_REPOSITORIO}/documentos", files=[("archivos", (ruta.name, original, "application/pdf"))]
        )
        _exigir(subida, 201, "cargar un documento en el repositorio")
        resultado = ResultadoSubida.model_validate(subida.json())
        if resultado.guardados:
            documentos.append(resultado.guardados[0])
            continue
        if [r.causa.value for r in resultado.rechazados] != ["duplicado"]:
            causas = ", ".join(r.causa.value for r in resultado.rechazados)
            raise ComprobacionFallida(f"un documento se rechazó: {causas}")
        documento = _por_huella(_documentos(cliente, RUTA_REPOSITORIO), _sha256(original))
        if documento is None:
            raise ComprobacionFallida("la API dice duplicado, pero el repositorio no tiene esa huella")
        documentos.append(documento)
        previos += 1
    return documentos, previos


def _esperar_indexados(contexto: Contexto, cliente: httpx.Client, documentos: Sequence[Documento]) -> list[Documento]:
    """Los documentos del repositorio cuando están procesados e indexados (con `fragmentos`), en el mismo orden."""
    limite = time.monotonic() + contexto.espera_s
    while True:
        por_id = {d.id: d for d in _documentos(cliente, RUTA_REPOSITORIO)}
        actuales = [por_id.get(d.id) for d in documentos]
        if any(d is None for d in actuales):
            raise ComprobacionFallida("un documento ya no está en el repositorio")
        listos = [d for d in actuales if d is not None]
        fallido = next((d for d in listos if d.causa_fallo is not None), None)
        if fallido is not None:
            raise ComprobacionFallida(f"un documento quedó {fallido.estado.value}: {fallido.causa_fallo}")
        if all(d.estado.value == "procesado" and d.fragmentos is not None for d in listos):
            return listos
        if time.monotonic() >= limite:
            raise ComprobacionFallida("los documentos no quedaron indexados al agotarse la espera")
        time.sleep(contexto.intervalo_s)


def rutina_repositorio(contexto: Contexto, fila: Fila) -> str:
    """S1-09a-repositorio: `SINT-A` carga los PDF de la fila y espera a que queden procesados e indexados.

    Compara las páginas leídas y las marcadas «requiere OCR» con el valor esperado, si la fila lo da en cifras.
    """
    cargados, previos = _cargar_repositorio(contexto, fila)
    documentos = _esperar_indexados(contexto, contexto.cliente("SINT-A"), cargados)
    paginas = sum(d.paginas or 0 for d in documentos)
    ocr = sum(len(d.paginas_requieren_ocr or []) for d in documentos)
    fragmentos = sum(d.fragmentos or 0 for d in documentos)
    detalle = (
        f"{len(documentos)} documentos; {paginas} páginas leídas, {ocr} marcadas «requiere OCR»; "
        f"{fragmentos} fragmentos; {previos} ya estaban en el repositorio"
    )
    esperado = PAGINAS_ESPERADAS.search(fila.esperado)
    if esperado is not None and (paginas, ocr) != (int(esperado[1]), int(esperado[2])):
        raise ComprobacionFallida(f"se esperaban {esperado[0]}: {detalle}")
    return detalle


def _sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    return " ".join("".join(c for c in descompuesto if not unicodedata.combining(c)).split())


def _publicar(cliente: httpx.Client, ruta_licitacion: str) -> str:
    """Confirma los requisitos pendientes y publica la licitación, si sigue en borrador."""
    consulta = cliente.get(ruta_licitacion)
    _exigir(consulta, 200, "consultar la licitación")
    if Licitacion.model_validate(consulta.json()).estado.value == "publicada":
        return "ya estaba publicada"
    _exigir(cliente.post(f"{ruta_licitacion}/requisitos/confirmar-pendientes"), 200, "confirmar los pendientes")
    _exigir(cliente.post(f"{ruta_licitacion}/publicar"), 200, "publicar la licitación")
    return "publicada ahora"


def _requisitos(cliente: httpx.Client, ruta_licitacion: str) -> list[Requisito]:
    """Todos los requisitos que la cuenta ve en la licitación, por documento y orden de aparición."""
    requisitos: list[Requisito] = []
    while True:
        respuesta = cliente.get(
            f"{ruta_licitacion}/requisitos", params={"limite": LIMITE_PAGINA, "desplazamiento": len(requisitos)}
        )
        _exigir(respuesta, 200, "listar los requisitos")
        lote = ListaRequisitos.model_validate(respuesta.json())
        requisitos += lote.elementos
        if not lote.elementos or len(requisitos) >= lote.total:
            return requisitos


def _elegir_requisitos(requisitos: Sequence[Requisito]) -> list[tuple[str, Requisito]]:
    """El primer requisito de existencia y representación legal y el primero de experiencia, por página."""
    por_pagina = sorted(requisitos, key=lambda r: r.pagina)  # estable: dentro de la página, el orden de la API
    existencia = next(
        (
            r
            for r in por_pagina
            if "existencia" in _sin_tildes(r.texto_literal) and "representacion legal" in _sin_tildes(r.texto_literal)
        ),
        None,
    )
    if existencia is None:
        raise ComprobacionFallida("la licitación no tiene un requisito de existencia y representación legal")
    experiencia = next((r for r in por_pagina if r.categoria.value == "experiencia" and r.id != existencia.id), None)
    if experiencia is None:
        raise ComprobacionFallida("la licitación no tiene un requisito de la categoría experiencia")
    return [("existencia", existencia), ("experiencia", experiencia)]


def _esperar_resultados(
    contexto: Contexto, cliente: httpx.Client, ruta_postulacion: str, requisito_ids: Sequence[UUID]
) -> dict[UUID, ResultadoValoracion]:
    """Los resultados de esos requisitos cuando todos tienen estado."""
    limite = time.monotonic() + contexto.espera_s
    while True:
        encontrados: list[ResultadoValoracion] = []
        while True:
            respuesta = cliente.get(
                f"{ruta_postulacion}/resultados",
                params={"limite": LIMITE_PAGINA, "desplazamiento": len(encontrados)},
            )
            _exigir(respuesta, 200, "consultar los resultados")
            lote = ListaResultados.model_validate(respuesta.json())
            encontrados += lote.elementos
            if not lote.elementos or len(encontrados) >= lote.total:
                break
        por_requisito = {r.requisito_id: r for r in encontrados}
        if all(i in por_requisito and por_requisito[i].estado is not None for i in requisito_ids):
            return {i: por_requisito[i] for i in requisito_ids}
        if time.monotonic() >= limite:
            raise ComprobacionFallida("el análisis no terminó al agotarse la espera")
        time.sleep(contexto.intervalo_s)


def _postular(
    cliente: httpx.Client, licitacion_id: UUID, elegidos: Sequence[Requisito], documentos: Sequence[Documento]
) -> tuple[str, str]:
    """Abre la postulación de `SINT-A`, vincula los documentos a los requisitos elegidos y confirma.

    Si ya estaba enviada no cambia nada. Devuelve la ruta de la postulación y qué se hizo.
    """
    abierta = cliente.post(f"{RUTA}/postulaciones", json={"licitacion_id": str(licitacion_id)})
    _exigir(abierta, (200, 201), "abrir la postulación")
    postulacion = Postulacion.model_validate(abierta.json())
    ruta_postulacion = f"{RUTA}/postulaciones/{postulacion.id}"
    if postulacion.estado.value == "enviada":
        return ruta_postulacion, "la postulación ya estaba enviada"
    vinculadas = {r.requisito_id: r.evidencias for r in postulacion.requisitos}
    for requisito in elegidos:
        previas = vinculadas.get(requisito.id, [])
        pedidas = [*previas, *(d.id for d in documentos if d.id not in previas)]  # quitar no está disponible
        vinculo = cliente.put(
            f"{ruta_postulacion}/requisitos/{requisito.id}/evidencias",
            json={"documento_ids": [str(i) for i in pedidas]},
        )
        _exigir(vinculo, 200, "vincular los documentos")
    _exigir(cliente.post(f"{ruta_postulacion}/confirmar"), 202, "confirmar la postulación")
    return ruta_postulacion, "postulación confirmada ahora"


def _describir(nombre: str, requisito: Requisito, resultado: ResultadoValoracion) -> str:
    """Un requisito sin texto: categoría, página, estado, origen, si la cita se verificó, motivo y confianza."""
    confianza = "-" if resultado.confianza is None else f"{resultado.confianza:.2f}"
    origen = "-" if resultado.origen is None else resultado.origen.value
    estado = "-" if resultado.estado is None else resultado.estado.value
    return (
        f"{nombre} ({requisito.categoria.value}, p. {requisito.pagina}): {estado}, origen {origen}, "
        f"cita de la evidencia verificada: {'sí' if resultado.cita_evidencia is not None else 'no'}, "
        f"motivo {resultado.motivo or '-'}, confianza {confianza}"
    )


def rutina_valoracion(contexto: Contexto, fila: Fila) -> str:
    """S1-11b-valoracion: publica la licitación del pliego de S1-06, postula con `SINT-A` y espera la valoración.

    Elige el primer requisito de existencia y representación legal y el primero de experiencia, les vincula todos los
    documentos de la fila (los de S1-09a), confirma y espera sus resultados. No tiene valor esperado.
    Publicar confirma los requisitos pendientes del pliego en la base de datos local.
    """
    del_pliego = next((f for f in contexto.filas if f.id == FILA_DEL_PLIEGO), None)
    if del_pliego is None:
        raise ComprobacionFallida(f"la tabla no tiene la fila {FILA_DEL_PLIEGO}")
    admin = contexto.cliente("admin")
    adjunto = _adjuntar(contexto, _con_archivo(del_pliego, contexto.filas))
    _esperar_procesado(contexto, admin, adjunto)
    _esperar_ejecucion(contexto, admin, adjunto.ruta_licitacion)
    publicacion = _publicar(admin, adjunto.ruta_licitacion)

    cargados, _ = _cargar_repositorio(contexto, fila)
    empresa = contexto.cliente("SINT-A")
    documentos = _esperar_indexados(contexto, empresa, cargados)
    elegidos = _elegir_requisitos(_requisitos(empresa, adjunto.ruta_licitacion))
    licitacion_id = UUID(adjunto.ruta_licitacion.rsplit("/", 1)[1])
    ruta_postulacion, postulacion = _postular(empresa, licitacion_id, [r for _, r in elegidos], documentos)
    resultados = _esperar_resultados(contexto, empresa, ruta_postulacion, [r.id for _, r in elegidos])
    por_requisito = "; ".join(_describir(nombre, r, resultados[r.id]) for nombre, r in elegidos)
    return f"{por_requisito}. {len(documentos)} documentos vinculados; licitación {publicacion}; {postulacion}"


def _rutas_zip(celda: str) -> list[str]:
    """Las rutas de una celda «`a.zip` y `b.zip`» (sin las comillas de los extremos, que ya quitó `leer_filas`)."""
    return [r.strip("` ") for r in re.split(r"`\s+y\s+`", celda)]


def _expandido(contexto: Contexto, cliente: httpx.Client, ruta: str, zip_id: UUID) -> tuple[Documento, list[Documento]]:
    """El ZIP cuando termina su expansión, con los documentos que salieron de él."""
    limite = time.monotonic() + contexto.espera_s
    while True:
        documentos = _documentos(cliente, ruta)
        adjunto = next((d for d in documentos if d.id == zip_id), None)
        if adjunto is None:
            raise ComprobacionFallida("el ZIP ya no está")
        if adjunto.rechazados is not None:
            return adjunto, [d for d in documentos if d.origen_zip_id == zip_id]
        if adjunto.causa_fallo is not None:
            raise ComprobacionFallida(f"el ZIP quedó {adjunto.estado.value}: {adjunto.causa_fallo}")
        if time.monotonic() >= limite:
            raise ComprobacionFallida(f"el ZIP sigue {adjunto.estado.value} al agotarse la espera")
        time.sleep(contexto.intervalo_s)


def _resumen_zip(nombre: str, adjunto: Documento, hijos: Sequence[Documento]) -> str:
    """Valores agregados: cuántos documentos, rechazados por causa y si todos llevan su ruta interna en el nombre."""
    causas = Counter(r.causa.value for r in adjunto.rechazados or [])
    rechazos = ", ".join(f"{n} {causa}" for causa, n in sorted(causas.items())) or "ninguno"
    con_ruta = all(d.ruta_interna and d.nombre.endswith(d.ruta_interna) for d in hijos)
    anidados = sum(1 for d in hijos if ".zip/" in (d.ruta_interna or "").lower())
    return (
        f"{nombre}: {len(hijos)} documentos ({anidados} de ZIP anidados); rechazados: {rechazos}; "
        f"todos con su ruta interna: {'sí' if con_ruta else 'no'}"
    )


def rutina_zip(contexto: Contexto, fila: Fila) -> str:
    """S2-02-zip: adjunta los ZIP de la fila a su borrador y los carga en `SINT-A`, y espera a que se expandan.

    No compara con el esperado, que cambia con S2-03: informa de los recuentos de cada ZIP en los dos orígenes.
    """
    partes: list[str] = []
    for relativo in _rutas_zip(fila.archivo):
        de_la_ruta = replace(fila, archivo=relativo)
        nombre = contexto.archivo(relativo).name
        adjunto = _adjuntar(contexto, de_la_ruta)
        admin = contexto.cliente("admin")
        en_licitacion = _expandido(contexto, admin, adjunto.ruta_licitacion, adjunto.documento.id)
        (cargado,), _ = _cargar_repositorio(contexto, de_la_ruta)
        empresa = contexto.cliente("SINT-A")
        en_repositorio = _expandido(contexto, empresa, RUTA_REPOSITORIO, cargado.id)
        partes.append(
            f"{_resumen_zip(f'{nombre} (licitación)', *en_licitacion)}. "
            f"{_resumen_zip(f'{nombre} (repositorio)', *en_repositorio)}"
        )
    return ". ".join(partes)


def _esperar_leido(contexto: Contexto, cliente: httpx.Client, adjunto: Adjunto) -> Documento:
    """El documento cuando termina su `lectura`, sin esperar a las etapas que van detrás."""
    limite = time.monotonic() + contexto.espera_s
    while True:
        documento = next(
            (d for d in _documentos(cliente, adjunto.ruta_licitacion) if d.id == adjunto.documento.id), None
        )
        if documento is None:
            raise ComprobacionFallida("el documento ya no está en la licitación")
        if documento.paginas is not None:
            return documento
        if documento.causa_fallo is not None:
            raise ComprobacionFallida(f"el documento quedó {documento.estado.value}: {documento.causa_fallo}")
        if time.monotonic() >= limite:
            raise ComprobacionFallida(f"el documento sigue {documento.estado.value} al agotarse la espera")
        time.sleep(contexto.intervalo_s)


def _resumen_calidad(documento: Documento) -> str:
    """Valores agregados de un documento leído: mínima, mediana, páginas bajo el umbral y páginas sin calidad."""
    if documento.calidades is None or documento.paginas_lectura_deficiente is None:
        raise ComprobacionFallida(
            "la lectura guardada es anterior a la calidad: hace falta una base de datos nueva para volver a leerlo"
        )
    con_calidad = [c.calidad for c in documento.calidades if c.calidad is not None]
    paginas = f"{documento.paginas} páginas"
    if not con_calidad:
        return f"{paginas}; sin calidad en ninguna página"
    bajas = ", ".join(f"p. {n}" for n in documento.paginas_lectura_deficiente) or "ninguna"
    sin_calidad = len(documento.calidades) - len(con_calidad)
    return (
        f"{paginas}; calidad mínima {min(con_calidad):.3f}, mediana {statistics.median(con_calidad):.3f}; "
        f"bajo el umbral: {bajas}" + (f"; sin calidad: {sin_calidad}" if sin_calidad else "")
    )


def rutina_calidad(contexto: Contexto, fila: Fila) -> str:
    """S2-04c-calidad: adjunta el pliego y el otro archivo de la fila y, leídos, informa de su calidad por página.

    No tiene valor esperado. Un archivo que falla no quita los datos del otro, pero la fila queda en fallo. La excepción es
    el otro archivo cuando la licitación ya se publicó sin él (en una pasada completa la publica S1-11b): se dice en el
    resultado y la fila no falla.
    """
    referencia = PLIEGO_Y_OTRO.fullmatch(fila.archivo)
    if referencia is None:
        raise ComprobacionFallida("la columna «Archivo» de la fila no tiene la forma esperada")
    del_pliego = next((f for f in contexto.filas if f.id == referencia[1]), None)
    if del_pliego is None:
        raise ComprobacionFallida(f"la tabla no tiene la fila {referencia[1]}")
    partes: list[str] = []
    fallos = 0
    for relativo in (_con_archivo(del_pliego, contexto.filas).archivo, referencia[2]):
        try:
            adjunto = _adjuntar(contexto, replace(fila, archivo=relativo))
            detalle = _resumen_calidad(_esperar_leido(contexto, contexto.cliente("admin"), adjunto))
        except ComprobacionFallida as error:
            # Sin el pliego la fila no tiene nada que informar: eso sí es un fallo.
            if not (isinstance(error, ArchivoNoAdjuntable) and relativo == referencia[2]):
                fallos += 1
            detalle = str(error)
        partes.append(f"{Path(relativo).name}: {detalle}")
    informe_por_documento = ". ".join(partes)
    if fallos:
        raise ComprobacionFallida(informe_por_documento)
    return informe_por_documento


def _rutas_de_la_celda(celda: str) -> list[str]:
    """Las rutas de una celda «`a`, `b` y `c`»."""
    return [r.strip("` ") for r in re.split(r"`\s*(?:,|\by\b)\s*`", celda)]


def _todos_los_bloques(cliente: httpx.Client, ruta_documento: str) -> list[Bloque]:
    bloques: list[Bloque] = []
    while True:
        respuesta = cliente.get(
            f"{ruta_documento}/bloques", params={"limite": LIMITE_PAGINA, "desplazamiento": len(bloques)}
        )
        _exigir(respuesta, 200, "pedir los bloques")
        pagina = ListaBloques.model_validate(respuesta.json())
        bloques.extend(pagina.elementos)
        if len(bloques) >= pagina.total or not pagina.elementos:
            return bloques


def rutina_formatos(contexto: Contexto, fila: Fila) -> str:
    """S2-03-formatos: adjunta cada archivo de la fila y, leído, cuenta sus bloques por tipo y los sin localizador.

    Falla si algún bloque no tiene localizador o algún archivo no se puede leer; un archivo que falla no quita los datos
    de los demás. Los fragmentos y su localizador los comprueba a mano el ingeniero.
    """
    partes: list[str] = []
    fallos = 0
    for relativo in _rutas_de_la_celda(fila.archivo):
        try:
            adjunto = _adjuntar(contexto, replace(fila, archivo=relativo))
            admin = contexto.cliente("admin")
            _esperar_leido(contexto, admin, adjunto)
            bloques = _todos_los_bloques(admin, f"{adjunto.ruta_licitacion}/documentos/{adjunto.documento.id}")
            tipos = Counter(b.tipo.value for b in bloques)
            sin_localizador = sum(1 for b in bloques if not b.localizador.strip())
            fallos += 1 if sin_localizador or not bloques else 0
            recuento = ", ".join(f"{n} {tipo}" for tipo, n in sorted(tipos.items())) or "ninguno"
            detalle = f"bloques: {recuento}; sin localizador: {sin_localizador}"
        except ComprobacionFallida as error:
            fallos += 1
            detalle = str(error)
        partes.append(f"{Path(relativo).name}: {detalle}")
    informe_por_documento = ". ".join(partes)
    if fallos:
        raise ComprobacionFallida(informe_por_documento)
    return informe_por_documento


def _normalizar_ocr(texto: str) -> str:
    """Como el spike: sin etiquetas HTML ni `|` ni `*`, con los espacios juntos y sin mayúsculas."""
    texto = html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", texto)).replace("*", " ").replace("|", " ")
    return " ".join(unicodedata.normalize("NFC", texto).split()).casefold()


@dataclass(frozen=True)
class _Comprobacion:
    """Una fila de la tabla del spike S0-05, ampliada con los tipos `celda` e `identificador` (EBI-135)."""

    numero: int
    pagina: int
    tipo: str
    texto: str
    ancla: str

    @property
    def grupo(self) -> str:
        """Con qué recuento se informa. Un `identificador` sin «Junto a» es una comprobación de S0-05."""
        if self.tipo == "celda":
            return "de celda"
        return "de identificador" if self.tipo == "identificador" and self.ancla else "de S0-05"


def _comprobaciones_de(archivo: str) -> list[_Comprobacion]:
    """Las comprobaciones de la tabla sobre ese archivo."""
    encontradas = []
    for linea in COMPROBACIONES_OCR.read_text(encoding="utf-8").splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) == 6 and celdas[0].isdigit() and celdas[1] == archivo:
            ancla = celdas[5].strip("`").strip("—")
            encontradas.append(_Comprobacion(int(celdas[0]), int(celdas[2]), celdas[3], celdas[4].strip("`"), ancla))
    return encontradas


def _sin_acentos(texto: str) -> str:
    """Sin acentos ni diéresis; la eñe se queda."""
    descompuesto = unicodedata.normalize("NFD", texto)
    return unicodedata.normalize("NFC", descompuesto.replace("\u0301", "").replace("\u0308", ""))


def _cerca(texto: str, objetivo: str, ancla: str) -> bool:
    if not ancla:
        return objetivo in texto
    anclas = [m.start() for m in re.finditer(re.escape(ancla), texto)]
    return any(
        abs(a - m.start()) <= VENTANA_ASOCIACION for m in re.finditer(re.escape(objetivo), texto) for a in anclas
    )


def _acierta(comprobacion: _Comprobacion, bloques: Sequence[Bloque], plano: Callable[[str], str]) -> bool:
    """Si se cumple en los bloques de su página, comparando los textos tras `plano`."""
    de_pagina = [b for b in bloques if b.pagina == comprobacion.pagina]
    buscado, ancla = plano(comprobacion.texto), plano(comprobacion.ancla)
    if comprobacion.grupo == "de celda":  # el par, en la fila que contiene el ancla
        return any(
            ancla in plano(b.texto) and buscado in [plano(par) for par in (b.texto_extraccion or "").split(" | ")]
            for b in de_pagina
        )
    if comprobacion.grupo == "de identificador":
        return any(ancla in plano(b.texto) and buscado in plano(b.texto) for b in de_pagina)
    return _cerca(plano(" ".join(b.texto for b in de_pagina)), buscado, ancla)


def _resumen_aciertos(archivo: str, bloques: Sequence[Bloque]) -> str:
    """Los aciertos por grupo, con los números de las que fallan y de las que solo aciertan sin tildes."""
    comprobaciones = _comprobaciones_de(archivo)
    fallan: set[int] = set()
    solo_sin_tildes: list[str] = []
    for comprobacion in comprobaciones:
        if _acierta(comprobacion, bloques, _normalizar_ocr):
            continue
        if _acierta(comprobacion, bloques, lambda t: _sin_acentos(_normalizar_ocr(t))):
            solo_sin_tildes.append(str(comprobacion.numero))
        else:
            fallan.add(comprobacion.numero)
    partes: list[str] = []
    for grupo in ("de S0-05", "de celda", "de identificador"):
        propias = [c.numero for c in comprobaciones if c.grupo == grupo]
        if not propias and grupo != "de S0-05":
            continue
        malas = [str(n) for n in propias if n in fallan]
        partes.append(
            f"{'comprobaciones ' if grupo == 'de S0-05' else ''}{grupo}: {len(propias) - len(malas)} de "
            f"{len(propias)}; fallan: {', '.join(malas) or 'ninguna'}"
        )
    if solo_sin_tildes:
        partes.append(f"aciertan solo sin tildes: {', '.join(solo_sin_tildes)}")
    return "; ".join(partes)


def _ruta_de_ocr(celda: str) -> str:
    """La ruta de una celda «`ruta`, con el motor real…», o la celda entera si ya es solo la ruta."""
    hallada = re.match(r"`?([^`]+)", celda)
    return hallada[1] if hallada else celda


def rutina_ocr(contexto: Contexto, fila: Fila) -> str:
    """S2-04-ocr: adjunta el archivo y, leído, informa de la calidad por página, los tiempos y los aciertos de S0-05.

    Necesita un worker con el motor de OCR real (`make ocr`). Los tiempos y las páginas en paralelo son de toda la
    ejecución y no cuentan las páginas servidas desde la caché. Las comprobaciones de celda e identificador (EBI-135)
    se informan aparte. Si la licitación ya se publicó sin el archivo (en una pasada completa la publica S1-11b), se dice que no se
    pudo medir y la fila no falla.
    """
    relativo = _ruta_de_ocr(fila.archivo)
    try:
        adjunto = _adjuntar(contexto, replace(fila, archivo=relativo))
    except ArchivoNoAdjuntable as error:
        return f"{Path(relativo).name}: no se pudo medir: {error}; hay que lanzar la fila sola sobre una base de datos nueva"
    cliente = contexto.cliente("admin")
    documento = _esperar_leido(contexto, cliente, adjunto)
    if not documento.paginas_requieren_ocr:
        raise ComprobacionFallida("el archivo no tiene páginas sin texto")
    if documento.paginas_ocr is None or documento.calidades is None:
        raise ComprobacionFallida(
            "el documento se leyó sin motor de OCR: hace falta una base de datos nueva y el worker con `make ocr`"
        )
    ejecucion = _ultima_ejecucion(cliente, adjunto.ruta_licitacion)
    segundos = ejecucion.ocr_segundos_por_pagina
    tiempos = (
        "sin tiempos (todo salió de la caché)"
        if segundos is None
        else f"{segundos:.1f} s por página de OCR; {ejecucion.ocr_paginas_en_paralelo} en paralelo"
    )
    calidades = ", ".join(
        f"p. {c.pagina}: {'sin calidad' if c.calidad is None else f'{c.calidad:.3f}'}" for c in documento.calidades
    )
    bloques = _todos_los_bloques(cliente, f"{adjunto.ruta_licitacion}/documentos/{adjunto.documento.id}")
    return (
        f"{documento.paginas} páginas; OCR en {documento.paginas_ocr.hechas} de {documento.paginas_ocr.total}; "
        f"calidad por página: {calidades}; {tiempos}; {_resumen_aciertos(Path(relativo).name, bloques)}; "
        f"{adjunto.previo}"
    )


def _esperar_clasificado(contexto: Contexto, cliente: httpx.Client, adjunto: Adjunto) -> Documento:
    """El documento cuando ya tiene rol del sistema o se sabe que no lo tendrá, sin esperar a la extracción."""
    limite = time.monotonic() + contexto.espera_s
    while True:
        documento = next(
            (d for d in _documentos(cliente, adjunto.ruta_licitacion) if d.id == adjunto.documento.id), None
        )
        if documento is None:
            raise ComprobacionFallida("el documento ya no está en la licitación")
        clasificado = documento.rol is not None and documento.rol.sistema is not None
        if clasificado or documento.estado.value not in ("en_cola", "en_procesamiento"):
            return documento
        if time.monotonic() >= limite:
            raise ComprobacionFallida(f"el documento sigue {documento.estado.value} al agotarse la espera")
        time.sleep(contexto.intervalo_s)


def _clasificacion_de(documento: Documento) -> tuple[str | None, str | None]:
    """El rol y la versión que propuso el sistema."""
    rol = documento.rol.sistema if documento.rol is not None else None
    version = documento.version.sistema if documento.version is not None else None
    return (rol.value if rol else None, version.value if version else None)


def rutina_clasificacion(contexto: Contexto, fila: Fila) -> str:
    """S2-05-clasificacion: adjunta la carpeta del proceso y, clasificada, informa del rol y la versión de cada archivo.

    Falla si un archivo de los que nombra el valor esperado no queda como dice, o si algún archivo, lo nombre o no, no se
    puede adjuntar o queda sin rol (por ejemplo, con la licitación ya publicada: hay que ejecutar la fila sobre una base
    de datos nueva).
    """
    carpeta = CARPETA_DE_LA_CELDA.search(fila.archivo)
    if carpeta is None:
        raise ComprobacionFallida("la columna «Archivo» de la fila no tiene la forma esperada")
    esperados = {nombre: (rol, version) for nombre, rol, version in CLASIFICACION_DE_LA_CELDA.findall(fila.esperado)}
    archivos = contexto.carpeta(carpeta[1])
    adjuntos: dict[str, Adjunto | str] = {}
    for archivo in archivos:  # primero se adjuntan todos: el worker los clasifica mientras tanto
        try:
            adjuntos[archivo.name] = _adjuntar(contexto, replace(fila, archivo=f"{carpeta[1]}/{archivo.name}"))
        except ComprobacionFallida as error:
            adjuntos[archivo.name] = str(error)

    partes: list[str] = []
    obtenidos: dict[str, tuple[str | None, str | None]] = {}
    fallos = 0
    for nombre, adjunto in adjuntos.items():
        if isinstance(adjunto, str):
            fallos += 1
            partes.append(f"{nombre}: {adjunto}")
            continue
        try:
            documento = _esperar_clasificado(contexto, contexto.cliente("admin"), adjunto)
        except ComprobacionFallida as error:
            fallos += 1
            partes.append(f"{nombre}: {error}")
            continue
        rol, version = obtenidos[nombre] = _clasificacion_de(documento)
        if not rol:  # `sin_clasificar` o `error_lectura`, lo nombre o no la fila
            fallos += 1
        detalle = (
            f"{rol}, {version or 'sin versión'}"
            if rol
            else f"sin rol ({documento.estado.value}: {documento.causa_fallo or 'sin clasificación'})"
        )
        partes.append(f"{nombre}: {detalle}")

    mal = [
        nombre
        for nombre, (rol, version) in esperados.items()
        if nombre not in obtenidos or obtenidos[nombre][0] != rol or (version and obtenidos[nombre][1] != version)
    ]
    informe_por_archivo = f"{len(archivos)} archivos; {'; '.join(partes)}; como se esperaba: "
    informe_por_archivo += f"{len(esperados) - len(mal)} de {len(esperados)}"
    if fallos or mal or not esperados:
        raise ComprobacionFallida(informe_por_archivo + (f"; no coinciden: {', '.join(mal)}" if mal else ""))
    return informe_por_archivo


# Del `Id` de la fila a su rutina. Cada historia añade la suya; una fila sin rutina se salta.
RUTINAS: dict[str, Rutina] = {
    "S1-04-sha": rutina_sha,
    "S1-06-extraccion": rutina_extraccion,
    "S1-09a-repositorio": rutina_repositorio,
    "S1-11b-valoracion": rutina_valoracion,
    "S2-02-zip": rutina_zip,
    "S2-03-formatos": rutina_formatos,
    "S2-04c-calidad": rutina_calidad,
    "S2-04-ocr": rutina_ocr,
    "S2-05-clasificacion": rutina_clasificacion,
}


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
    """La fila con su ruta: «El mismo pliego de <Id>» y «Los documentos de <Id>» son el archivo de esa otra fila."""
    referencia = MISMO_ARCHIVO.fullmatch(fila.archivo) or DOCUMENTOS_DE.match(fila.archivo)
    if referencia is None:
        return fila
    otra = next((f for f in filas if f.id == referencia[1]), None)
    if otra is None:
        raise ComprobacionFallida(f"la tabla no tiene la fila {referencia[1]}")
    return replace(fila, archivo=_con_archivo(otra, filas).archivo)


def comprobar(filas: Sequence[Fila], contexto: Contexto, rutinas: Mapping[str, Rutina] = RUTINAS) -> list[Resultado]:
    """Ejecuta cada fila con su rutina. Un fallo de una fila no detiene a las demás."""
    contexto.filas = filas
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
