"""La fase de OCR de la etapa `lectura` (FR-05, S2-plan §4.5): las páginas sin texto de un PDF.

Cada página sale de la caché (propietario, huella, página y versión del motor) o se renderiza y se lee con el motor,
con el semáforo `OCR_CONCURRENCIA_MAX`. El avance y la caché se escriben página a página en transacciones cortas, así
que un reintento no repite las páginas hechas; los bloques los escribe `cerrar` con el token (ADR-008 §3.7).
"""

import hashlib
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from secopilot.dominio.bloques import TiemposOcr, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Trabajo
from secopilot.lectores import comun, ocr, tablas
from secopilot.lectores.comun import BloqueLeido, Lectura, LecturaFallida, Unidad
from secopilot.servicios.etapas import EtapaFallida

if TYPE_CHECKING:  # el contenedor importa este módulo
    from secopilot.servicios.contenedor import Contenedor

CAUSA_OCR_NO_DISPONIBLE = "lectura:ocr_no_disponible"


class ControlOcr:
    """El semáforo de OCR del proceso, compartido por sus hilos, y cuántas páginas hay dentro."""

    def __init__(self, maximo: int) -> None:
        self._semaforo = threading.Semaphore(maximo)
        self._cerrojo = threading.Lock()
        self._dentro = 0

    @contextmanager
    def turno(self) -> Iterator[int]:
        """Espera un hueco; da cuántas páginas quedan en OCR a la vez, contando esta."""
        with self._semaforo:
            with self._cerrojo:
                self._dentro += 1
                en_paralelo = self._dentro
            try:
                yield en_paralelo
            finally:
                with self._cerrojo:
                    self._dentro -= 1


@dataclass(frozen=True)
class _DePagina:
    """Lo que sale de una página del motor."""

    bloques: list[BloqueLeido]
    tabla_sin_estructura: bool = False
    encabezado_final: tuple[str, ...] | None = None


def _sin_estructura(html: str, celdas: list[list[tablas.Celda]] | None) -> list[str]:
    """Las líneas de una tabla que no se reconoce: una por fila o, sin celdas, su texto sin etiquetas."""
    if celdas is None:
        return [ocr.texto_de_tabla(html)]
    return [tablas.SEPARADOR_CELDAS.join(c.texto for c in fila) for fila in celdas if any(c.texto for c in fila)]


def _bloques(pagina: ocr.PaginaOcr, numero: int, desde: int, encabezado_previo: tuple[str, ...] | None) -> _DePagina:
    """Los bloques de la página, numerados desde `desde`: el texto y los de cada tabla (`lectores.tablas`).

    Van en el orden de lectura del motor; si no lo da para todos, de arriba abajo. La primera tabla puede heredar
    `encabezado_previo`. Una tabla sin estructura va como texto y deja la página marcada.
    """
    encontrados: list[tuple[int | None, comun.Caja, str | ocr.TablaOcr]] = [
        (b.orden, b.caja, texto) for b in pagina.bloques if (texto := " ".join(b.texto.split()))
    ]
    encontrados += [(t.orden, t.caja, t) for t in pagina.tablas]
    if all(e[0] is not None for e in encontrados):
        encontrados.sort(key=lambda e: e[0] or 0)  # estable
    else:
        encontrados.sort(key=lambda e: (e[1].y0, e[1].x0))
    bloques: list[BloqueLeido] = []
    sin_estructura, previo, final, numero_de_tabla = False, encabezado_previo, None, 0

    def anadir(texto: str, tipo: TipoBloque, caja: comun.Caja, sitio: str = "", extraccion: str | None = None) -> None:
        localizador = f"p. {numero}, {sitio}" if sitio else f"p. {numero}"
        bloques.append(BloqueLeido(texto, tipo, localizador, caja, desde + len(bloques), texto_extraccion=extraccion))

    for _, caja, contenido in encontrados:
        if isinstance(contenido, str):
            anadir(contenido, TipoBloque.texto, caja)
            continue
        celdas = tablas.tabla_desde_html(contenido.html)
        normalizada = None if celdas is None else tablas.normalizar_tabla(celdas, encabezado_previo=previo)
        if normalizada is None:
            lineas = [linea for linea in _sin_estructura(contenido.html, celdas) if linea]
            for linea in lineas:
                anadir(linea, TipoBloque.texto, caja)
            if lineas:
                sin_estructura, previo, final, numero_de_tabla = True, None, None, numero_de_tabla + 1
            continue
        if not normalizada.filas and not normalizada.lineas_encabezado:
            continue  # una tabla sin texto
        numero_de_tabla += 1
        for b in tablas.bloques_de_tabla(normalizada, numero_de_tabla):
            anadir(b.texto, b.tipo, caja, b.sitio, b.texto_extraccion)
        previo, final = None, tablas.encabezado_para_seguir(normalizada)
    return _DePagina(bloques, sin_estructura, final)


