"""Fuente de SECOP II: la API SODA de datos.gov.co (S0-07, `docs/spikes/secop-ficha.md`).

`ClienteSecop` devuelve las filas tal como las da la fuente para una consulta «la URL del proceso contiene el código»;
decidir cuáles son del código y leer sus datos es de `dominio.licitaciones`. Dos formas: la real (`httpx`) y el
reproductor de las grabaciones de `tests/grabaciones/secop/`, que es la que usan las pruebas.
"""

import json
from pathlib import Path
from typing import Any, Protocol

import httpx

from secopilot.dominio.licitaciones import codigo_valido

URL_SODA = "https://www.datos.gov.co/resource/p6dx-8zbt.json"
TIMEOUT_S = 30.0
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

    Las claves no se registran en ningún log ni en las trazas. `transporte` solo lo usan las pruebas.
    """

    def __init__(
        self,
        clave_id: str | None = None,
        clave_secreto: str | None = None,
        *,
        timeout_s: float = TIMEOUT_S,
        transporte: httpx.BaseTransport | None = None,
    ) -> None:
        autenticacion = httpx.BasicAuth(clave_id, clave_secreto) if clave_id and clave_secreto else None
        self._cliente = httpx.Client(
            auth=autenticacion,
            timeout=timeout_s,
            transport=transporte,
            headers={"Accept": "application/json", "User-Agent": "secopilot"},
        )

    def buscar(self, codigo: str) -> list[dict[str, Any]]:
        if not codigo_valido(codigo):  # nunca llega a la consulta: evita inyectar SoQL
            return []
        try:
            respuesta = self._cliente.get(
                URL_SODA,
                params={"$where": f"urlproceso.url like '%{codigo}%'", "$limit": str(LIMITE_FILAS)},
            )
            respuesta.raise_for_status()
            cuerpo = respuesta.json()
        except (httpx.HTTPError, ValueError) as error:
            # Solo el tipo: el mensaje podría incluir la URL de la petición.
            raise FuenteNoDisponible(f"SECOP II no respondió ({type(error).__name__})") from None
        if not isinstance(cuerpo, list) or not all(isinstance(fila, dict) for fila in cuerpo):
            raise FuenteNoDisponible("SECOP II devolvió una respuesta que no es una lista de filas")
        return cuerpo


class ClienteSecopReproductor:
    """`ClienteSecop` que lee `<directorio>/<codigo>.json`, la respuesta de la fuente tal cual.

    Un código sin archivo se comporta como «sin filas».
    """

    def __init__(self, directorio: Path) -> None:
        self._directorio = directorio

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
