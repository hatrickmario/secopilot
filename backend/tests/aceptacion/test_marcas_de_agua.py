"""Aceptación de las marcas de agua en diagonal (EBI-140, change `marcas-de-agua`).

Caja negra sobre la interfaz pública de `design.md`: se adjunta el PDF por la API, se drena la cola y se consulta
`GET .../documentos/{id}/bloques`; la extracción usa un `ClienteSimulado` que guarda las peticiones.

Qué se espera de `tests.fabricas.pdf.pliego_sint` (la amplía el dev, `## Public interface`):
- `marca_agua: str | None = None` y `angulo_marca: float = 45.0` dibujan la marca en diagonal (fuente grande, gris)
  sobre la primera página con texto, cruzando sus líneas y todas las filas de la tabla si la hay, entera dentro de
  la página (las pruebas exigen una caja dentro de ella; a 48 pt «SINT-BORRADOR» se sale por arriba). Con
  `marca_agua=None` el PDF no cambia, y con marca el resto de la página se dibuja en el mismo sitio y con la misma
  fuente que sin ella (la marca no puede dejar cambiado el estado del lienzo).
- `inclinacion_texto: float = 0.0` inclina, en grados, todo el texto de la página.

La página que solo lleva la marca no se puede pedir a `pliego_sint` (cada página con texto lleva «Pagina N de M»):
la dibuja este archivo.

`instantaneas/marcas-de-agua-sin-diagonal.json` guarda los bloques que daba el lector antes del cambio (commit
62fc609) para `pliego_sint_s1()` y para `pliego_sint(1, TEXTO_TABLA, tabla=TABLA)`. No se regenera.
"""

import importlib
import inspect
import json
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
INSTANTANEA = Path(__file__).parent / "instantaneas" / "marcas-de-agua-sin-diagonal.json"

# Ni la primera línea ni la marca se repiten en otra parte del PDF.
LINEAS = [
    "SINT El proponente debe presentar la garantia de seriedad de la oferta.",
    "SINT El proponente debe aportar el registro mercantil vigente y completo.",
    "SINT El proponente debe acreditar la capacidad financiera minima exigida.",
]
TEXTO_LINEAS = "\n".join(LINEAS)
MARCA = "SINT-BORRADOR"
TEXTO_TABLA = "SINT texto de la lectura"
TABLA = [
    ["SINT-celda-a1", "SINT-celda-b1", "SINT-celda-c1"],
    ["SINT-celda-a2", "SINT-celda-b2", "SINT-celda-c2"],
    ["SINT-celda-a3", "SINT-celda-b3", "SINT-celda-c3"],
]
VACIA: dict[str, Any] = {"requisitos": []}

Bloque = dict[str, Any]


def _pliego(paginas: int = 1, texto: str = TEXTO_LINEAS, **extra: Any) -> bytes:
    fabrica = importlib.import_module("tests.fabricas.pdf")
    parametros = inspect.signature(fabrica.pliego_sint).parameters
    faltan = sorted(set(extra) - set(parametros))
    assert not faltan, f"`pliego_sint` debe admitir {faltan} (marcas-de-agua, Public interface)"
    contenido: bytes = fabrica.pliego_sint(paginas, texto, **extra)
    return contenido


def _marca_sola_y_pagina_con_texto(linea: str) -> bytes:
    """Página 1: solo la marca a 45 grados. Página 2: `linea`, sin marca."""
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.translate(150, 250)
    lienzo.rotate(45)
    lienzo.setFillGray(0.7)
    lienzo.setFont("Helvetica", 48)
    lienzo.drawString(0, 0, MARCA)
    lienzo.showPage()
    lienzo.setFont("Helvetica", 12)
    lienzo.drawString(72, LETTER[1] - 72, linea)
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


