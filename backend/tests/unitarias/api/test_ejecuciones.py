"""Ruta del registro de una ejecución y `ultima_ejecucion_id` (change `registro-ejecuciones`)."""

import warnings
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.dominio.trabajos import Ambito
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.ejecuciones import ultima_ejecucion_id
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import registrar_etapa
from secopilot.trabajos.worker import drenar

CSRF = {"X-Requested-With": "secopilot-web"}
EMPRESA = "00000000-0000-4000-8000-00000000000a"
CODIGO = "CO1.NTC.10633812"


def _cliente(contenedor: Contenedor, usuario: str) -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": "SINT-clave"}).status_code == 200
    return cliente


def _contenedor() -> Contenedor:
    contenedor = Contenedor.en_memoria(etapas={"extraccion"})
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    contenedor.crear_cuenta("SINT-A", "SINT-clave", "empresa", empresa_id=EMPRESA)
    registrar_etapa(contenedor.etapas, "extraccion", lambda contexto, trabajo: None)
    return contenedor


def _licitacion_con_ejecucion(contenedor: Contenedor, publicar: bool = False) -> tuple[UUID, UUID]:
    licitacion_id = uuid4()
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER_ADMINISTRACION,
        ambito=Ambito.licitacion,
        ambito_id=licitacion_id,
        etapa="extraccion",
        unidad_id=uuid4(),
    )
    drenar(contenedor)
    ejecucion_id = ultima_ejecucion_id(contenedor, licitacion_id)
    assert ejecucion_id is not None
    return licitacion_id, ejecucion_id


def test_la_ejecucion_se_lee_por_su_licitacion() -> None:
    contenedor = _contenedor()
    licitacion_id, ejecucion_id = _licitacion_con_ejecucion(contenedor)

    respuesta = _cliente(contenedor, "admin").get(f"/api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["id"] == str(ejecucion_id)
    assert cuerpo["etapas"] == [
        {
            "etapa": "extraccion",
            "elementos": 1,
            "duracion_s": cuerpo["etapas"][0]["duracion_s"],
            "reintentos": 0,
            "fallidos": 0,
            "por_estado": None,
        }
    ]
    assert (cuerpo["modelos"], cuerpo["coste_usd"]) == ([], 0.0)
    assert set(cuerpo["parametros"]) == {"hash_umbrales", "hash_precios", "umbrales"}
    assert cuerpo["parametros"]["umbrales"]["intentos_max"] == contenedor.umbrales.intentos_max
    assert cuerpo["fin"] is not None
    assert cuerpo["inicio"].endswith(("Z", "+00:00"))


def test_una_ejecucion_que_no_es_de_la_licitacion_da_404() -> None:
    contenedor = _contenedor()
    _, ejecucion_id = _licitacion_con_ejecucion(contenedor)

    respuesta = _cliente(contenedor, "admin").get(f"/api/v1/licitaciones/{uuid4()}/ejecuciones/{ejecucion_id}")

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/ejecucion-no-encontrada")


def test_una_empresa_no_lee_ejecuciones() -> None:
    contenedor = _contenedor()
    licitacion_id, ejecucion_id = _licitacion_con_ejecucion(contenedor)

    respuesta = _cliente(contenedor, "SINT-A").get(f"/api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}")

    assert respuesta.status_code == 403


def test_sin_sesion_la_ejecucion_da_401() -> None:
    contenedor = _contenedor()
    licitacion_id, ejecucion_id = _licitacion_con_ejecucion(contenedor)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app

    respuesta = TestClient(crear_app(contenedor)).get(
        f"/api/v1/licitaciones/{licitacion_id}/ejecuciones/{ejecucion_id}"
    )

    assert respuesta.status_code == 401


def test_ultima_ejecucion_id_solo_la_ve_administracion() -> None:
    contenedor = _contenedor()
    ficha = FichaSecop(CODIGO, None, None, None, None, None, None, None, "https://x")
    licitacion_id = uuid4()
    ahora = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    contenedor.licitaciones.crear(
        Licitacion(licitacion_id, CODIGO, EstadoLicitacion.publicada, ficha, ahora, ahora),
        owner_id=OWNER_ADMINISTRACION,
    )
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=OWNER_ADMINISTRACION,
        ambito=Ambito.licitacion,
        ambito_id=licitacion_id,
        etapa="extraccion",
        unidad_id=uuid4(),
    )
    esperado = str(ultima_ejecucion_id(contenedor, licitacion_id))

    de_admin = _cliente(contenedor, "admin").get(f"/api/v1/licitaciones/{licitacion_id}").json()
    de_empresa = _cliente(contenedor, "SINT-A").get(f"/api/v1/licitaciones/{licitacion_id}").json()

    assert de_admin["ultima_ejecucion_id"] == esperado
    assert de_empresa["ultima_ejecucion_id"] is None
