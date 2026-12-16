"""Rutas de documentos: orden de las comprobaciones, límites de la petición y 404 (change `adjuntar-pdf`)."""

import asyncio
import warnings
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.trabajos import Ambito, Etapa
from secopilot.servicios.contenedor import Contenedor
from tests.fabricas.pdf import pliego_sint

CSRF = {"X-Requested-With": "secopilot-web"}
MB = 1024 * 1024


def _contenedor(**umbrales: int) -> Contenedor:
    contenedor = Contenedor.en_memoria()
    contenedor.umbrales = contenedor.umbrales.model_copy(update=umbrales)
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    return contenedor


def _cliente(contenedor: Contenedor, *, sesion: bool = True) -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    if sesion:
        assert cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": "SINT-clave"}).status_code == 200
    return cliente


def _licitacion(contenedor: Contenedor, **cambios: Any) -> UUID:
    ficha = FichaSecop("SINT-001", None, None, None, None, None, None, None, "https://x/SINT-001")
    base = Licitacion(uuid4(), "SINT-001", EstadoLicitacion.borrador, ficha, datetime(2026, 12, 15, tzinfo=UTC), None)
    licitacion = replace(base, **cambios)
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    return licitacion.id


def _ruta(licitacion_id: UUID, *resto: str) -> str:
    return "/".join([f"/api/v1/licitaciones/{licitacion_id}/documentos", *resto])


def _archivo(contenido: bytes = b"", nombre: str = "SINT-a.pdf") -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("archivos", (nombre, contenido or pliego_sint(), "application/pdf"))]


def test_un_anonimo_recibe_401_aunque_la_peticion_pase_del_limite() -> None:
    contenedor = _contenedor(subida_max_peticion_mb=1)
    licitacion_id = _licitacion(contenedor)

    anonimo = _cliente(contenedor, sesion=False).post(_ruta(licitacion_id), content=b"x" * (2 * MB))
    administracion = _cliente(contenedor).post(_ruta(licitacion_id), content=b"x" * (2 * MB))

    assert anonimo.status_code == 401
    assert administracion.status_code == 413


def test_el_limite_tambien_se_aplica_mientras_llega_el_cuerpo_sin_content_length() -> None:
    contenedor = _contenedor(subida_max_peticion_mb=1)
    licitacion_id = _licitacion(contenedor)

    def trozos() -> Iterator[bytes]:
        for _ in range(4):
            yield b"x" * (MB // 2)

    respuesta = _cliente(contenedor).post(
        _ruta(licitacion_id), content=trozos(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )

    assert respuesta.status_code == 413
    assert respuesta.json()["type"] == "https://secopilot.local/problemas/peticion-demasiado-grande"


def test_sin_archivos_es_una_peticion_invalida() -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor)

    respuesta = _cliente(contenedor).post(_ruta(licitacion_id), data={"otro": "x"})

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert respuesta.json()["type"] == "https://secopilot.local/problemas/validacion"


def test_una_licitacion_que_no_existe_da_404_en_las_tres_rutas() -> None:
    cliente = _cliente(_contenedor())
    desconocida = uuid4()

    assert cliente.post(_ruta(desconocida), files=_archivo()).status_code == 404
    assert cliente.get(_ruta(desconocida)).status_code == 404
    assert cliente.get(_ruta(desconocida, str(uuid4()), "contenido")).status_code == 404


def test_un_documento_de_otra_licitacion_o_inexistente_da_404() -> None:
    contenedor = _contenedor()
    una = _licitacion(contenedor)
    otra = _licitacion(contenedor, codigo="SINT-002", ficha=FichaSecop("SINT-002", *(None,) * 7, "https://x/2"))
    cliente = _cliente(contenedor)
    documento_id = cliente.post(_ruta(una), files=_archivo()).json()["guardados"][0]["id"]

    assert cliente.get(_ruta(una, documento_id, "contenido")).status_code == 200
    assert cliente.get(_ruta(otra, documento_id, "contenido")).status_code == 404
    assert cliente.get(_ruta(una, str(uuid4()), "contenido")).status_code == 404


def test_el_original_se_descarga_con_cabeceras_seguras() -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor)
    cliente = _cliente(contenedor)
    contenido = pliego_sint(texto="SINT descarga")
    documento_id = cliente.post(_ruta(licitacion_id), files=_archivo(contenido, "ñandú SINT.pdf")).json()["guardados"][
        0
    ]["id"]

    respuesta = cliente.get(_ruta(licitacion_id, documento_id, "contenido"))

    assert respuesta.content == contenido
    assert respuesta.headers["content-length"] == str(len(contenido))
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["content-disposition"] == "attachment; filename*=UTF-8''%C3%B1and%C3%BA%20SINT.pdf"


def test_adjuntar_deja_un_trabajo_de_lectura_pendiente_y_abre_la_ejecucion() -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor, version_extraccion=3)
    cliente = _cliente(contenedor)

    documento_id = UUID(cliente.post(_ruta(licitacion_id), files=_archivo()).json()["guardados"][0]["id"])

    (trabajo,) = contenedor.trabajos.listar_ambito_global(Ambito.licitacion, licitacion_id)
    assert (trabajo.etapa, trabajo.unidad_id, trabajo.version_ambito) == (Etapa.lectura, documento_id, 3)
    assert trabajo.owner_id == OWNER_ADMINISTRACION
    ejecucion = contenedor.ejecuciones.ultima(
        Ambito.licitacion, licitacion_id, tipo_propietario=trabajo.tipo_propietario, owner_id=OWNER_ADMINISTRACION
    )
    assert ejecucion is not None
    assert ejecucion.version_ambito == 3


def test_adjuntar_no_ejecuta_la_e_s_sincrona_en_el_bucle_de_eventos(monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _contenedor()
    licitacion_id = _licitacion(contenedor)
    cliente = _cliente(contenedor)
    from secopilot.servicios.documentos import adjuntar as original

    en_el_bucle: list[bool] = []

    def espiar(*args: Any, **kwargs: Any) -> Any:
        try:
            asyncio.get_running_loop()
            en_el_bucle.append(True)
        except RuntimeError:
            en_el_bucle.append(False)
        return original(*args, **kwargs)

    monkeypatch.setattr("secopilot.api.documentos.adjuntar", espiar)

    respuesta = cliente.post(_ruta(licitacion_id), files=_archivo())

    assert respuesta.status_code == 201
    assert en_el_bucle == [False]
