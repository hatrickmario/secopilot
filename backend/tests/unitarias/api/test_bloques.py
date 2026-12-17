"""Ruta de bloques: perfiles, 404, filtro por página y paginación (change `leer-pdf`)."""

import io
import warnings
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint

CSRF = {"X-Requested-With": "secopilot-web"}
EMPRESA = "00000000-0000-4000-8000-0000000000aa"


def _cliente(contenedor: Contenedor, usuario: str | None) -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    if usuario is not None:
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": "SINT-clave"}).status_code == 200
    return cliente


def _montar(estado: EstadoLicitacion = EstadoLicitacion.publicada) -> tuple[Contenedor, UUID, UUID]:
    contenedor = Contenedor.en_memoria(etapas={"lectura"})
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    contenedor.crear_cuenta("empresa", "SINT-clave", "empresa", EMPRESA)
    ficha = FichaSecop("SINT-B", None, None, None, None, None, None, None, "https://x/SINT-B")
    licitacion = Licitacion(
        uuid4(), "SINT-B", EstadoLicitacion.borrador, ficha, datetime(2026, 12, 16, tzinfo=UTC), None
    )
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    resultado = adjuntar(
        contenedor,
        licitacion.id,
        [ArchivoSubido("SINT-a.pdf", io.BytesIO(pliego_sint(3)))],
        owner_id=OWNER_ADMINISTRACION,
    )
    drenar(contenedor)
    if estado is EstadoLicitacion.publicada:  # una publicada ya no admite documentos
        assert contenedor.licitaciones.publicar(
            licitacion.id, owner_id=OWNER_ADMINISTRACION, publicada_en=licitacion.creada_en
        )
    return contenedor, licitacion.id, resultado.guardados[0].documento.id


def _ruta(licitacion_id: UUID, documento_id: UUID | str) -> str:
    return f"/api/v1/licitaciones/{licitacion_id}/documentos/{documento_id}/bloques"


def test_administracion_y_empresa_leen_los_bloques_de_una_licitacion_publicada() -> None:
    contenedor, licitacion_id, documento_id = _montar()

    for usuario in ("admin", "empresa"):
        respuesta = _cliente(contenedor, usuario).get(_ruta(licitacion_id, documento_id))
        assert respuesta.status_code == 200
        cuerpo = respuesta.json()
        assert cuerpo["total"] == len(cuerpo["elementos"]) == 6
        primero = cuerpo["elementos"][0]
        assert set(primero) == {"id", "documento_id", "pagina", "orden", "tipo", "texto", "caja"}
        assert len(primero["caja"]) == 4


def test_una_empresa_recibe_404_si_la_licitacion_es_un_borrador() -> None:
    contenedor, licitacion_id, documento_id = _montar(EstadoLicitacion.borrador)

    assert _cliente(contenedor, "admin").get(_ruta(licitacion_id, documento_id)).status_code == 200
    respuesta = _cliente(contenedor, "empresa").get(_ruta(licitacion_id, documento_id))

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/documento-no-encontrado")


def test_sin_sesion_es_401() -> None:
    contenedor, licitacion_id, documento_id = _montar()

    assert _cliente(contenedor, None).get(_ruta(licitacion_id, documento_id)).status_code == 401


def test_el_filtro_por_pagina_y_la_paginacion_cuentan_el_total_filtrado() -> None:
    contenedor, licitacion_id, documento_id = _montar()
    cliente = _cliente(contenedor, "admin")

    segunda = cliente.get(_ruta(licitacion_id, documento_id), params={"pagina": 2}).json()
    assert {b["pagina"] for b in segunda["elementos"]} == {2}
    assert segunda["total"] == 2

    trozo = cliente.get(_ruta(licitacion_id, documento_id), params={"limite": 2, "desplazamiento": 3}).json()
    assert [(b["pagina"], b["orden"]) for b in trozo["elementos"]] == [(2, 1), (3, 0)]
    assert trozo["total"] == 6
    assert cliente.get(_ruta(licitacion_id, documento_id), params={"pagina": 9}).json() == {"elementos": [], "total": 0}


def test_los_parametros_fuera_de_rango_son_422() -> None:
    contenedor, licitacion_id, documento_id = _montar()
    cliente = _cliente(contenedor, "admin")

    for params in ({"pagina": 0}, {"limite": 0}, {"limite": 201}, {"desplazamiento": -1}):
        assert cliente.get(_ruta(licitacion_id, documento_id), params=params).status_code == 422


def test_un_documento_inexistente_o_de_otra_licitacion_es_404() -> None:
    contenedor, licitacion_id, documento_id = _montar()
    cliente = _cliente(contenedor, "admin")

    assert cliente.get(_ruta(licitacion_id, uuid4())).status_code == 404
    assert cliente.get(_ruta(uuid4(), documento_id)).status_code == 404