def _version_de_relectura(version_motor: str, trabajo: Trabajo) -> str:
    """La «versión» de caché de lo que lee la relectura de un documento; 64 caracteres, como admite la columna."""
    clave = f"{version_motor}|{trabajo.unidad_id}|{trabajo.revision_unidad}"
    return hashlib.sha256(clave.encode()).hexdigest()


def _de_la_cache(datos: dict[str, object] | None) -> ocr.PaginaOcr | None:
    if datos is None:
        return None
    try:
        return ocr.pagina_desde_json(datos)
    except ocr.OcrNoDisponible:  # una fila que ya no cumple los topes se vuelve a leer
        return None


def leer_paginas_sin_texto(
    contenedor: "Contenedor",
    trabajo: Trabajo,
    huella_sha256: str,
    original: bytes,
    lectura: Lectura,
) -> tuple[Lectura, TiemposOcr | None]:
    """La lectura con los bloques de OCR en sus páginas sin texto, y los tiempos de las que leyó el motor.

    Sin motor, o sin páginas que lo requieran, devuelve la lectura tal cual. `EtapaFallida` si el motor no responde o
    el documento pasa de los topes.

    Una relectura (revisión 2 o más) no se fía de la caché: pide cada página al motor y la sustituye. Lo que ya leyó
    esa misma revisión sí se reutiliza, para que un reintento no repita páginas.
    """
    motor = contenedor.motor_ocr
    pendientes = [u for u in lectura.unidades if u.requiere_ocr]
    if motor is None or not pendientes:
        return lectura, None
    documento_id, propietario = trabajo.unidad_id, OwnerId(trabajo.owner_id)
    # Con qué versión se guarda en la caché; la primera es la que se consulta.
    versiones = [motor.version]
    if trabajo.revision_unidad > 1:
        versiones.insert(0, _version_de_relectura(motor.version, trabajo))
    contenedor.ocr.empezar(documento_id, len(pendientes), owner_id=propietario)
    previos = [b for u in lectura.unidades for b in u.bloques]
    total_bloques = len(previos)
    total_texto = sum(len(b.texto) + len(b.texto_extraccion or "") for b in previos)
    leidas: dict[int, Unidad] = {}
    por_numero = {u.numero: u for u in lectura.unidades}
    segundos, reconocidas, paralelo = 0.0, 0, 0
    for hechas, unidad in enumerate(pendientes, start=1):
        numero = unidad.numero
        pagina = _de_la_cache(contenedor.ocr.cache(huella_sha256, versiones[0], numero, owner_id=propietario))
        nueva = False
        try:
            if pagina is None:
                imagen = ocr.renderizar(original, numero)
                if imagen is not None:  # demasiado grande o rota: se queda sin leer, con calidad 0
                    with contenedor.control_ocr.turno() as en_paralelo:
                        inicio = time.perf_counter()
                        pagina = motor.reconocer(ocr.EntradaOcr(imagen, numero, original))
                        segundos += time.perf_counter() - inicio
                    reconocidas, paralelo, nueva = reconocidas + 1, max(paralelo, en_paralelo), True
            desde = max((b.orden + 1 for b in unidad.bloques), default=0)
            anterior = leidas.get(numero - 1) or por_numero.get(numero - 1)
            previo = None if anterior is None else anterior.encabezado_final
            leida = _DePagina([]) if pagina is None else _bloques(pagina, numero, desde, previo)
        except ocr.OcrNoDisponible:
            raise EtapaFallida(CAUSA_OCR_NO_DISPONIBLE) from None
        except LecturaFallida as fallo:
            raise EtapaFallida(fallo.causa) from None
        total_bloques += len(leida.bloques)
        total_texto += sum(len(b.texto) + len(b.texto_extraccion or "") for b in leida.bloques)
        if total_bloques > comun.BLOQUES_MAX or total_texto > comun.TEXTO_TOTAL_MAX:
            raise EtapaFallida(ocr.CAUSA_ILEGIBLE)
        if nueva and pagina is not None:  # solo se guarda lo que ya se sabe convertir en bloques
            for version in versiones:
                contenedor.ocr.guardar_cache(
                    huella_sha256, version, numero, ocr.pagina_a_json(pagina), owner_id=propietario
                )
        leidas[numero] = replace(
            unidad,
            bloques=[*unidad.bloques, *leida.bloques],
            tabla_sin_estructura=leida.tabla_sin_estructura,
            encabezado_final=leida.encabezado_final,
        )
        contenedor.ocr.avanzar(documento_id, hechas, owner_id=propietario)
    tiempos = TiemposOcr(segundos, reconocidas, paralelo) if reconocidas else None
    return Lectura([leidas.get(u.numero, u) for u in lectura.unidades]), tiempos
