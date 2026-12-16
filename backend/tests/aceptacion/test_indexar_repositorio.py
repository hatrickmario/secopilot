"""Aceptación de la indexación del repositorio (EBI-131, change `indexar-repositorio`).

Caja negra sobre la interfaz pública de `design.md`: se carga por `POST /api/v1/repositorio/documentos`, se drena la
cola con un contenedor de `etapas={"lectura", "indexacion"}` y se busca por la interfaz interna (no hay ruta pública).

Convenciones que esta prueba fija para el dev (el design no las concreta):
- `Contenedor.en_memoria(etapas=..., embebedor=<Embebedor> | None)`: `embebedor=None` usa `EmbebedorDeterminista`.
- `Contenedor.indice` es el `IndiceFragmentos` (en memoria) que usa la etapa `indexacion` y donde busca la prueba.
- `IndiceFragmentos.buscar(texto, *, owner_id, doc_ids=None, limite=30) -> ResultadoBusqueda(densa, lexica)`; cada
  `Hit` expone su payload (`owner_id`, `owner_type`, `documento_id`, `pagina`, `level`, `padre_id`, `texto`) en
  `hit.payload` (dict). El primer resultado se comprueba sobre la rama `lexica`.
- `Documento` del listado lleva `estado` (`indexacion_fallida` incluido), `fragmentos: int` y `causa_fallo`
  (`indexacion:<causa>` en el fallo de indexación).
- Un fallo del embebedor en cada intento deja el documento `indexacion_fallida` sin tocar a los demás.
"""

import importlib
from collections.abc import Callable
from typing import Any

import pytest

RUTA = "/api/v1/repositorio/documentos"
MARCA_EXPERIENCIA = "SINT-C-001"


def _fabrica(nombre: str) -> Any:
    try:
        modulo = importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")
    if not hasattr(modulo, nombre):
        pytest.fail(f"`tests.fabricas.pdf` debe definir `{nombre}`")
    return getattr(modulo, nombre)


def _existencia() -> bytes:
    contenido: bytes = _fabrica("certificado_existencia_sint_a")()
    return contenido


def _experiencia() -> bytes:
    contenido: bytes = _fabrica("certificado_experiencia_sint_a")()
    return contenido


