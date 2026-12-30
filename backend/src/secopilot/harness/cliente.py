"""Cliente HTTP del harness sobre `secopilot.contrato` (EBI-114). Solo habla con la API; no conoce sus servicios."""

import hashlib
import mimetypes
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import httpx

from secopilot.contrato.documentos import Bloque, Documento, ListaBloques, ListaDocumentos, ResultadoSubida
from secopilot.contrato.ejecuciones import Ejecucion
from secopilot.contrato.licitaciones import FichasProceso, Licitacion
from secopilot.contrato.requisitos import ListaRequisitos, Requisito

RUTA = "/api/v1"
LIMITE_PAGINA = 200


class ErrorHarness(Exception):
    """La API no respondió lo esperado o el flujo no llegó a su fin. El mensaje no lleva texto de documentos."""


def _exigir(respuesta: httpx.Response, esperados: tuple[int, ...], paso: str) -> None:
    if respuesta.status_code not in esperados:
        raise ErrorHarness(f"{paso}: la API respondió {respuesta.status_code}")


@contextmanager
def _segun_contrato(paso: str) -> Iterator[None]:
    """Una respuesta que no cumple el contrato es `ErrorHarness`; el error original copiaría texto de los documentos."""
    try:
        yield
    except (ValueError, KeyError, TypeError):  # `ValidationError` y `JSONDecodeError` son `ValueError`
        raise ErrorHarness(f"{paso}: la respuesta de la API no cumple el contrato") from None


class ClienteApi:
    """Las operaciones de la API que usa el harness, con `httpx.Client` ya configurado (base, CSRF)."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _paginado(self, ruta: str, params: dict[str, Any], paso: str) -> list[Any]:
        """Todos los elementos (JSON) de un listado paginado con `limite` y `desplazamiento`."""
        elementos: list[Any] = []
        while True:
            respuesta = self._http.get(
                ruta, params={**params, "limite": LIMITE_PAGINA, "desplazamiento": len(elementos)}
            )
            _exigir(respuesta, (200,), paso)
            with _segun_contrato(paso):
                lote = respuesta.json()
                elementos += lote["elementos"]
                if not lote["elementos"] or len(elementos) >= lote["total"]:
                    return elementos

    def iniciar_sesion(self, usuario: str, clave: str) -> None:
        _exigir(self._http.post(f"{RUTA}/sesion", json={"usuario": usuario, "clave": clave}), (200,), "iniciar sesión")

    def url_de_la_ficha(self, codigo: str) -> str:
        respuesta = self._http.get(f"{RUTA}/secop/procesos", params={"codigo": codigo})
        _exigir(respuesta, (200,), "consultar el proceso")
        with _segun_contrato("consultar el proceso"):
            fichas = FichasProceso.model_validate(respuesta.json()).fichas
        if not fichas:
            raise ErrorHarness("SECOP II no devolvió fichas del proceso")
        return fichas[0].url

    def crear_licitacion(self, codigo: str, url_proceso: str) -> Licitacion:
        """Crea el borrador del proceso; si ya existe devuelve el que hay (una licitación por código)."""
        respuesta = self._http.post(f"{RUTA}/licitaciones", json={"codigo": codigo, "url_proceso": url_proceso})
        _exigir(respuesta, (200, 201), "crear el borrador")
        with _segun_contrato("crear el borrador"):
            return Licitacion.model_validate(respuesta.json())

    def licitacion(self, licitacion_id: UUID) -> Licitacion:
        respuesta = self._http.get(f"{RUTA}/licitaciones/{licitacion_id}")
        _exigir(respuesta, (200,), "consultar la licitación")
        with _segun_contrato("consultar la licitación"):
            return Licitacion.model_validate(respuesta.json())

    def documentos(self, licitacion_id: UUID) -> list[Documento]:
        respuesta = self._http.get(f"{RUTA}/licitaciones/{licitacion_id}/documentos")
        _exigir(respuesta, (200,), "listar los documentos")
        with _segun_contrato("listar los documentos"):
            return ListaDocumentos.model_validate(respuesta.json()).elementos

    def adjuntar(self, licitacion_id: UUID, nombre: str, contenido: bytes) -> Documento:
        """Adjunta el archivo, con el tipo MIME que dice su nombre. Si la licitación ya lo tenía (huella igual), usa ese documento: el flujo es idempotente."""
        tipo = mimetypes.guess_type(nombre)[0] or "application/octet-stream"
        subida = self._http.post(
            f"{RUTA}/licitaciones/{licitacion_id}/documentos",
            files=[("archivos", (nombre, contenido, tipo))],
        )
        _exigir(subida, (201,), "adjuntar el archivo")
        with _segun_contrato("adjuntar el archivo"):
            resultado = ResultadoSubida.model_validate(subida.json())
        if resultado.guardados:
            return resultado.guardados[0]
        causas = [r.causa.value for r in resultado.rechazados]
        if causas != ["duplicado"]:
            raise ErrorHarness(f"el pliego se rechazó: {', '.join(causas)}")
        huella = hashlib.sha256(contenido).hexdigest()
        existente = next((d for d in self.documentos(licitacion_id) if d.huella_sha256 == huella), None)
        if existente is None:
            raise ErrorHarness("la API dice duplicado, pero el listado no tiene esa huella")
        return existente

    def ejecucion(self, licitacion_id: UUID, ejecucion_id: UUID) -> Ejecucion:
        respuesta = self._http.get(f"{RUTA}/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}")
        _exigir(respuesta, (200,), "consultar la ejecución")
        with _segun_contrato("consultar la ejecución"):
            return Ejecucion.model_validate(respuesta.json())

    def requisitos(self, licitacion_id: UUID, documento_id: UUID | None = None) -> list[Requisito]:
        """Los requisitos de un documento o, sin `documento_id`, de toda la licitación (también los que no cuentan)."""
        crudos = self._paginado(
            f"{RUTA}/licitaciones/{licitacion_id}/requisitos",
            {} if documento_id is None else {"documento_id": str(documento_id)},
            "listar los requisitos",
        )
        with _segun_contrato("listar los requisitos"):
            return ListaRequisitos.model_validate({"elementos": crudos, "total": len(crudos)}).elementos

    def bloques(self, licitacion_id: UUID, documento_id: UUID) -> list[Bloque]:
        crudos = self._paginado(
            f"{RUTA}/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques", {}, "listar los bloques"
        )
        with _segun_contrato("listar los bloques"):
            return ListaBloques.model_validate({"elementos": crudos, "total": len(crudos)}).elementos

    def orden_de_bloques(self, licitacion_id: UUID, documento_id: UUID) -> dict[UUID, int]:
        """La posición en su página de cada bloque del documento, por `bloque_id`."""
        return {b.id: b.orden for b in self.bloques(licitacion_id, documento_id)}
