"""Contar los registros de un ZIP antes de abrirlo, para `lectores/comun.py` y `servicios/zip.py`.

`zipfile` carga el directorio central entero al abrir, así que un tope de entradas se comprueba antes de eso.
"""

import struct
import zipfile
from typing import BinaryIO

# Posiciones, en lo que da `zipfile._EndRecData`, del tamaño del directorio central y del registro que lo cierra.
_TAMANO_DIRECTORIO = 5
_POSICION_FINAL = 9


def contar_registros(contenido: BinaryIO, tope: int) -> int:
    """Cuántos registros tiene el directorio central, contando como mucho `tope + 1` y sin cargarlo entero.

    El registro final (y el de ZIP64) los localiza el propio `zipfile`, para que no puedan discrepar de lo que abrirá.
    `BadZipFile` si no hay un directorio válido: solo da 0 si está vacío. Deja movida la posición de `contenido`.
    """
    final = zipfile._EndRecData(contenido)  # type: ignore[attr-defined]
    if final is None:
        raise zipfile.BadZipFile("sin registro final")
    tamano = final[_TAMANO_DIRECTORIO]
    inicio = final[_POSICION_FINAL] - tamano
    if inicio < 0:
        raise zipfile.BadZipFile("el directorio central empieza antes que el archivo")
    leidos = registros = 0
    while leidos < tamano and registros <= tope:
        contenido.seek(inicio + leidos)
        cabecera = contenido.read(46)
        if len(cabecera) < 46 or not cabecera.startswith(b"PK\x01\x02"):
            raise zipfile.BadZipFile("directorio central incoherente")
        nombre, extra, comentario = struct.unpack_from("<3H", cabecera, 28)
        leidos += 46 + nombre + extra + comentario
        registros += 1
    return registros
