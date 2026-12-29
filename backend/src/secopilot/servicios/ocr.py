"""La fase de OCR de la etapa `lectura` (FR-05, S2-plan §4.5): las páginas sin texto de un PDF.

Cada página sale de la caché (propietario, huella, página y versión del motor) o se renderiza y se lee con el motor,
con el semáforo `OCR_CONCURRENCIA_MAX`. El avance y la caché se escriben página a página en transacciones cortas, así
que un reintento no repite las páginas hechas; los bloques los escribe `cerrar` con el token (ADR-008 §3.7).
"""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

from secopilot.dominio.bloques import TiemposOcr, TipoBloque
from secopilot.dominio.cuentas import OwnerId
from secopilot.dominio.trabajos import Trabajo
from secopilot.lectores import comun, ocr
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


def _bloques(pagina: ocr.PaginaOcr, numero: int, desde: int) -> list[BloqueLeido]:
    """Los bloques de la página, numerados desde `desde`: texto y una `fila_tabla` por fila.

    Van en el orden de lectura del motor; si no lo da para todos, de arriba abajo. Una tabla sin filas va como texto.
    """
    encontrados = [(b.orden, b.caja, b.texto, TipoBloque.texto) for b in pagina.bloques]
    for tabla in pagina.tablas:
        filas = ocr.filas_de_tabla(tabla.html)
        if filas:
            encontrados += [(tabla.orden, tabla.caja, fila, TipoBloque.fila_tabla) for fila in filas]
        else:
            encontrados.append((tabla.orden, tabla.caja, ocr.texto_de_tabla(tabla.html), TipoBloque.texto))
    utiles = [(orden, caja, " ".join(texto.split()), tipo) for orden, caja, texto, tipo in encontrados]
    utiles = [e for e in utiles if e[2]]
    if all(e[0] is not None for e in utiles):
        utiles.sort(key=lambda e: e[0] or 0)  # estable: las filas de una tabla conservan su orden
    else:
        utiles.sort(key=lambda e: (e[1].y0, e[1].x0))
    return [
        BloqueLeido(texto, tipo, f"p. {numero}", caja, posicion)
        for posicion, (_, caja, texto, tipo) in enumerate(utiles, start=desde)
    ]


def _de_la_cache(datos: dict[str, object] | None) -> ocr.PaginaOcr | None:
    if datos is None:
        return None
    try:
        return ocr.pagina_desde_json(datos)
    except ocr.OcrNoDisponible:  # una fila que ya no cumple los topes se vuelve a leer
        return None


def leer_paginas_sin_texto(
    contenedor: "Contenedor", trabajo: Trabajo, huella_sha256: str, original: bytes, lectura: Lectura
) -> tuple[Lectura, TiemposOcr | None]:
    """La lectura con los bloques de OCR en sus páginas sin texto, y los tiempos de las que leyó el motor.

    Sin motor, o sin páginas que lo requieran, devuelve la lectura tal cual. `EtapaFallida` si el motor no responde o
    el documento pasa de los topes.
    """
    motor = contenedor.motor_ocr
    pendientes = [u for u in lectura.unidades if u.requiere_ocr]
    if motor is None or not pendientes:
        return lectura, None
    documento_id, propietario = trabajo.unidad_id, OwnerId(trabajo.owner_id)
    contenedor.ocr.empezar(documento_id, len(pendientes), owner_id=propietario)
    previos = [b for u in lectura.unidades for b in u.bloques]
    total_bloques, total_texto = len(previos), sum(len(b.texto) for b in previos)
    leidas: dict[int, Unidad] = {}
    segundos, reconocidas, paralelo = 0.0, 0, 0
    for hechas, unidad in enumerate(pendientes, start=1):
        numero = unidad.numero
        pagina = _de_la_cache(contenedor.ocr.cache(huella_sha256, motor.version, numero, owner_id=propietario))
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
            bloques = [] if pagina is None else _bloques(pagina, numero, desde)
        except ocr.OcrNoDisponible:
            raise EtapaFallida(CAUSA_OCR_NO_DISPONIBLE) from None
        except LecturaFallida as fallo:
            raise EtapaFallida(fallo.causa) from None
        total_bloques += len(bloques)
        total_texto += sum(len(b.texto) for b in bloques)
        if total_bloques > comun.BLOQUES_MAX or total_texto > comun.TEXTO_TOTAL_MAX:
            raise EtapaFallida(ocr.CAUSA_ILEGIBLE)
        if nueva and pagina is not None:  # solo se guarda lo que ya se sabe convertir en bloques
            contenedor.ocr.guardar_cache(
                huella_sha256, motor.version, numero, ocr.pagina_a_json(pagina), owner_id=propietario
            )
        leidas[numero] = replace(unidad, bloques=[*unidad.bloques, *bloques])
        contenedor.ocr.avanzar(documento_id, hechas, owner_id=propietario)
    tiempos = TiemposOcr(segundos, reconocidas, paralelo) if reconocidas else None
    return Lectura([leidas.get(u.numero, u) for u in lectura.unidades]), tiempos