def _modulo(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _crear_contenedor(embebedor: Any = None) -> Any:
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    extra = {} if embebedor is None else {"embebedor": embebedor}
    try:
        instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "indexacion"}, **extra)
    except TypeError as error:
        pytest.fail(f"`Contenedor.en_memoria` debe admitir `embebedor`: {error}")
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria con `lectura` e `indexacion` y el embebedor determinista.

    Con `indirect` y el parámetro `roto`, usa un embebedor que falla siempre para el certificado de experiencia.
    """
    if getattr(request, "param", None) == "roto":
        return _contenedor_embebedor_roto()
    return _crear_contenedor()


def _contenedor_embebedor_roto() -> Any:
    """Contenedor igual, pero con un embebedor que falla siempre para los textos del certificado de experiencia."""
    try:
        determinista = importlib.import_module("secopilot.ia.embebedor").EmbebedorDeterminista()
    except ImportError:
        return _crear_contenedor()  # sin embebedor, la prueba falla por aserción: el documento no queda fallido

    class EmbebedorRoto:
        dimension = determinista.dimension

        def embeber(self, textos: list[str]) -> list[list[float]]:
            if any(MARCA_EXPERIENCIA in texto for texto in textos):
                raise RuntimeError("SINT-fallo del embebedor")
            vectores: list[list[float]] = determinista.embeber(textos)
            return vectores

    return _crear_contenedor(EmbebedorRoto())


def _cargar(cliente: Any, *archivos: tuple[str, bytes]) -> dict[str, str]:
    """Carga los archivos y devuelve `{nombre: id}`."""
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(RUTA, files=partes)
    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    return {str(g["nombre"]): str(g["id"]) for g in cuerpo["guardados"]}


def _drenar(contenedor: Any) -> None:
    _modulo("secopilot.trabajos.worker").drenar(contenedor)


def _listado(cliente: Any) -> dict[str, dict[str, Any]]:
    respuesta = cliente.get(RUTA)
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    return {str(e["id"]): e for e in respuesta.json()["elementos"]}


def _indice(contenedor: Any) -> Any:
    indice = getattr(contenedor, "indice", None)
    if indice is None:
        pytest.fail("`Contenedor` debe exponer el `IndiceFragmentos` en el atributo `indice`")
    return indice


def _buscar(contenedor: Any, texto: str, owner_id: str, doc_ids: list[str] | None = None) -> Any:
    return _indice(contenedor).buscar(texto, owner_id=owner_id, doc_ids=doc_ids, limite=30)


def _payloads(hits: list[Any]) -> list[dict[str, Any]]:
    return [dict(hit.payload) for hit in hits]


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("indexar-repositorio:certificados-indexados")
def test_certificados_indexados(cliente_sint_a: Any, contenedor: Any) -> None:
    from tests.aceptacion.conftest import EMPRESA_SINT_A

    ids = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()), ("SINT-experiencia.pdf", _experiencia()))
    _drenar(contenedor)
    listado = _listado(cliente_sint_a)
    for nombre, identificador in ids.items():
        assert listado[identificador]["estado"] == "procesado", f"{nombre} quedó {listado[identificador]['estado']}"
        assert listado[identificador].get("fragmentos", 0) >= 1, f"{nombre} no registró fragmentos"
    pares = (
        ("SINT-existencia.pdf", "software"),
        ("SINT-experiencia.pdf", MARCA_EXPERIENCIA),
    )
    for nombre, texto in pares:
        resultado = _buscar(contenedor, texto, EMPRESA_SINT_A, [ids[nombre]])
        payloads = _payloads(resultado.lexica)
        assert payloads, f"ningún fragmento de {nombre} en el índice"
        for payload in payloads:
            assert payload["owner_id"] == EMPRESA_SINT_A
            assert payload["owner_type"] == "empresa"
            assert payload["documento_id"] == ids[nombre]
            assert payload["level"] == "hijo"
            assert payload["padre_id"] == f"{ids[nombre]}:{payload['pagina']}"


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("indexar-repositorio:pagina-sin-texto-no-indexada")
def test_pagina_sin_texto_no_indexada(cliente_sint_a: Any, contenedor: Any) -> None:
    from tests.aceptacion.conftest import EMPRESA_SINT_A

    ids = _cargar(cliente_sint_a, ("SINT-experiencia.pdf", _experiencia()))
    identificador = ids["SINT-experiencia.pdf"]
    _drenar(contenedor)
    paginas: set[int] = set()
    for texto in ("Pagina", "certificado experiencia", MARCA_EXPERIENCIA):
        resultado = _buscar(contenedor, texto, EMPRESA_SINT_A, [identificador])
        paginas |= {int(p["pagina"]) for p in _payloads(resultado.lexica + resultado.densa)}
    assert {1, 3} <= paginas, f"deben estar indexadas las páginas con texto; hay {sorted(paginas)}"
    assert 2 not in paginas, "la página 2 no tiene texto y no debe tener fragmentos"


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("indexar-repositorio:indexacion-fallida")
@pytest.mark.parametrize("contenedor", ["roto"], indirect=True)
def test_indexacion_fallida(nuevo_cliente: Callable[[], Any], contenedor: Any) -> None:
    from tests.aceptacion.conftest import CLAVE_SINT_A

    cliente_sint_a = nuevo_cliente()
    assert cliente_sint_a.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": CLAVE_SINT_A}).status_code == 200
    ids = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()), ("SINT-experiencia.pdf", _experiencia()))
    _drenar(contenedor)
    listado = _listado(cliente_sint_a)
    fallido = listado[ids["SINT-experiencia.pdf"]]
    sano = listado[ids["SINT-existencia.pdf"]]
    assert fallido["estado"] == "indexacion_fallida", f"el documento fallido quedó {fallido['estado']}"
    assert str(fallido.get("causa_fallo")).startswith("indexacion:"), f"causa: {fallido.get('causa_fallo')}"
    assert sano["estado"] == "procesado", f"el otro documento quedó {sano['estado']}"
    assert sano.get("fragmentos", 0) >= 1


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("indexar-repositorio:busqueda-de-la-propia-empresa")
def test_busqueda_de_la_propia_empresa(cliente_sint_a: Any, contenedor: Any) -> None:
    from tests.aceptacion.conftest import EMPRESA_SINT_A

    # El documento que NO coincide se carga primero: el orden de carga no puede dar el primer puesto por casualidad.
    ids = _cargar(cliente_sint_a, ("SINT-experiencia.pdf", _experiencia()), ("SINT-existencia.pdf", _existencia()))
    _drenar(contenedor)
    objeto_social = _fabrica("OBJETO_SOCIAL_SINT_A")
    resultado = _buscar(contenedor, objeto_social, EMPRESA_SINT_A)
    assert resultado.lexica, "la rama léxica no devolvió resultados"
    puntuaciones = [hit.puntuacion for hit in resultado.lexica]
    assert puntuaciones == sorted(puntuaciones, reverse=True), f"la rama léxica no está ordenada: {puntuaciones}"
    primero = dict(resultado.lexica[0].payload)
    assert primero["documento_id"] == ids["SINT-existencia.pdf"]
    assert primero["owner_id"] == EMPRESA_SINT_A
    assert "software" in primero["texto"]


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("indexar-repositorio:busqueda-de-otra-empresa")
def test_busqueda_de_otra_empresa(cliente_sint_a: Any, contenedor: Any) -> None:
    from tests.aceptacion.conftest import EMPRESA_SINT_A, EMPRESA_SINT_B

    _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))
    _drenar(contenedor)
    objeto_social = _fabrica("OBJETO_SOCIAL_SINT_A")
    propia = _buscar(contenedor, objeto_social, EMPRESA_SINT_A)
    assert propia.lexica, "precondición: la propia empresa sí encuentra su certificado"
    ajena = _buscar(contenedor, objeto_social, EMPRESA_SINT_B)
    assert ajena.densa == []
    assert ajena.lexica == []
