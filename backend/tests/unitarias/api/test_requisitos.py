"""Ruta de requisitos: perfiles, 404, filtro por documento y paginación (change `extraer-requisitos`)."""

import io
import warnings
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.dominio.licitaciones import EstadoLicitacion, FichaSecop, Licitacion
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado
from secopilot.servicios.contenedor import Contenedor
from secopilot.servicios.documentos import ArchivoSubido, adjuntar
from secopilot.trabajos.worker import drenar
from tests.fabricas.pdf import pliego_sint
from tests.rutas import RAIZ

CSRF = {"X-Requested-With": "secopilot-web"}
EMPRESA = "00000000-0000-4000-8000-0000000000aa"
LINEAS = ("SINT El proponente debe aportar el RUT.", "SINT El proponente debe aportar la oferta.")


def _cliente(contenedor: Contenedor, usuario: str | None) -> Any:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", r"The opentelemetry\._logs module is deprecated", DeprecationWarning)
        from fastapi.testclient import TestClient

        from secopilot.api.app import crear_app
    cliente = TestClient(crear_app(contenedor), headers=dict(CSRF))
    if usuario is not None:
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": "SINT-clave"}).status_code == 200
    return cliente


def _salida(linea: str) -> dict[str, Any]:
    propuesta = {"texto_literal": linea, "pagina": 1, "tipo": "documento_obligatorio", "categoria": "documental"}
    return {"requisitos": [propuesta]}


def _montar(estado: EstadoLicitacion = EstadoLicitacion.publicada) -> tuple[Contenedor, UUID, list[UUID]]:
    """Una licitación con dos documentos de una página y un requisito cada uno, el de `LINEAS` en su orden."""
    modelo = ClienteValidado(
        ClienteSimulado([_salida(x) for x in LINEAS]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
    )
    contenedor = Contenedor.en_memoria(etapas={"lectura", "extraccion"}, cliente_modelo=modelo)
    contenedor.crear_cuenta("admin", "SINT-clave", "administracion")
    contenedor.crear_cuenta("empresa", "SINT-clave", "empresa", EMPRESA)
    ficha = FichaSecop("SINT-R", None, None, None, None, None, None, None, "https://x/SINT-R")
    licitacion = Licitacion(
        uuid4(), "SINT-R", EstadoLicitacion.borrador, ficha, datetime(2026, 12, 16, tzinfo=UTC), None
    )
    contenedor.licitaciones.crear(licitacion, owner_id=OWNER_ADMINISTRACION)
    documentos = []
    for n, linea in enumerate(LINEAS):
        archivo = ArchivoSubido(f"SINT-{n}.pdf", io.BytesIO(pliego_sint(1, linea)))
        guardado = adjuntar(contenedor, licitacion.id, [archivo], owner_id=OWNER_ADMINISTRACION).guardados[0]
        documentos.append(guardado.documento.id)
        drenar(contenedor)
    if estado is EstadoLicitacion.publicada:  # una publicada ya no admite documentos
        assert contenedor.licitaciones.publicar(
            licitacion.id, owner_id=OWNER_ADMINISTRACION, publicada_en=licitacion.creada_en
        )
    return contenedor, licitacion.id, documentos


def _ruta(licitacion_id: UUID) -> str:
    return f"/api/v1/licitaciones/{licitacion_id}/requisitos"


def test_en_una_publicada_la_empresa_solo_recibe_los_requisitos_validados() -> None:
    contenedor, licitacion_id, _ = _montar()  # sin la etapa `validacion`: ninguno está validado

    for usuario, visibles in (("admin", set(LINEAS)), ("empresa", set())):
        respuesta = _cliente(contenedor, usuario).get(_ruta(licitacion_id))
        assert respuesta.status_code == 200
        assert {r["texto_literal"] for r in respuesta.json()["elementos"]} == visibles


def test_una_empresa_recibe_404_si_la_licitacion_es_un_borrador() -> None:
    contenedor, licitacion_id, _ = _montar(EstadoLicitacion.borrador)

    assert _cliente(contenedor, "admin").get(_ruta(licitacion_id)).json()["total"] == 2
    respuesta = _cliente(contenedor, "empresa").get(_ruta(licitacion_id))

    assert respuesta.status_code == 404
    assert respuesta.json()["type"].endswith("/licitacion-no-encontrada")


def test_sin_sesion_es_401() -> None:
    contenedor, licitacion_id, _ = _montar()

    assert _cliente(contenedor, None).get(_ruta(licitacion_id)).status_code == 401


def test_el_filtro_por_documento_y_la_paginacion_cuentan_el_total_filtrado() -> None:
    contenedor, licitacion_id, documentos = _montar()
    cliente = _cliente(contenedor, "admin")

    for documento_id, linea in zip(documentos, LINEAS, strict=True):
        filtrados = cliente.get(_ruta(licitacion_id), params={"documento_id": str(documento_id)}).json()
        assert ([r["texto_literal"] for r in filtrados["elementos"]], filtrados["total"]) == ([linea], 1)

    trozos = [
        cliente.get(_ruta(licitacion_id), params={"limite": 1, "desplazamiento": desde}).json() for desde in (0, 1, 2)
    ]
    assert [len(t["elementos"]) for t in trozos] == [1, 1, 0]
    assert {t["elementos"][0]["texto_literal"] for t in trozos[:2]} == set(LINEAS)
    assert [t["total"] for t in trozos] == [2, 2, 2]


def test_el_detalle_da_404_de_licitacion_o_de_requisito_segun_lo_que_falte() -> None:
    contenedor, licitacion_id, _ = _montar(EstadoLicitacion.borrador)
    admin, empresa = _cliente(contenedor, "admin"), _cliente(contenedor, "empresa")
    requisito_id = admin.get(_ruta(licitacion_id)).json()["elementos"][0]["id"]

    assert admin.get(f"{_ruta(licitacion_id)}/{requisito_id}").json()["id"] == requisito_id
    for cliente, ruta, problema in (
        (empresa, f"{_ruta(licitacion_id)}/{requisito_id}", "licitacion-no-encontrada"),
        (admin, f"{_ruta(uuid4())}/{requisito_id}", "licitacion-no-encontrada"),
        (admin, f"{_ruta(licitacion_id)}/{uuid4()}", "requisito-no-encontrado"),
    ):
        respuesta = cliente.get(ruta)
        assert (respuesta.status_code, respuesta.json()["type"].rsplit("/", 1)[-1]) == (404, problema)
