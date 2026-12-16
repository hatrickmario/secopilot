"""Aceptación del repositorio de documentos de la empresa (EBI-94, change `repositorio-empresa`).

Caja negra sobre la interfaz pública de `design.md`: se carga por `POST /api/v1/repositorio/documentos`, se drena la cola
con un contenedor de `etapas={"lectura"}` y se comprueba con el listado (`Documento`: `estado`, `paginas`,
`paginas_requieren_ocr`); no hay ruta de bloques del repositorio en S1.

Fábricas que escribe el dev en `tests.fabricas.pdf` (respuesta 6 del design):
- `certificado_existencia_sint_a()`: 1 página, con `OBJETO_SOCIAL_SINT_A`.
- `certificado_experiencia_sint_a()`: 3 páginas, la 2 solo imagen, con el contrato `SINT-C-001`.
"""

import importlib
from collections.abc import Callable
from typing import Any

import pytest

RUTA = "/api/v1/repositorio/documentos"


def _fabrica(nombre: str) -> bytes:
    try:
        modulo = importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")
    if not hasattr(modulo, nombre):
        pytest.fail(f"`tests.fabricas.pdf` debe definir `{nombre}` (repositorio-empresa, respuesta 6)")
    contenido: bytes = getattr(modulo, nombre)()
    return contenido


def _existencia() -> bytes:
    return _fabrica("certificado_existencia_sint_a")


def _experiencia() -> bytes:
    return _fabrica("certificado_experiencia_sint_a")


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria que solo ejecuta la etapa `lectura`, con las cuentas sintéticas."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura"})
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _cargar(cliente: Any, *archivos: tuple[str, bytes]) -> list[dict[str, Any]]:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(RUTA, files=partes)
    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    guardados: list[dict[str, Any]] = cuerpo["guardados"]
    return guardados


