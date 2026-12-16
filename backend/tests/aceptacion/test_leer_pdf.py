"""Aceptación de la lectura de PDF con localizador (EBI-66, change `leer-pdf`).

Caja negra sobre la interfaz pública de `design.md`: se adjunta el PDF por la API, se drena la cola con un contenedor
de `etapas={"lectura"}` y se consulta `GET .../documentos/{id}/bloques`.

Qué se espera de la fábrica `tests.fabricas.pdf.pliego_sint` (la amplía el dev, respuesta 6 del design):
- `pliego_sint(paginas, texto, tabla=..., paginas_sin_texto=[...])`. Sigue escribiendo `texto` y «Pagina N de M» en
  la página N (comportamiento actual). Los fragmentos fijados son esos «Pagina N de M» de las páginas 1 a 3.
- `tabla`: lista de filas de celdas, dibujada con bordes (líneas) en UNA página con texto, a elección de la fábrica;
  las pruebas localizan esa página buscando las celdas, así que las celdas deben ser únicas y no repetirse en otras
  páginas ni en otras filas.
- `paginas_sin_texto`: números de página (desde 1) que solo llevan una imagen, sin objetos de texto.
Los textos de las celdas empiezan por `SINT-`.
"""

import importlib
import inspect
from collections.abc import Callable
from typing import Any

import pytest

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
TABLA = [
    ["SINT-celda-a1", "SINT-celda-b1", "SINT-celda-c1"],
    ["SINT-celda-a2", "SINT-celda-b2", "SINT-celda-c2"],
    ["SINT-celda-a3", "SINT-celda-b3", "SINT-celda-c3"],
]
TEXTO_PLIEGO = "SINT texto de la lectura"
ILEGIBLE = b"%PDF-1.7\n" + bytes((i * 7 + 3) % 256 for i in range(2048))


def _fabrica() -> Any:
    try:
        return importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")


def _pliego(paginas: int = 3, **extra: Any) -> bytes:
    fabrica = _fabrica()
    parametros = inspect.signature(fabrica.pliego_sint).parameters
    for nombre in extra:
        if nombre not in parametros:
            pytest.fail(f"`pliego_sint` debe admitir `{nombre}` (leer-pdf, respuesta 6)")
    contenido: bytes = fabrica.pliego_sint(paginas, TEXTO_PLIEGO, **extra)
    return contenido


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


