"""Aceptación de la subida común de documentos (EBI-147, change `unificar-subida`).

Caja negra sobre la API, que no cambia: los dos orígenes (documentos de un borrador y repositorio de una empresa) reciben
los mismos archivos y deben responder igual. El contenedor solo ejecuta `lectura`, así que `drenar` devuelve el número de
trabajos `lectura`. La última prueba comprueba la interfaz de servicio de `design.md` (`secopilot.servicios.subida`),
que usarán S2-02, S2-03 y S2-08.
"""

import importlib
import importlib.util
from collections.abc import Callable
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, EMPRESA_SINT_A
from tests.fabricas.pdf import pliego_sint

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
MODULO_SUBIDA = "secopilot.servicios.subida"


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria que solo ejecuta la etapa `lectura`, con `admin` y `SINT-A`."""
    modulo = importlib.import_module("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura"})
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    return instancia


def _borrador(cliente_admin: Any) -> str:
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _ruta_borrador(cliente_admin: Any) -> str:
    return f"{RUTA_LICITACIONES}/{_borrador(cliente_admin)}/documentos"


def _subir(cliente: Any, ruta: str, *archivos: tuple[str, bytes]) -> dict[str, Any]:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(ruta, files=partes)
    assert respuesta.status_code == 201, f"la subida a {ruta} devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _listado(cliente: Any, ruta: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200, f"el listado de {ruta} devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


def _drenar(contenedor: Any) -> int:
    ejecutados: int = importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
    return ejecutados


def _rechazos(cuerpo: dict[str, Any]) -> list[tuple[str, str]]:
    """Solo `nombre` y `causa`: el `existente_id` difiere entre orígenes (design, respuesta 3)."""
    return [(r["nombre"], r["causa"]) for r in cuerpo["rechazados"]]


@pytest.mark.fr("FR-02")
@pytest.mark.fr("FR-03")
@pytest.mark.scenario("unificar-subida:mismo-rechazo-en-los-dos-origenes")
def test_mismo_rechazo_en_los_dos_origenes(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    lote = (
        ("SINT-valido.pdf", pliego_sint(1, "SINT lote comun")),
        ("SINT-anexos.rar", b"Rar!\x1a\x07\x00 SINT"),
        ("SINT-falso.pdf", b"PK\x03\x04 SINT no es un PDF"),
    )
    for cliente, ruta in ((cliente_admin, _ruta_borrador(cliente_admin)), (cliente_sint_a, RUTA_REPOSITORIO)):
        cuerpo = _subir(cliente, ruta, *lote)
        assert [(g["nombre"], g["estado"]) for g in cuerpo["guardados"]] == [("SINT-valido.pdf", "en_cola")]
        assert _rechazos(cuerpo) == [
            ("SINT-anexos.rar", "formato_no_admitido"),
            ("SINT-falso.pdf", "firma_no_coincide"),
        ]
        assert [(d["nombre"], d["estado"]) for d in _listado(cliente, ruta)] == [("SINT-valido.pdf", "en_cola")]


@pytest.mark.fr("FR-02")
@pytest.mark.fr("FR-03")
@pytest.mark.scenario("unificar-subida:mismo-duplicado-en-los-dos-origenes")
def test_mismo_duplicado_en_los_dos_origenes(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    contenido = pliego_sint(1, "SINT duplicado comun")
    for cliente, ruta in ((cliente_admin, _ruta_borrador(cliente_admin)), (cliente_sint_a, RUTA_REPOSITORIO)):
        primera = _subir(cliente, ruta, ("SINT-pliego.pdf", contenido))
        assert primera["rechazados"] == []
        segunda = _subir(cliente, ruta, ("SINT-pliego.pdf", contenido))
        assert segunda["guardados"] == []
        assert _rechazos(segunda) == [("SINT-pliego.pdf", "duplicado")]
        assert [d["id"] for d in _listado(cliente, ruta)] == [primera["guardados"][0]["id"]]
        assert _drenar(contenedor) == 1, f"en {ruta} debe haber un solo trabajo `lectura`"


class FalloEncolado(RuntimeError):
    """El error sintético del almacén de trabajos al encolar."""


class _TrabajosQueNoEncolan:
    """El almacén de trabajos del contenedor, salvo `encolar`, que falla."""

    def __init__(self, real: Any) -> None:
        self._real = real

    def encolar(self, *args: Any, **kwargs: Any) -> Any:
        raise FalloEncolado("SINT fallo al encolar")

    def __getattr__(self, nombre: str) -> Any:
        return getattr(self._real, nombre)


@pytest.mark.fr("FR-02")
@pytest.mark.scenario("unificar-subida:encolado-fallido-sin-restos")
@pytest.mark.parametrize(
    "origen",
    ["licitacion", pytest.param("repositorio", marks=pytest.mark.fr("FR-03"))],
)
def test_encolado_fallido_sin_restos(
    origen: str, cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    if origen == "licitacion":
        cliente, ruta = cliente_admin, _ruta_borrador(cliente_admin)
    else:
        cliente, ruta = cliente_sint_a, RUTA_REPOSITORIO
    archivo = ("SINT-pliego.pdf", pliego_sint(1, "SINT encolado fallido"))

    with monkeypatch.context() as parche:
        parche.setattr(contenedor, "trabajos", _TrabajosQueNoEncolan(contenedor.trabajos))
        with pytest.raises(FalloEncolado):
            _subir(cliente, ruta, archivo)

    assert _listado(cliente, ruta) == [], "no debe quedar la fila del documento"
    assert contenedor.objetos.claves() == set(), "no debe quedar el objeto del documento"

    cuerpo = _subir(cliente, ruta, archivo)
    assert cuerpo["rechazados"] == []
    assert [g["nombre"] for g in cuerpo["guardados"]] == ["SINT-pliego.pdf"]
    assert [d["id"] for d in _listado(cliente, ruta)] == [cuerpo["guardados"][0]["id"]]
    assert _drenar(contenedor) == 1


def _espiar(monkeypatch: pytest.MonkeyPatch, modulo: Any, fase: str, destinos: list[Any]) -> None:
    """Envuelve la fase `fase` de `modulo` para anotar el destino que recibe, sin cambiar lo que hace."""
    original: Callable[..., Any] = getattr(modulo, fase)

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        destinos.append(kwargs["destino"] if "destino" in kwargs else args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(modulo, fase, envoltura)


@pytest.mark.fr("FR-02")
@pytest.mark.fr("FR-03")
@pytest.mark.scenario("unificar-subida:mismo-rechazo-en-los-dos-origenes")
def test_los_dos_origenes_pasan_por_el_mismo_flujo(
    cliente_admin: Any, cliente_sint_a: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert importlib.util.find_spec(MODULO_SUBIDA) is not None, f"no existe el flujo común `{MODULO_SUBIDA}`"
    subida = importlib.import_module(MODULO_SUBIDA)
    for nombre in ("DestinoLicitacion", "DestinoRepositorio", "subir", "guardar", "encolar_lectura", "deshacer"):
        assert hasattr(subida, nombre), f"`{MODULO_SUBIDA}` debe definir `{nombre}`"
    guardados: list[Any] = []
    encolados: list[Any] = []
    _espiar(monkeypatch, subida, "guardar", guardados)
    _espiar(monkeypatch, subida, "encolar_lectura", encolados)
    licitacion_id = _borrador(cliente_admin)
    archivo = ("SINT-pliego.pdf", pliego_sint(1, "SINT flujo comun"))

    _subir(cliente_admin, f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", archivo)
    _subir(cliente_sint_a, RUTA_REPOSITORIO, archivo)

    for destinos in (guardados, encolados):
        assert [type(d) for d in destinos] == [subida.DestinoLicitacion, subida.DestinoRepositorio]
        assert str(destinos[0].licitacion_id) == licitacion_id