def _drenar(contenedor: Any) -> None:
    try:
        worker = importlib.import_module("secopilot.trabajos.worker")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.trabajos.worker`: {error}")
    worker.drenar(contenedor)


def _listado(cliente: Any) -> dict[str, dict[str, Any]]:
    respuesta = cliente.get(RUTA)
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["total"] == len(cuerpo["elementos"])
    return {str(e["id"]): e for e in cuerpo["elementos"]}


@pytest.mark.fr("FR-03")
@pytest.mark.scenario("repositorio-empresa:certificados-cargados-y-leidos")
def test_certificados_cargados_y_leidos(cliente_sint_a: Any, contenedor: Any) -> None:
    guardados = _cargar(
        cliente_sint_a, ("SINT-existencia.pdf", _existencia()), ("SINT-experiencia.pdf", _experiencia())
    )
    assert len(guardados) == 2
    _drenar(contenedor)
    listado = _listado(cliente_sint_a)
    assert set(listado) == {str(g["id"]) for g in guardados}
    for documento in listado.values():
        assert documento["estado"] == "procesado", f"{documento['nombre']} quedó {documento['estado']}"
        assert documento["paginas"] >= 1, "la lectura no registró páginas"
    por_nombre = {d["nombre"]: d for d in listado.values()}
    assert por_nombre["SINT-existencia.pdf"]["paginas"] == 1
    assert por_nombre["SINT-experiencia.pdf"]["paginas"] == 3


@pytest.mark.fr("FR-03")
@pytest.mark.scenario("repositorio-empresa:certificados-cargados-y-leidos")
def test_contenido_propio_se_descarga_igual(cliente_sint_a: Any) -> None:
    contenido = _existencia()
    (guardado,) = _cargar(cliente_sint_a, ("SINT-existencia.pdf", contenido))
    original = cliente_sint_a.get(f"{RUTA}/{guardado['id']}/contenido")
    assert original.status_code == 200
    assert original.content == contenido


@pytest.mark.fr("FR-03")
@pytest.mark.scenario("repositorio-empresa:pagina-sin-texto-del-certificado")
def test_pagina_sin_texto_del_certificado(cliente_sint_a: Any, contenedor: Any) -> None:
    (guardado,) = _cargar(cliente_sint_a, ("SINT-experiencia.pdf", _experiencia()))
    _drenar(contenedor)
    documento = _listado(cliente_sint_a)[str(guardado["id"])]
    assert documento["estado"] == "procesado"
    assert documento["paginas"] == 3
    assert documento["paginas_requieren_ocr"] == [2]


@pytest.mark.fr("FR-03")
@pytest.mark.scenario("repositorio-empresa:pagina-sin-texto-del-certificado")
def test_certificado_de_existencia_no_requiere_ocr(cliente_sint_a: Any, contenedor: Any) -> None:
    (guardado,) = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))
    _drenar(contenedor)
    documento = _listado(cliente_sint_a)[str(guardado["id"])]
    assert documento["estado"] == "procesado"
    assert documento["paginas_requieren_ocr"] == []


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("repositorio-empresa:carga-en-segundo-plano")
def test_carga_en_segundo_plano(cliente_sint_a: Any, contenedor: Any) -> None:
    (guardado,) = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))
    assert guardado["estado"] == "en_cola"
    assert _listado(cliente_sint_a)[str(guardado["id"])]["estado"] == "en_cola"
    _drenar(contenedor)
    assert _listado(cliente_sint_a)[str(guardado["id"])]["estado"] == "procesado"


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("repositorio-empresa:carga-en-segundo-plano")
def test_duplicado_por_huella_en_el_repositorio(cliente_sint_a: Any) -> None:
    contenido = _existencia()
    _cargar(cliente_sint_a, ("SINT-existencia.pdf", contenido))
    segunda = cliente_sint_a.post(RUTA, files=[("archivos", ("SINT-existencia.pdf", contenido, "application/pdf"))])
    assert segunda.status_code == 201
    assert segunda.json()["guardados"] == []
    assert {r["causa"] for r in segunda.json()["rechazados"]} == {"duplicado"}
    assert len(_listado(cliente_sint_a)) == 1


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("repositorio-empresa:otra-empresa")
def test_otra_empresa_no_ve_ni_descarga(cliente_sint_a: Any, cliente_sint_b: Any) -> None:
    (guardado,) = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))
    assert str(guardado["id"]) in _listado(cliente_sint_a)
    assert str(guardado["id"]) not in _listado(cliente_sint_b)
    ajeno = cliente_sint_b.get(f"{RUTA}/{guardado['id']}/contenido")
    assert ajeno.status_code == 404
    assert ajeno.json()["type"].endswith("/documento-no-encontrado")


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("repositorio-empresa:otra-empresa")
def test_mismo_pdf_en_dos_repositorios_no_es_duplicado(cliente_sint_a: Any, cliente_sint_b: Any) -> None:
    contenido = _existencia()
    _cargar(cliente_sint_a, ("SINT-existencia.pdf", contenido))
    (de_b,) = _cargar(cliente_sint_b, ("SINT-existencia.pdf", contenido))
    assert set(_listado(cliente_sint_b)) == {str(de_b["id"])}


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("repositorio-empresa:administracion")
def test_administracion_no_lista_el_repositorio(cliente_admin: Any) -> None:
    respuesta = cliente_admin.get(RUTA)
    assert respuesta.status_code == 403
    assert respuesta.json()["type"].endswith("/perfil-no-autorizado")


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("repositorio-empresa:administracion")
def test_administracion_no_carga_ni_descarga(cliente_admin: Any, cliente_sint_a: Any) -> None:
    (guardado,) = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))
    carga = cliente_admin.post(RUTA, files=[("archivos", ("SINT-x.pdf", _existencia(), "application/pdf"))])
    descarga = cliente_admin.get(f"{RUTA}/{guardado['id']}/contenido")
    for respuesta in (carga, descarga):
        assert respuesta.status_code == 403
        assert respuesta.json()["type"].endswith("/perfil-no-autorizado")


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("repositorio-empresa:administracion")
def test_repositorio_sin_sesion_da_401(nuevo_cliente: Callable[[], Any]) -> None:
    assert nuevo_cliente().get(RUTA).status_code == 401
