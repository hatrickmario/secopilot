"""Rutas de avance: perfil, ETag, 304 y 404 (ADR-008 §3.5 y §3.9)."""

import inspect
import warnings
from typing import Any
from uuid import UUID

import pytest

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.trabajos import Ambito, TipoPropietario
from secopilot.servicios.avance import AmbitoNoEncontrado, obtener_avance, obtener_avance_de
from secopilot.servicios.contenedor import Contenedor
from secopilot.trabajos import cola
from secopilot.trabajos.etapas import registrar_etapa
from secopilot.trabajos.worker import drenar

CSRF = {"X-Requested-With": "secopilot-web"}
EMPRESA_A = "00000000-0000-4000-8000-00000000000a"
EMPRESA_B = "00000000-0000-4000-8000-00000000000b"
LICITACION = UUID("00000000-0000-4000-8000-0000000000c1")
POSTULACION = UUID("00000000-0000-4000-8000-0000000000c2")
DOC = UUID("00000000-0000-4000-8000-0000000000d1")


def _cliente(contenedor: Contenedor, usuario: str, clave: str) -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
    return cliente


def _contenedor() -> Contenedor:
    contenedor = Contenedor.en_memoria(etapas={"lectura", "valoracion"})
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    contenedor.crear_cuenta("SINT-A", "SINT-clave", "empresa", empresa_id=EMPRESA_A)
    contenedor.crear_cuenta("SINT-B", "SINT-clave", "empresa", empresa_id=EMPRESA_B)
    registrar_etapa(contenedor.etapas, "lectura", lambda contexto, trabajo: None)
    registrar_etapa(contenedor.etapas, "valoracion", lambda contexto, trabajo: None)
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=UUID("00000000-0000-4000-8000-000000000000"),
        ambito=Ambito.licitacion,
        ambito_id=LICITACION,
        etapa="lectura",
        unidad_id=DOC,
    )
    cola.encolar(
        contenedor,
        tipo_propietario="empresa",
        owner_id=UUID(EMPRESA_A),
        ambito=Ambito.postulacion,
        ambito_id=POSTULACION,
        etapa="valoracion",
        unidad_id=DOC,
    )
    return contenedor


def test_la_licitacion_devuelve_su_avance_con_etag() -> None:
    cliente = _cliente(_contenedor(), "admin", "SINT-clave")

    respuesta = cliente.get(f"/api/v1/licitaciones/{LICITACION}/avance")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["etapa_en_curso"] == "lectura"
    assert cuerpo["etapas"][0]["total"] == 1
    assert cuerpo["documentos"] == [{"documento_id": str(DOC), "estado": "en_cola", "causa": None}]
    assert respuesta.headers["ETag"].startswith('"')


def test_if_none_match_igual_devuelve_304_y_cambia_si_el_avance_cambia() -> None:
    contenedor = _contenedor()
    cliente = _cliente(contenedor, "admin", "SINT-clave")
    ruta = f"/api/v1/licitaciones/{LICITACION}/avance"
    etag = cliente.get(ruta).headers["ETag"]

    repetida = cliente.get(ruta, headers={"If-None-Match": etag})
    assert repetida.status_code == 304
    assert repetida.content == b""
    assert repetida.headers["ETag"] == etag

    drenar(contenedor)
    cambiada = cliente.get(ruta, headers={"If-None-Match": etag})
    assert cambiada.status_code == 200
    assert cambiada.headers["ETag"] != etag


def test_un_validador_debil_o_comodin_tambien_coincide() -> None:
    contenedor = _contenedor()
    etag = obtener_avance(contenedor, Ambito.licitacion, LICITACION, si_no_coincide=None).etag

    assert obtener_avance(contenedor, Ambito.licitacion, LICITACION, si_no_coincide=f"W/{etag}").no_modificado
    assert obtener_avance(contenedor, Ambito.licitacion, LICITACION, si_no_coincide='"x", *').no_modificado
    assert not obtener_avance(contenedor, Ambito.licitacion, LICITACION, si_no_coincide='"x"').no_modificado