class Espia:
    """Guarda las peticiones que llegan al `ClienteSimulado`."""

    def __init__(self) -> None:
        self.peticiones: list[Any] = []

    def instalar(self, contenedor: Any, respuestas: list[str | dict[str, Any]]) -> None:
        """El contenedor lee `cliente_modelo` al ejecutar cada trabajo: basta asignarlo antes de drenar."""
        modelo = importlib.import_module("secopilot.ia.modelo")
        espia = self

        class Simulado(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
            def completar(self, peticion: Any, intento: int = 0) -> Any:
                espia.peticiones.append(peticion)
                return super().completar(peticion, intento)

        contenedor.cliente_modelo = modelo.ClienteValidado(
            Simulado(respuestas), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
        )


def _enviado(peticion: Any) -> str:
    return "\n".join([peticion.sistema, *(m.contenido for m in peticion.mensajes)])


@pytest.fixture
def espia() -> Espia:
    return Espia()


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria con `lectura`, o con `lectura` y `extraccion` si la prueba usa `espia`."""
    from tests.aceptacion.conftest import CLAVE_ADMIN

    modulo = importlib.import_module("secopilot.servicios.contenedor")
    etapas = {"lectura"}
    if "espia" in request.fixturenames:
        etapas.add("extraccion")
    instancia = modulo.Contenedor.en_memoria(etapas=etapas)
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    return instancia


@pytest.fixture
def licitacion_id(cliente_admin: Any) -> str:
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _ruta_docs(licitacion_id: str, *resto: str) -> str:
    return "/".join([f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", *resto])


def _documento(cliente: Any, licitacion_id: str, documento_id: str) -> dict[str, Any]:
    respuesta = cliente.get(_ruta_docs(licitacion_id))
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    (documento,) = [d for d in respuesta.json()["elementos"] if str(d["id"]) == documento_id]
    elemento: dict[str, Any] = documento
    return elemento


def _leer(cliente: Any, contenedor: Any, licitacion_id: str, pdf: bytes) -> tuple[str, list[Bloque]]:
    """Sube el PDF, drena la cola y devuelve el id del documento y sus bloques por página y orden."""
    partes = [("archivos", ("SINT-pliego.pdf", pdf, "application/octet-stream"))]
    subida = cliente.post(_ruta_docs(licitacion_id), files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"
    cuerpo = subida.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    documento_id = str(guardado["id"])
    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
    estado = _documento(cliente, licitacion_id, documento_id)["estado"]
    assert estado == "procesado", f"el documento quedó {estado}"
    bloques: list[Bloque] = []
    for pagina in range(1, 5):
        respuesta = cliente.get(_ruta_docs(licitacion_id, documento_id, "bloques"), params={"pagina": pagina})
        assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
        bloques.extend(sorted(respuesta.json()["elementos"], key=lambda b: b["orden"]))
    return documento_id, bloques


def _huella(bloques: list[Bloque]) -> list[Bloque]:
    return [{campo: b[campo] for campo in ("pagina", "orden", "tipo", "texto", "caja")} for b in bloques]


def _sin_marcas(bloques: list[Bloque]) -> list[Bloque]:
    return _huella([b for b in bloques if b["tipo"] != "marca_agua"])


def _se_cortan(a: list[float], b: list[float]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _comprobar_marca(bloques: list[Bloque], texto: str, cruzados: list[Bloque]) -> None:
    """Un solo bloque `marca_agua` con `texto`, al final de la página, que cruza cada bloque de `cruzados`."""
    marcas = [b for b in bloques if b["tipo"] == "marca_agua"]
    assert [(b["pagina"], b["texto"]) for b in marcas] == [(1, texto)]
    (marca,) = marcas
    resto = [b["orden"] for b in bloques if b["pagina"] == 1 and b["tipo"] != "marca_agua"]
    assert marca["orden"] > max(resto), "la marca va después de todos los bloques de la página"
    x0, top, x1, bottom = marca["caja"]
    assert 0 <= x0 < x1 <= LETTER[0], f"caja incoherente: {marca['caja']}"
    assert 0 <= top < bottom <= LETTER[1], f"caja incoherente: {marca['caja']}"
    # La envolvente de un texto en diagonal es ancha y alta a la vez, no la de una línea.
    assert min(x1 - x0, bottom - top) > 50, f"la caja no envuelve un texto en diagonal: {marca['caja']}"
    assert cruzados, "no hay bloques que cruzar"
    for bloque in cruzados:
        assert _se_cortan(marca["caja"], bloque["caja"]), f"la marca no cruza «{bloque['texto']}»"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:marca-sobre-texto")
def test_marca_sobre_texto(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    con_marca = _pliego(marca_agua=MARCA, angulo_marca=45.0)
    _, limpios = _leer(cliente_admin, contenedor, licitacion_id, _pliego())
    _, marcados = _leer(cliente_admin, contenedor, licitacion_id, con_marca)
    assert [b["texto"] for b in limpios][:3] == LINEAS
    assert _sin_marcas(marcados) == _huella(limpios)
    _comprobar_marca(marcados, MARCA, [b for b in marcados if b["texto"] in LINEAS])


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:marca-sobre-una-tabla")
def test_marca_sobre_una_tabla(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    marca = "SINT-COPIA"
    con_marca = _pliego(texto=TEXTO_TABLA, tabla=TABLA, marca_agua=marca, angulo_marca=45.0)
    _, limpios = _leer(cliente_admin, contenedor, licitacion_id, _pliego(texto=TEXTO_TABLA, tabla=TABLA))
    _, marcados = _leer(cliente_admin, contenedor, licitacion_id, con_marca)
    filas = [b for b in marcados if b["tipo"] == "fila_tabla"]
    assert [b["texto"] for b in filas] == [" | ".join(fila) for fila in TABLA]
    assert _sin_marcas(marcados) == _huella(limpios)
    _comprobar_marca(marcados, marca, filas)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:marca-a-otros-angulos")
@pytest.mark.parametrize("angulo", [30.0, 60.0, -45.0])
def test_marca_a_otros_angulos(cliente_admin: Any, contenedor: Any, licitacion_id: str, angulo: float) -> None:
    con_marca = _pliego(marca_agua=MARCA, angulo_marca=angulo)
    _, limpios = _leer(cliente_admin, contenedor, licitacion_id, _pliego())
    _, marcados = _leer(cliente_admin, contenedor, licitacion_id, con_marca)
    assert _sin_marcas(marcados) == _huella(limpios)
    _comprobar_marca(marcados, MARCA, [b for b in marcados if b["texto"] in LINEAS])


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:pagina-sin-texto-en-diagonal")
@pytest.mark.parametrize("caso", ["pliego_s1", "tabla"])
def test_pagina_sin_texto_en_diagonal(cliente_admin: Any, contenedor: Any, licitacion_id: str, caso: str) -> None:
    fabrica = importlib.import_module("tests.fabricas.pdf")
    pdf = fabrica.pliego_sint_s1() if caso == "pliego_s1" else _pliego(texto=TEXTO_TABLA, tabla=TABLA)
    antes = json.loads(INSTANTANEA.read_text(encoding="utf-8"))[caso]
    assert antes, "la instantánea está vacía"
    _, bloques = _leer(cliente_admin, contenedor, licitacion_id, pdf)
    assert _huella(bloques) == antes


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:texto-apenas-inclinado")
def test_texto_apenas_inclinado(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    inclinado = _pliego(inclinacion_texto=2.0)
    assert inclinado != _pliego(), "`inclinacion_texto` no cambió el PDF"
    _, bloques = _leer(cliente_admin, contenedor, licitacion_id, inclinado)
    assert bloques, "la lectura no produjo bloques"
    assert {b["tipo"] for b in bloques} == {"texto"}


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:extraccion-de-una-pagina-con-marca")
def test_extraccion_de_una_pagina_con_marca(
    cliente_admin: Any, contenedor: Any, licitacion_id: str, espia: Espia
) -> None:
    con_marca = _pliego(marca_agua=MARCA)
    # La última propuesta cita la marca: no puede verificarse, porque sus bloques no cuentan.
    propuestas = [
        {"texto_literal": texto, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}
        for texto in [*LINEAS, MARCA]
    ]
    espia.instalar(contenedor, [{"requisitos": propuestas}, VACIA])

    documento_id, marcados = _leer(cliente_admin, contenedor, licitacion_id, con_marca)
    _comprobar_marca(marcados, MARCA, [b for b in marcados if b["texto"] in LINEAS])
    _leer(cliente_admin, contenedor, licitacion_id, _pliego())

    con, sin = espia.peticiones
    assert MARCA not in _enviado(con)
    assert _enviado(con) == _enviado(sin), "el modelo recibe lo mismo que con la página sin marca"
    respuesta = cliente_admin.get(
        f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"documento_id": documento_id, "limite": 100}
    )
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    assert sorted(r["texto_literal"] for r in respuesta.json()["elementos"]) == sorted(LINEAS)
    assert _documento(cliente_admin, licitacion_id, documento_id)["requisitos_descartados"] == 1


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("marcas-de-agua:extraccion-de-una-pagina-con-marca")
def test_una_pagina_solo_con_marca_no_genera_peticion(
    cliente_admin: Any, contenedor: Any, licitacion_id: str, espia: Espia
) -> None:
    linea = LINEAS[0]
    propuesta = {"texto_literal": linea, "pagina": 2, "tipo": "habilitante", "categoria": "documental"}
    espia.instalar(contenedor, [{"requisitos": [propuesta]}, VACIA])

    documento_id, bloques = _leer(cliente_admin, contenedor, licitacion_id, _marca_sola_y_pagina_con_texto(linea))

    assert len(espia.peticiones) == 1, f"se esperaba una petición (la de la página 2) y hubo {len(espia.peticiones)}"
    assert linea in _enviado(espia.peticiones[0])
    assert MARCA not in _enviado(espia.peticiones[0])
    assert [(b["tipo"], b["texto"]) for b in bloques if b["pagina"] == 1] == [("marca_agua", MARCA)]
    respuesta = cliente_admin.get(
        f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"documento_id": documento_id, "limite": 100}
    )
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    assert [(r["pagina"], r["texto_literal"]) for r in respuesta.json()["elementos"]] == [(2, linea)]
