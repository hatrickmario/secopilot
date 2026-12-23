"""Aceptación de la extracción de requisitos (EBI-69, change `extraer-requisitos`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»):
se adjunta el PDF por la API, se drena la cola con un contenedor de `etapas={"lectura", "extraccion"}` y se consulta
`GET /api/v1/licitaciones/{id}/requisitos`, el listado de documentos y el avance.

Supuestos de interfaz que fija este archivo:
- `Contenedor.en_memoria(etapas=..., cliente_modelo=...)` acepta un `ClienteValidado` ya construido. Mientras el
  parámetro no exista, se asigna a `contenedor.cliente_modelo` para que la prueba falle por aserción y no por error.
- La extracción pide una respuesta por página, en orden: `{"requisitos": [{texto_literal, pagina, tipo, categoria}]}`;
  una página sin requisitos responde `{"requisitos": []}`.
- `Documento.estado == "extraccion_fallida"`, `Documento.causa_fallo` contiene `esquema_incumplido` y
  `Documento.requisitos_descartados` cuenta los descartes. El avance (`GET .../avance`) trae la etapa `extraccion`
  con `fallido` y `fallidos[].causa`.
- Los dos escenarios sobre `pliego_sint_s1()` usan `crear_cliente_modelo(Config())`: con
  `SECOPILOT_CLIENTE_MODELO=grabar` (`make grabar`) graban de verdad; sin la variable, reproducen
  `backend/tests/grabaciones`.
"""

import importlib
import inspect
import os
import re
import unicodedata
from typing import Any

import pytest

from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
REQUISITO_EXISTENCIA = (
    "El proponente debe aportar el certificado de existencia y representación legal, en el que conste que su "
    "objeto social le permite ejecutar el objeto del contrato y que la duración de la sociedad no es inferior al "
    "plazo del contrato y un año más."
)
REQUISITO_EXPERIENCIA = (
    "El proponente debe acreditar experiencia con máximo tres (3) contratos terminados cuyo objeto esté "
    "relacionado con el desarrollo o el mantenimiento de software."
)
TIPOS = {"habilitante", "documento_obligatorio", "criterio_ponderable", "especificacion_tecnica"}
CATEGORIAS = {"juridica", "financiera", "tecnica", "experiencia", "equipo_de_trabajo", "documental"}

LINEA_A = "SINT El proponente debe presentar la garantia de seriedad de la oferta."
LINEA_B = "SINT El proponente debe aportar el registro mercantil vigente."
LINEA_C = "SINT El proponente debe acreditar la capacidad financiera minima."
LINEA_D = "SINT El proponente debe disponer de un director de proyecto."
LINEA_INVENTADA = "SINT El proponente debe entregar una muestra fisica del producto."
VACIA: dict[str, Any] = {"requisitos": []}
MAL_FORMADA = "SINT esto no es JSON {"
RECHAZO = "SINT rechazo"


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _propuesta(texto: str, pagina: int, tipo: str = "habilitante", categoria: str = "documental") -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": pagina, "tipo": tipo, "categoria": categoria}


def _cliente_reproductor() -> Any:
    """`crear_cliente_modelo(Config())`; sin `SECOPILOT_CLIENTE_MODELO` pide `reproducir` (nunca la red)."""
    modelo = _importar("secopilot.ia.modelo")
    config_modulo = _importar("secopilot.config")
    if "SECOPILOT_CLIENTE_MODELO" in os.environ:
        config = config_modulo.Config()
    else:
        config = config_modulo.Config(cliente_modelo="reproducir")
    return modelo.crear_cliente_modelo(config)


