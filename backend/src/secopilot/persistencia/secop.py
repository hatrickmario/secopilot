"""Fuente de SECOP II: la API SODA de datos.gov.co (S0-07, `docs/spikes/secop-ficha.md`).

`ClienteSecop` devuelve las filas tal como las da la fuente para una consulta «la URL del proceso contiene el código»;
decidir cuáles son del código y leer sus datos es de `dominio.licitaciones`. Dos formas: la real (`httpx`) y el
reproductor de las grabaciones de `tests/grabaciones/secop/`, que es la que usan las pruebas.
"""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import httpx

from secopilot.dominio.licitaciones import codigo_valido

URL_SODA = "https://www.datos.gov.co/resource/p6dx-8zbt.json"
PLAZO_TOTAL_S = 30.0  # de la consulta entera: conectar, esperar la respuesta y leer el cuerpo
CONEXION_MAXIMA_S = 10.0  # para abrir la conexión; esperar la respuesta puede llevar el plazo entero
LIMITE_FILAS = 50


class FuenteNoDisponible(Exception):
    """La fuente no respondió, tardó más del timeout o devolvió algo que no es una lista de filas."""


class ClienteSecop(Protocol):
    """Consulta de la fuente de SECOP II."""

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        """Las filas cuya `urlproceso.url` contiene el código (puede ser más de una, o ninguna).

        Lanza `FuenteNoDisponible` si la fuente no responde.
        """
        ...


class ClienteSecopReal:
    """`ClienteSecop` contra datos.gov.co. Con las dos claves, se autentica con HTTP Basic (límite de peticiones mayor).

    Cada consulta tiene un plazo TOTAL de `plazo_s` (30 s) y no solo un timeout por fase: el cuerpo se lee a trozos y,
    si el reloj pasa del plazo, la consulta es `FuenteNoDisponible`. La fuente puede tardar casi todo el plazo en
    empezar a responder (29,4 s el 16-dic, EBI-137), así que esperar la respuesta o un trozo del cuerpo puede llevar
    el plazo entero; abrir la conexión, como mucho `CONEXION_MAXIMA_S`. Cuánto tarda en rendirse:
    - sin conexión, como mucho `CONEXION_MAXIMA_S` (10 s);
    - si conecta y no responde, el plazo (30 s) más lo que tardó en conectar;
    - si el cuerpo se queda a medias, como mucho el doble del plazo (60 s): el último trozo puede esperar un plazo.
    Las claves no se registran en ningún log ni en las trazas.
    `transporte` y `reloj` solo los usan las pruebas.
    """

    def __init__(
        self,
        clave_id: str | None = None,
        clave_secreto: str | None = None,
        *,
        plazo_s: float = PLAZO_TOTAL_S,
        transporte: httpx.BaseTransport | None = None,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        autenticacion = httpx.BasicAuth(clave_id, clave_secreto) if clave_id and clave_secreto else None
        self.plazo_s = plazo_s
        self._reloj = reloj
        self._cliente = httpx.Client(
            auth=autenticacion,
            timeout=httpx.Timeout(plazo_s, connect=min(plazo_s, CONEXION_MAXIMA_S)),
            transport=transporte,
            headers={"Accept": "application/json", "User-Agent": "secopilot"},
        )

    def close(self) -> None:
        """Cierra las conexiones del cliente HTTP (al apagar la aplicación)."""
        self._cliente.close()

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        if not codigo_valido(codigo):  # nunca llega a la consulta: evita inyectar SoQL
            return []
        limite = self._reloj() + self.plazo_s
        try:
            with self._cliente.stream(
                "GET",
                URL_SODA,
                # `$order` fija el orden de las filas entre consultas: las fichas salen siempre en el mismo orden.
                params={"$where": f"urlproceso.url like '%{codigo}%'", "$order": ":id", "$limit": str(LIMITE_FILAS)},
            ) as respuesta:
                respuesta.raise_for_status()
                trozos: list[bytes] = []
                for trozo in respuesta.iter_bytes():
                    trozos.append(trozo)
                    self._comprobar_plazo(limite)
                self._comprobar_plazo(limite)
            cuerpo = json.loads(b"".join(trozos))
        except (httpx.HTTPError, ValueError) as error:
            # Solo el tipo: el mensaje podría incluir la URL de la petición.
            raise FuenteNoDisponible(f"SECOP II no respondió ({type(error).__name__})") from None
        if not isinstance(cuerpo, list) or not all(isinstance(fila, dict) for fila in cuerpo):
            raise FuenteNoDisponible("SECOP II devolvió una respuesta que no es una lista de filas")
        return cuerpo

    def _comprobar_plazo(self, limite: float) -> None:
        if self._reloj() > limite:
            raise FuenteNoDisponible(f"SECOP II no respondió en el plazo total de {self.plazo_s:g} s")


class ClienteSecopReproductor:
    """`ClienteSecop` que lee `<directorio>/<codigo>.json`, la respuesta de la fuente tal cual.

    Un código sin archivo se comporta como «sin filas».
    """

    def __init__(self, directorio: Path) -> None:
        self._directorio = directorio

    def close(self) -> None:
        """No tiene nada que cerrar."""

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        if not codigo_valido(codigo):  # el código forma parte de un nombre de archivo
            return []
        archivo = self._directorio / f"{codigo}.json"
        if not archivo.is_file():
            return []
        try:
            cuerpo = json.loads(archivo.read_text(encoding="utf-8"))
        except ValueError:
            raise FuenteNoDisponible(f"la grabación {archivo.name} no es JSON") from None
        if not isinstance(cuerpo, list):
            raise FuenteNoDisponible(f"la grabación {archivo.name} no es una lista de filas")
        return [fila for fila in cuerpo if isinstance(fila, dict)]