def test_un_ambito_sin_trabajos_es_404_con_problema() -> None:
    cliente = _cliente(_contenedor(), "admin", "SINT-clave")

    respuesta = cliente.get("/api/v1/licitaciones/00000000-0000-4000-8000-0000000000ff/avance")

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/ambito-no-encontrado")


def test_el_servicio_lanza_si_el_ambito_no_existe() -> None:
    try:
        obtener_avance(Contenedor.en_memoria(), Ambito.licitacion, LICITACION, si_no_coincide=None)
    except AmbitoNoEncontrado:
        return
    raise AssertionError("debía lanzar AmbitoNoEncontrado")


def test_la_postulacion_es_de_su_empresa_y_otra_no_la_ve() -> None:
    contenedor = _contenedor()
    ruta = f"/api/v1/postulaciones/{POSTULACION}/avance"

    propia = _cliente(contenedor, "SINT-A", "SINT-clave").get(ruta)
    ajena = _cliente(contenedor, "SINT-B", "SINT-clave").get(ruta)

    assert propia.status_code == 200
    assert propia.json()["documentos"] == []
    assert ajena.status_code == 404


def test_cada_ruta_exige_su_perfil() -> None:
    contenedor = _contenedor()
    admin = _cliente(contenedor, "admin", "SINT-clave")
    empresa = _cliente(contenedor, "SINT-A", "SINT-clave")

    assert admin.get(f"/api/v1/postulaciones/{POSTULACION}/avance").status_code == 403
    assert empresa.get(f"/api/v1/licitaciones/{LICITACION}/avance").status_code == 403


def _avance_de(contenedor: Contenedor, tipo: TipoPropietario, owner: OwnerId) -> Any:
    return obtener_avance_de(
        contenedor, Ambito.licitacion, LICITACION, tipo_propietario=tipo, owner_id=owner, si_no_coincide=None
    )


def test_el_servicio_con_propietario_exige_tipo_y_owner_de_palabra_clave() -> None:
    parametros = inspect.signature(obtener_avance_de).parameters

    for nombre in ("tipo_propietario", "owner_id", "si_no_coincide"):
        assert parametros[nombre].kind is inspect.Parameter.KEYWORD_ONLY
        assert parametros[nombre].default is inspect.Parameter.empty


def test_el_servicio_con_propietario_solo_cuenta_lo_suyo() -> None:
    contenedor = _contenedor()  # la licitación es de la administración

    assert _avance_de(contenedor, TipoPropietario.administracion, OWNER_ADMINISTRACION).avance is not None
    for tipo, owner in (
        (TipoPropietario.administracion, OwnerId(UUID(EMPRESA_A))),  # otro propietario
        (TipoPropietario.empresa, OWNER_ADMINISTRACION),  # mismo `owner_id`, otro tipo
    ):
        with pytest.raises(AmbitoNoEncontrado):
            _avance_de(contenedor, tipo, owner)


def test_la_licitacion_de_otro_propietario_es_404_para_la_administracion() -> None:
    contenedor = _contenedor()
    ajena = UUID("00000000-0000-4000-8000-0000000000c9")
    cola.encolar(
        contenedor,
        tipo_propietario="empresa",
        owner_id=UUID(EMPRESA_B),
        ambito=Ambito.licitacion,
        ambito_id=ajena,
        etapa="lectura",
        unidad_id=DOC,
    )
    cliente = _cliente(contenedor, "admin", "SINT-clave")

    assert cliente.get(f"/api/v1/licitaciones/{ajena}/avance").status_code == 404


def test_la_postulacion_con_el_mismo_owner_pero_otro_tipo_es_404() -> None:
    contenedor = _contenedor()
    otra = UUID("00000000-0000-4000-8000-0000000000c8")
    cola.encolar(
        contenedor,
        tipo_propietario="administracion",
        owner_id=UUID(EMPRESA_A),
        ambito=Ambito.postulacion,
        ambito_id=otra,
        etapa="valoracion",
        unidad_id=DOC,
    )

    respuesta = _cliente(contenedor, "SINT-A", "SINT-clave").get(f"/api/v1/postulaciones/{otra}/avance")

    assert respuesta.status_code == 404