def _cliente_simulado(respuestas: list[str | dict[str, Any]]) -> Any:
    """`ClienteSimulado` envuelto en `ClienteValidado`; la respuesta `RECHAZO` es una negativa del modelo."""
    modelo = _importar("secopilot.ia.modelo")

    class SimuladoQueRechaza(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
        def completar(self, peticion: Any, intento: int = 0) -> Any:
            cruda = super().completar(peticion, intento)
            if cruda.texto == RECHAZO:
                raise modelo.FalloModelo(
                    "rechazo",
                    prompt_id=peticion.prompt_id,
                    huella="SINT",
                    reintentos=intento,
                    tokens_entrada=cruda.tokens_entrada,
                    tokens_salida=cruda.tokens_salida,
                )
            return cruda

    return modelo.ClienteValidado(
        SimuladoQueRechaza(respuestas), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml"
    )


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria con `lectura` y `extraccion`; `request.param` es `"reproducir"` o las respuestas simuladas."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    param = request.param
    cliente = _cliente_reproductor() if param == "reproducir" else _cliente_simulado(param)
    parametros = inspect.signature(modulo.Contenedor.en_memoria).parameters
    if "cliente_modelo" in parametros:
        instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion"}, cliente_modelo=cliente)
    else:
        instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion"})
        instancia.cliente_modelo = cliente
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


def _pliego_s1() -> bytes:
    fabrica = _importar("tests.fabricas.pdf")
    if not hasattr(fabrica, "pliego_sint_s1"):
        pytest.fail("`tests.fabricas.pdf` debe ofrecer `pliego_sint_s1()` (extraer-requisitos, respuesta 4)")
    contenido: bytes = fabrica.pliego_sint_s1()
    return contenido


def _pliego(paginas: int, *lineas: str) -> bytes:
    contenido: bytes = _importar("tests.fabricas.pdf").pliego_sint(paginas, "\n".join(lineas))
    return contenido


def _ruta_docs(licitacion_id: str, *resto: str) -> str:
    return "/".join([f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", *resto])


def _extraer(cliente: Any, contenedor: Any, licitacion_id: str, pdf: bytes) -> str:
    """Sube el PDF, drena la cola (lectura y extracción) y devuelve el id del documento."""
    partes = [("archivos", ("SINT-pliego.pdf", pdf, "application/octet-stream"))]
    subida = cliente.post(_ruta_docs(licitacion_id), files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"
    cuerpo = subida.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    _importar("secopilot.trabajos.worker").drenar(contenedor)
    return str(guardado["id"])


def _documento(cliente: Any, licitacion_id: str, documento_id: str) -> dict[str, Any]:
    respuesta = cliente.get(_ruta_docs(licitacion_id))
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    for elemento in respuesta.json()["elementos"]:
        if str(elemento["id"]) == documento_id:
            doc: dict[str, Any] = elemento
            return doc
    pytest.fail(f"el listado no incluye el documento {documento_id}")


def _requisitos(cliente: Any, licitacion_id: str, documento_id: str | None = None) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limite": 100}
    if documento_id is not None:
        params["documento_id"] = documento_id
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params=params)
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    elementos: list[dict[str, Any]] = cuerpo["elementos"]
    assert cuerpo["total"] == len(elementos), "el total no coincide con los elementos (límite 100)"
    return elementos


def _normalizar(texto: str) -> str:
    """NFKC, ` | ` a espacio, minúsculas y espacios y saltos colapsados (design, respuesta 2)."""
    plano = unicodedata.normalize("NFKC", texto).replace(" | ", " ").lower()
    return re.sub(r"\s+", " ", plano).strip()


def _texto_de_pagina(cliente: Any, licitacion_id: str, documento_id: str, pagina: int) -> str:
    respuesta = cliente.get(_ruta_docs(licitacion_id, documento_id, "bloques"), params={"pagina": pagina})
    assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
    bloques = sorted(respuesta.json()["elementos"], key=lambda b: b["orden"])
    return _normalizar("\n".join(b["texto"] for b in bloques))


def _con_texto(propuestas: list[dict[str, Any]], texto: str) -> list[dict[str, Any]]:
    objetivo = _normalizar(texto)
    return [p for p in propuestas if _normalizar(p["texto_literal"]) == objetivo]


@pytest.mark.fr("FR-08")
@pytest.mark.scenario("extraer-requisitos:pliego-sintetico-extraido")
@pytest.mark.usa_modelo
@pytest.mark.parametrize("contenedor", ["reproducir"], indirect=True)
def test_pliego_sintetico_extraido(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']} ({doc.get('causa_fallo')})"
    propuestas = _requisitos(cliente_admin, licitacion_id, documento_id)
    assert propuestas, "la extracción no produjo propuestas"
    paginas: dict[int, str] = {}
    for propuesta in propuestas:
        assert propuesta["documento_id"] == documento_id
        assert propuesta["texto_literal"].strip()
        assert propuesta["tipo"] in TIPOS, f"tipo fuera del esquema: {propuesta['tipo']}"
        assert propuesta["categoria"] in CATEGORIAS, f"categoría fuera del esquema: {propuesta['categoria']}"
        pagina = propuesta["pagina"]
        assert pagina in {1, 2, 3}, f"página fuera del documento: {pagina}"
        if pagina not in paginas:
            paginas[pagina] = _texto_de_pagina(cliente_admin, licitacion_id, documento_id, pagina)
        assert _normalizar(propuesta["texto_literal"]) in paginas[pagina], (
            f"la cita no es subcadena de la página {pagina}: {propuesta['texto_literal']!r}"
        )


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("extraer-requisitos:requisitos-de-s1-11-presentes")
@pytest.mark.usa_modelo
@pytest.mark.parametrize("contenedor", ["reproducir"], indirect=True)
def test_requisitos_de_s1_11_presentes(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    propuestas = _requisitos(cliente_admin, licitacion_id, documento_id)
    existencia = _con_texto(propuestas, REQUISITO_EXISTENCIA)
    experiencia = _con_texto(propuestas, REQUISITO_EXPERIENCIA)
    assert existencia, "falta el requisito de existencia y representación legal"
    assert experiencia, "falta el requisito de experiencia"
    assert existencia[0]["pagina"] == 1
    assert experiencia[0]["pagina"] == 2


@pytest.mark.fr("FR-08")
@pytest.mark.scenario("extraer-requisitos:cita-no-verificada")
@pytest.mark.parametrize(
    "contenedor",
    [
        [
            {"requisitos": [_propuesta(LINEA_A, 1), _propuesta(LINEA_INVENTADA, 1)]},
            VACIA,
        ]
    ],
    indirect=True,
)
def test_cita_no_verificada(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego(2, LINEA_A, LINEA_B))
    propuestas = _requisitos(cliente_admin, licitacion_id, documento_id)
    assert [_normalizar(p["texto_literal"]) for p in propuestas] == [_normalizar(LINEA_A)]
    assert propuestas[0]["pagina"] == 1
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "procesado"
    assert doc["requisitos_descartados"] == 1


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("extraer-requisitos:tipo-o-categoria-fuera-del-esquema")
@pytest.mark.parametrize(
    "contenedor",
    [
        [
            {
                "requisitos": [
                    _propuesta(LINEA_A, 1),
                    _propuesta(LINEA_B, 1, tipo="inexistente"),
                    _propuesta(LINEA_C, 1, categoria=""),
                    _propuesta(LINEA_D, 1, categoria="inexistente"),
                ]
            },
            VACIA,
        ]
    ],
    indirect=True,
)
def test_tipo_o_categoria_fuera_del_esquema(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego(2, LINEA_A, LINEA_B, LINEA_C, LINEA_D))
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']}: la propuesta inválida no debe fallarlo"
    propuestas = _requisitos(cliente_admin, licitacion_id, documento_id)
    assert [_normalizar(p["texto_literal"]) for p in propuestas] == [_normalizar(LINEA_A)]
    assert all(p["tipo"] in TIPOS and p["categoria"] in CATEGORIAS for p in propuestas)
    assert doc["requisitos_descartados"] == 3


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("extraer-requisitos:salida-mal-formada-persistente")
@pytest.mark.parametrize("contenedor", [[MAL_FORMADA, MAL_FORMADA]], indirect=True)
def test_salida_mal_formada_persistente(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego(1, LINEA_A))
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "extraccion_fallida"
    assert doc["causa_fallo"], "el documento debe llevar la causa del fallo"
    assert "json_invalido" in doc["causa_fallo"] or "esquema_incumplido" in doc["causa_fallo"]
    assert _requisitos(cliente_admin, licitacion_id, documento_id) == []
    avance = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion_id}/avance")
    assert avance.status_code == 200, f"el avance devolvió {avance.status_code}"
    etapas = {e["etapa"]: e for e in avance.json()["etapas"]}
    assert "extraccion" in etapas, f"el avance no incluye la etapa extraccion: {sorted(etapas)}"
    extraccion = etapas["extraccion"]
    assert extraccion["fallido"] == 1
    assert extraccion["hecho"] == 0
    assert [f["unidad_id"] for f in extraccion["fallidos"]] == [documento_id]
    assert extraccion["fallidos"][0]["causa"], "el avance debe llevar la causa del trabajo fallido"


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("extraer-requisitos:pagina-rechazada-por-el-modelo")
@pytest.mark.parametrize(
    "contenedor",
    [[{"requisitos": [_propuesta(LINEA_A, 1)]}, RECHAZO, {"requisitos": [_propuesta(LINEA_C, 3)]}]],
    indirect=True,
)
def test_pagina_rechazada_por_el_modelo(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego(3, LINEA_A, LINEA_C))
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']} ({doc.get('causa_fallo')})"
    assert doc["paginas_sin_extraer"] == [2]
    propuestas = _requisitos(cliente_admin, licitacion_id, documento_id)
    assert sorted((p["pagina"], _normalizar(p["texto_literal"])) for p in propuestas) == [
        (1, _normalizar(LINEA_A)),
        (3, _normalizar(LINEA_C)),
    ]


@pytest.mark.fr("FR-08")
@pytest.mark.scenario("pruebas-pendientes-s1:cita-de-otra-pagina")
@pytest.mark.parametrize(
    ("contenedor", "citado", "pagina_del_texto"),
    [
        ([{"requisitos": [_propuesta(REQUISITO_EXPERIENCIA, 2)]}, VACIA, VACIA], REQUISITO_EXPERIENCIA, 2),
        ([{"requisitos": [_propuesta(REQUISITO_EXISTENCIA, 2)]}, VACIA, VACIA], REQUISITO_EXISTENCIA, 1),
    ],
    ids=["texto-de-la-pagina-citada", "texto-de-la-pagina-enviada"],
    indirect=["contenedor"],
)
def test_cita_de_otra_pagina(
    cliente_admin: Any, contenedor: Any, licitacion_id: str, citado: str, pagina_del_texto: int
) -> None:
    """La respuesta a la página 1 dice que su cita es de la 2: se descarta esté el texto en la 2 o en la 1."""
    documento_id = _extraer(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    for pagina in (1, 2):
        texto = _texto_de_pagina(cliente_admin, licitacion_id, documento_id, pagina)
        assert (_normalizar(citado) in texto) == (pagina == pagina_del_texto)
    assert _requisitos(cliente_admin, licitacion_id, documento_id) == []
    doc = _documento(cliente_admin, licitacion_id, documento_id)
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']} ({doc.get('causa_fallo')})"
    assert doc["requisitos_descartados"] == 1
