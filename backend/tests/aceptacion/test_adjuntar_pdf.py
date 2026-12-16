"""Aceptación de adjuntar un PDF al borrador (EBI-44, change `adjuntar-pdf`).

Caja negra sobre la interfaz pública de `design.md`. La fábrica `tests.fabricas.pdf.pliego_sint` la escribe el dev; hasta
entonces las pruebas que la usan fallan. El límite de tamaño se reduce inyectando `Umbrales` en el `Contenedor`.
"""

import hashlib
import importlib
from collections.abc import Callable
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
LIMITE_REDUCIDO_MB = 1
MB = 1024 * 1024
PDF_MINIMO = b"%PDF-1.4\n% SINT contenido minimo\n%%EOF\n"


def _pliego(paginas: int = 1, texto: str | None = None) -> bytes:
    try:
        fabrica = importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")
    contenido: bytes = fabrica.pliego_sint(paginas, texto)
    return contenido


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """`Contenedor.en_memoria()` con las cuentas sintéticas; con `indirect`, el límite por archivo reducido a 1 MB."""
    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    if getattr(request, "param", None) == "limite-reducido":
        umbrales = importlib.import_module("secopilot.ia.umbrales").cargar_umbrales()
        reducidos = umbrales.model_copy(update={"subida_max_archivo_mb": LIMITE_REDUCIDO_MB})
        try:
            instancia = modulo.Contenedor.en_memoria(umbrales=reducidos)
        except TypeError as error:
            pytest.fail(f"`Contenedor.en_memoria` debe aceptar `umbrales`: {error}")
    else:
        instancia = modulo.Contenedor.en_memoria()
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _borrador(cliente: Any) -> str:
    consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    fichas = consulta.json()["fichas"]
    assert fichas, "la consulta no devolvió fichas"
    creada = cliente.post(RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": fichas[0]["url"]})
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


@pytest.fixture
def licitacion_id(cliente_admin: Any) -> str:
    return _borrador(cliente_admin)


def _ruta(licitacion_id: str, *resto: str) -> str:
    return "/".join([f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", *resto])


def _adjuntar(cliente: Any, licitacion_id: str, *archivos: tuple[str, bytes]) -> Any:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    return cliente.post(_ruta(licitacion_id), files=partes)


def _listado(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    respuesta = cliente.get(_ruta(licitacion_id))
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["total"] == len(cuerpo["elementos"])
    return cuerpo


def _subida_ok(cliente: Any, licitacion_id: str, *archivos: tuple[str, bytes]) -> dict[str, Any]:
    respuesta = _adjuntar(cliente, licitacion_id, *archivos)
    assert respuesta.status_code == 201, f"la subida devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _causas(cuerpo: dict[str, Any]) -> dict[str, str]:
    assert cuerpo["rechazados"], "se esperaba al menos un rechazo"
    return {r["nombre"]: r["causa"] for r in cuerpo["rechazados"]}


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:pdf-adjuntado")
def test_pdf_adjuntado(cliente_admin: Any, licitacion_id: str) -> None:
    contenido = _pliego()
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", contenido))
    assert cuerpo["rechazados"] == []
    assert len(cuerpo["guardados"]) == 1
    huella = hashlib.sha256(contenido).hexdigest()
    guardado = cuerpo["guardados"][0]
    assert guardado["nombre"] == "SINT-pliego.pdf"
    assert guardado["huella_sha256"] == huella
    assert guardado["tamano_bytes"] == len(contenido)
    assert guardado["estado"] == "en_cola"

    elementos = _listado(cliente_admin, licitacion_id)["elementos"]
    assert [e["id"] for e in elementos] == [guardado["id"]]
    assert elementos[0]["estado"] == "en_cola"
    assert elementos[0]["huella_sha256"] == huella

    original = cliente_admin.get(_ruta(licitacion_id, guardado["id"], "contenido"))
    assert original.status_code == 200
    assert original.content == contenido
    assert hashlib.sha256(original.content).hexdigest() == huella


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:pdf-adjuntado")
def test_nombre_base_y_extension_sin_distinguir_mayusculas(cliente_admin: Any, licitacion_id: str) -> None:
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("carpeta/SINT-MAYUS.PDF", _pliego(texto="SINT mayusculas")))
    assert cuerpo["rechazados"] == []
    assert [g["nombre"] for g in cuerpo["guardados"]] == ["SINT-MAYUS.PDF"]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:pdf-adjuntado")
def test_varios_archivos_en_una_peticion(cliente_admin: Any, licitacion_id: str) -> None:
    uno, dos = _pliego(texto="SINT uno"), _pliego(paginas=2, texto="SINT dos")
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-uno.pdf", uno), ("SINT-dos.pdf", dos))
    assert cuerpo["rechazados"] == []
    assert sorted(g["nombre"] for g in cuerpo["guardados"]) == ["SINT-dos.pdf", "SINT-uno.pdf"]
    assert _listado(cliente_admin, licitacion_id)["total"] == 2


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:duplicado-por-huella")
def test_duplicado_por_huella(cliente_admin: Any, licitacion_id: str) -> None:
    contenido = _pliego()
    _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", contenido))
    segunda = _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", contenido))
    assert segunda["guardados"] == []
    assert _causas(segunda) == {"SINT-pliego.pdf": "duplicado"}
    assert _listado(cliente_admin, licitacion_id)["total"] == 1


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:duplicado-por-huella")
def test_duplicado_con_otro_nombre_tambien_se_rechaza(cliente_admin: Any, licitacion_id: str) -> None:
    contenido = _pliego()
    _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", contenido))
    segunda = _subida_ok(cliente_admin, licitacion_id, ("SINT-copia.pdf", contenido))
    assert _causas(segunda) == {"SINT-copia.pdf": "duplicado"}
    assert _listado(cliente_admin, licitacion_id)["total"] == 1


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:formato-no-admitido")
def test_formato_no_admitido(cliente_admin: Any, licitacion_id: str) -> None:
    primero = _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", _pliego()))
    antes = _listado(cliente_admin, licitacion_id)
    assert antes["total"] == 1
    rar = _subida_ok(cliente_admin, licitacion_id, ("SINT-anexos.rar", b"Rar!\x1a\x07\x00 SINT"))
    assert rar["guardados"] == []
    assert _causas(rar) == {"SINT-anexos.rar": "formato_no_admitido"}
    despues = _listado(cliente_admin, licitacion_id)
    assert despues == antes
    assert [e["id"] for e in despues["elementos"]] == [primero["guardados"][0]["id"]]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:formato-no-admitido")
def test_un_rechazo_no_afecta_a_los_demas_archivos(cliente_admin: Any, licitacion_id: str) -> None:
    cuerpo = _subida_ok(
        cliente_admin, licitacion_id, ("SINT-anexos.rar", b"Rar!\x1a\x07\x00 SINT"), ("SINT-pliego.pdf", _pliego())
    )
    assert [g["nombre"] for g in cuerpo["guardados"]] == ["SINT-pliego.pdf"]
    assert _causas(cuerpo) == {"SINT-anexos.rar": "formato_no_admitido"}
    assert _listado(cliente_admin, licitacion_id)["total"] == 1


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:firma-que-no-coincide")
def test_firma_que_no_coincide(cliente_admin: Any, licitacion_id: str) -> None:
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-falso.pdf", b"PK\x03\x04 SINT no es un PDF"))
    assert cuerpo["guardados"] == []
    assert _causas(cuerpo) == {"SINT-falso.pdf": "firma_no_coincide"}
    assert _listado(cliente_admin, licitacion_id)["total"] == 0


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:firma-que-no-coincide")
def test_firma_pdf_pasados_los_primeros_1024_bytes_no_vale(cliente_admin: Any, licitacion_id: str) -> None:
    contenido = b"\x00" * 1100 + _pliego()
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-desplazado.pdf", contenido))
    assert _causas(cuerpo) == {"SINT-desplazado.pdf": "firma_no_coincide"}
    assert _listado(cliente_admin, licitacion_id)["total"] == 0


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:tamano-excedido")
@pytest.mark.parametrize("contenedor", ["limite-reducido"], indirect=True)
def test_tamano_excedido(cliente_admin: Any, licitacion_id: str) -> None:
    pequeno = _pliego(texto="SINT pequeno")
    _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", pequeno))
    grande = _pliego(texto="SINT grande") + b"\x00" * (LIMITE_REDUCIDO_MB * MB)
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-grande.pdf", grande))
    assert cuerpo["guardados"] == []
    assert _causas(cuerpo) == {"SINT-grande.pdf": "tamano_excedido"}
    elementos = _listado(cliente_admin, licitacion_id)["elementos"]
    assert [e["nombre"] for e in elementos] == ["SINT-pliego.pdf"]


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:tamano-excedido")
@pytest.mark.parametrize("contenedor", ["limite-reducido"], indirect=True)
def test_peticion_demasiado_grande_se_rechaza_entera(cliente_admin: Any, licitacion_id: str, contenedor: Any) -> None:
    umbrales = contenedor.umbrales
    umbrales_reducidos = umbrales.model_copy(update={"subida_max_peticion_mb": LIMITE_REDUCIDO_MB})
    contenedor.umbrales = umbrales_reducidos
    mitad = b"\x00" * (LIMITE_REDUCIDO_MB * MB // 2)
    respuesta = _adjuntar(
        cliente_admin,
        licitacion_id,
        ("SINT-a.pdf", _pliego(texto="SINT a") + mitad),
        ("SINT-b.pdf", _pliego(texto="SINT b") + mitad),
    )
    assert respuesta.status_code == 413
    assert respuesta.headers["content-type"].startswith("application/problem+json")
    assert respuesta.json()["type"] == "https://secopilot.local/problemas/peticion-demasiado-grande"
    assert _listado(cliente_admin, licitacion_id)["total"] == 0


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:empresa-adjuntando")
def test_empresa_adjuntando(cliente_admin: Any, cliente_sint_a: Any, licitacion_id: str) -> None:
    respuesta = _adjuntar(cliente_sint_a, licitacion_id, ("SINT-pliego.pdf", PDF_MINIMO))
    assert respuesta.status_code == 403
    assert _listado(cliente_admin, licitacion_id)["total"] == 0


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:empresa-adjuntando")
def test_sin_sesion_no_adjunta(cliente_admin: Any, nuevo_cliente: Callable[[], Any], licitacion_id: str) -> None:
    anonimo = nuevo_cliente()
    respuesta = _adjuntar(anonimo, licitacion_id, ("SINT-pliego.pdf", PDF_MINIMO))
    assert respuesta.status_code == 401
    assert _listado(cliente_admin, licitacion_id)["total"] == 0


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("adjuntar-pdf:empresa-adjuntando")
def test_listado_y_contenido_solo_para_administracion(
    cliente_admin: Any, cliente_sint_a: Any, nuevo_cliente: Callable[[], Any], licitacion_id: str
) -> None:
    cuerpo = _subida_ok(cliente_admin, licitacion_id, ("SINT-pliego.pdf", _pliego()))
    assert len(cuerpo["guardados"]) == 1
    documento_id = cuerpo["guardados"][0]["id"]
    anonimo = nuevo_cliente()
    for cliente, estado in ((cliente_sint_a, 403), (anonimo, 401)):
        assert cliente.get(_ruta(licitacion_id)).status_code == estado
        assert cliente.get(_ruta(licitacion_id, documento_id, "contenido")).status_code == estado