@pytest.fixture
def licitacion_id(cliente_admin: Any) -> str:
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    fichas = consulta.json()["fichas"]
    assert fichas, "la consulta no devolvió fichas"
    creada = cliente_admin.post(RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": fichas[0]["url"]})
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _ruta(licitacion_id: str, *resto: str) -> str:
    return "/".join([f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", *resto])


def _adjuntar(cliente: Any, licitacion_id: str, *archivos: tuple[str, bytes]) -> list[str]:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(_ruta(licitacion_id), files=partes)
    assert respuesta.status_code == 201, f"la subida devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    return [str(g["id"]) for g in cuerpo["guardados"]]


def _drenar(contenedor: Any) -> None:
    try:
        worker = importlib.import_module("secopilot.trabajos.worker")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.trabajos.worker`: {error}")
    worker.drenar(contenedor)


def _documento(cliente: Any, licitacion_id: str, documento_id: str) -> dict[str, Any]:
    respuesta = cliente.get(_ruta(licitacion_id))
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    for elemento in respuesta.json()["elementos"]:
        if str(elemento["id"]) == documento_id:
            doc: dict[str, Any] = elemento
            return doc
    pytest.fail(f"el listado no incluye el documento {documento_id}")


def _bloques(cliente: Any, licitacion_id: str, documento_id: str, pagina: int | None = None) -> list[dict[str, Any]]:
    params = {"pagina": pagina} if pagina is not None else None
    respuesta = cliente.get(_ruta(licitacion_id, documento_id, "bloques"), params=params)
    assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    elementos: list[dict[str, Any]] = cuerpo["elementos"]
    assert cuerpo["total"] >= len(elementos)
    return elementos


def _leer(cliente: Any, contenedor: Any, licitacion_id: str, contenido: bytes) -> tuple[str, list[dict[str, Any]]]:
    (documento_id,) = _adjuntar(cliente, licitacion_id, ("SINT-pliego.pdf", contenido))
    _drenar(contenedor)
    doc = _documento(cliente, licitacion_id, documento_id)
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']}"
    return documento_id, _todos(cliente, licitacion_id, documento_id)


def _todos(cliente: Any, licitacion_id: str, documento_id: str) -> list[dict[str, Any]]:
    """Todos los bloques de las páginas 1 a 10, pidiéndolos por página (sin depender del tamaño de página)."""
    todos: list[dict[str, Any]] = []
    for numero in range(1, 11):
        todos.extend(_bloques(cliente, licitacion_id, documento_id, numero))
    return todos


def _pagina_de_tabla(bloques: list[dict[str, Any]]) -> int:
    paginas = {b["pagina"] for b in bloques if "SINT-celda-" in b["texto"]}
    assert len(paginas) == 1, f"las celdas de la tabla deben estar en una sola página, están en {sorted(paginas)}"
    return int(paginas.pop())


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:bloques-por-pagina")
def test_bloques_por_pagina(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id, bloques = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, tabla=TABLA))
    assert bloques, "la lectura no produjo bloques"
    assert {b["pagina"] for b in bloques} == {1, 2, 3}
    for bloque in bloques:
        assert bloque["documento_id"] == documento_id
        assert bloque["tipo"] in {"texto", "fila_tabla"}
        assert bloque["texto"].strip()
        x0, top, x1, bottom = bloque["caja"]
        assert 0 <= x0 < x1, f"caja incoherente: {bloque['caja']}"
        assert 0 <= top < bottom, f"caja incoherente: {bloque['caja']}"
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["paginas"] == 3
    assert doc["paginas_requieren_ocr"] == []
    assert any(b["tipo"] == "fila_tabla" for b in bloques)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:bloques-por-pagina")
def test_orden_de_los_bloques_dentro_de_la_pagina(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _, bloques = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, tabla=TABLA))
    for numero in (1, 2, 3):
        de_pagina = [b for b in bloques if b["pagina"] == numero]
        assert de_pagina, f"la página {numero} no tiene bloques"
        ordenes = [b["orden"] for b in de_pagina]
        assert len(set(ordenes)) == len(ordenes), "el orden no se repite dentro de la página"
        por_orden = sorted(de_pagina, key=lambda b: b["orden"])
        tops = [b["caja"][1] for b in por_orden]
        assert tops == sorted(tops), f"los bloques de la página {numero} no van de arriba abajo"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:fragmentos-con-su-pagina")
def test_fragmentos_con_su_pagina(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _, bloques = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, tabla=TABLA))
    for numero in (1, 2, 3):
        fragmento = f"Pagina {numero} de 3"
        donde = {b["pagina"] for b in bloques if fragmento in b["texto"]}
        assert donde == {numero}, f"«{fragmento}» debía estar solo en la página {numero}, está en {sorted(donde)}"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:fragmentos-con-su-pagina")
def test_filtrar_por_pagina_devuelve_solo_esa_pagina(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id, _ = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, tabla=TABLA))
    segunda = _bloques(cliente_admin, licitacion_id, documento_id, 2)
    assert segunda
    assert {b["pagina"] for b in segunda} == {2}
    assert any("Pagina 2 de 3" in b["texto"] for b in segunda)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:filas-de-tabla-sin-intercalar")
def test_filas_de_tabla_sin_intercalar(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _, bloques = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, tabla=TABLA))
    pagina = _pagina_de_tabla(bloques)
    filas = [b for b in bloques if b["pagina"] == pagina and b["tipo"] == "fila_tabla"]
    assert len(filas) == len(TABLA), f"se esperaban {len(TABLA)} filas y hay {len(filas)}"
    for celdas in TABLA:
        propias = [f for f in filas if all(c in f["texto"] for c in celdas)]
        assert len(propias) == 1, f"la fila {celdas} debe estar en un bloque propio"
        otras = {c for otra in TABLA if otra is not celdas for c in otra}
        assert not any(c in propias[0]["texto"] for c in otras), "la fila contiene texto de otra fila"
        assert propias[0]["texto"].split(" | ")[: len(celdas)] == celdas


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:pagina-sin-texto")
def test_pagina_sin_texto(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id, bloques = _leer(cliente_admin, contenedor, licitacion_id, _pliego(3, paginas_sin_texto=[2]))
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["paginas"] == 3
    assert doc["paginas_requieren_ocr"] == [2]
    assert [b for b in bloques if b["pagina"] == 2] == []
    assert {b["pagina"] for b in bloques} == {1, 3}


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:pdf-ilegible")
def test_pdf_ilegible(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    ids = _adjuntar(cliente_admin, licitacion_id, ("SINT-corrupto.pdf", ILEGIBLE), ("SINT-valido.pdf", _pliego(2)))
    assert len(ids) == 2
    _drenar(contenedor)
    por_nombre = {d["nombre"]: d for d in cliente_admin.get(_ruta(licitacion_id)).json()["elementos"]}
    corrupto, valido = por_nombre["SINT-corrupto.pdf"], por_nombre["SINT-valido.pdf"]
    assert corrupto["estado"] == "error_lectura"
    assert corrupto["causa_fallo"] == "lectura:pdf_ilegible"
    assert _bloques(cliente_admin, licitacion_id, str(corrupto["id"])) == []
    assert valido["estado"] == "procesado"
    assert {b["pagina"] for b in _todos(cliente_admin, licitacion_id, str(valido["id"]))} == {1, 2}


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:pdf-ilegible")
def test_documento_inexistente_en_bloques_da_404(cliente_admin: Any, licitacion_id: str) -> None:
    respuesta = cliente_admin.get(_ruta(licitacion_id, "00000000-0000-4000-8000-0000000000ff", "bloques"))
    assert respuesta.status_code == 404
    assert respuesta.json()["type"] == "https://secopilot.local/problemas/documento-no-encontrado"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:pdf-ilegible")
def test_leer_pdf_ilegible_lanza_lectura_fallida() -> None:
    try:
        pdf = importlib.import_module("secopilot.lectores.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.lectores.pdf`: {error}")
    with pytest.raises(pdf.LecturaFallida) as info:
        pdf.leer_pdf(ILEGIBLE)
    assert "pdf_ilegible" in str(info.value.causa)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("leer-pdf:bloques-por-pagina")
def test_bloques_sin_sesion_no_se_sirven(
    cliente_admin: Any, nuevo_cliente: Callable[[], Any], contenedor: Any, licitacion_id: str
) -> None:
    documento_id, _ = _leer(cliente_admin, contenedor, licitacion_id, _pliego(1))
    respuesta = nuevo_cliente().get(_ruta(licitacion_id, documento_id, "bloques"))
    assert respuesta.status_code == 401
