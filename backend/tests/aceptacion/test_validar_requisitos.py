"""Aceptación de la validación de requisitos (EBI-72, change `validar-requisitos`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»):
se adjunta el PDF por la API, se drena la cola con un contenedor de `etapas={"lectura", "extraccion", "validacion"}`
y se consulta `GET /requisitos`, `GET /requisitos/{id}` y la ejecución de la licitación.

Supuestos de interfaz que fija este archivo:
- `Contenedor.en_memoria(etapas=..., cliente_modelo=...)` acepta un `ClienteValidado` ya construido (como en
  `test_extraer_requisitos.py`). Si el parámetro no existe, se asigna a `contenedor.cliente_modelo`.
- `ClienteSimulado` responde en orden: una respuesta por página de extracción (`{"requisitos": [...]}`) y después
  una por requisito de validación (`{"respalda": bool, "motivo": str}`), en el orden de aparición de los
  requisitos en el documento. Una salida mal formada consume dos respuestas (el intento y su único reintento).
- Cada requisito trae `estado_revision` (`validado_automaticamente` | `pendiente_revision`), `motivo_revision`
  (el motivo del agente, o «validación fallida» si el modelo falla) y `fragmento_citado`.
- `fragmento_citado` es el texto de tres bloques de la página unidos con `\\n`: el bloque donde empieza la cita,
  el anterior y el siguiente (solo los que existan en el borde). Los bloques salen de `GET .../bloques`.
- `GET /licitaciones/{id}/requisitos/{requisito_id}` devuelve el `Requisito` con `documento_id`, `documento_nombre`,
  `texto_literal`, `pagina`, `fragmento_citado` y `estado_revision`; si no existe, 404 `requisito-no-encontrado`
  (problema con `type` terminado en `/requisito-no-encontrado`).
- `GET .../requisitos?estado_revision=pendiente_revision` filtra y su `total` cuenta solo los filtrados.
- `Ejecucion.etapas[]` trae `por_estado` (`{"validado_automaticamente": n, "pendiente_revision": n}`) en la etapa
  `validacion` y `null` en las demás.
- En un fallo del modelo el trabajo de `validacion` queda `fallido` en el avance (`fallidos[].unidad_id` es el
  requisito) y el documento sigue `procesado`.
- Los escenarios con `usa_modelo` usan `crear_cliente_modelo(Config())` y reproducen `backend/tests/grabaciones`;
  seguirán en rojo hasta que una persona grabe (`make grabar`).
"""

import importlib
import inspect
import os
import re
import unicodedata
from typing import Any

import pytest

from tests.fabricas.pdf import REQUISITO_SEMBRADO_S1_07
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
VALIDADO = "validado_automaticamente"
PENDIENTE = "pendiente_revision"
REQUISITO_EXISTENCIA = (
    "El proponente debe aportar el certificado de existencia y representación legal, en el que conste que su "
    "objeto social le permite ejecutar el objeto del contrato y que la duración de la sociedad no es inferior al "
    "plazo del contrato y un año más."
)
REQUISITO_EXPERIENCIA = (
    "El proponente debe acreditar experiencia con máximo tres (3) contratos terminados cuyo objeto esté "
    "relacionado con el desarrollo o el mantenimiento de software."
)

LINEA_A = "SINT El proponente debe presentar la garantia de seriedad de la oferta."
LINEA_B = "SINT El proponente debe aportar el registro mercantil vigente."
LINEA_C = "SINT El proponente debe acreditar la capacidad financiera minima."
MAL_FORMADA = "SINT esto no es JSON {"
MOTIVO_NO = "SINT el fragmento no dice si la visita técnica es habilitante o ponderable"
MOTIVO_SI = "SINT el fragmento contiene la exigencia con sus condiciones"


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _propuesta(texto: str, pagina: int, tipo: str = "habilitante", categoria: str = "documental") -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": pagina, "tipo": tipo, "categoria": categoria}


def _veredicto(respalda: bool, motivo: str = MOTIVO_SI) -> dict[str, Any]:
    return {"respalda": respalda, "motivo": motivo}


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
    modelo = _importar("secopilot.ia.modelo")
    return modelo.ClienteValidado(
        modelo.ClienteSimulado(respuestas), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml"
    )


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria con lectura, extracción y validación; `request.param` es `"reproducir"` o las respuestas."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    param = request.param
    cliente = _cliente_reproductor() if param == "reproducir" else _cliente_simulado(param)
    etapas = {"lectura", "extraccion", "validacion"}
    parametros = inspect.signature(modulo.Contenedor.en_memoria).parameters
    if "cliente_modelo" in parametros:
        instancia = modulo.Contenedor.en_memoria(etapas=etapas, cliente_modelo=cliente)
    else:
        instancia = modulo.Contenedor.en_memoria(etapas=etapas)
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


def _validar(cliente: Any, contenedor: Any, licitacion_id: str, pdf: bytes) -> str:
    """Sube el PDF, drena la cola (lectura, extracción y validación) y devuelve el id del documento."""
    partes = [("archivos", ("SINT-pliego.pdf", pdf, "application/octet-stream"))]
    subida = cliente.post(_ruta_docs(licitacion_id), files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"
    cuerpo = subida.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    _importar("secopilot.trabajos.worker").drenar(contenedor)
    return str(guardado["id"])


def _requisitos(cliente: Any, licitacion_id: str, **params: Any) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100, **params})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _normalizar(texto: str) -> str:
    plano = unicodedata.normalize("NFKC", texto).replace(" | ", " ").lower()
    return re.sub(r"\s+", " ", plano).strip()


def _con_texto(propuestas: list[dict[str, Any]], texto: str) -> dict[str, Any]:
    objetivo = _normalizar(texto)
    halladas = [p for p in propuestas if _normalizar(p["texto_literal"]) == objetivo]
    assert len(halladas) == 1, f"debe haber una propuesta con el texto {texto!r}, hay {len(halladas)}"
    return halladas[0]


def _detalle(cliente: Any, licitacion_id: str, requisito_id: str) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/{requisito_id}")
    assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _fragmento_esperado(cliente: Any, licitacion_id: str, documento_id: str, propuesta: dict[str, Any]) -> str:
    """Bloque donde empieza la cita, el anterior y el siguiente de su página, unidos con `\\n`."""
    respuesta = cliente.get(_ruta_docs(licitacion_id, documento_id, "bloques"), params={"pagina": propuesta["pagina"]})
    assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
    bloques = sorted(respuesta.json()["elementos"], key=lambda b: b["orden"])
    inicio = _normalizar(propuesta["texto_literal"])[:20]
    donde = [i for i, b in enumerate(bloques) if inicio in _normalizar(b["texto"])]
    assert donde, "ningún bloque de la página contiene el inicio de la cita"
    i = donde[0]
    return "\n".join(b["texto"] for b in bloques[max(0, i - 1) : i + 2])


def _ejecucion(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    detalle = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}")
    assert detalle.status_code == 200
    ejecucion_id = detalle.json().get("ultima_ejecucion_id")
    assert ejecucion_id, "la licitación debe traer `ultima_ejecucion_id` tras terminar la ejecución"
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/ejecuciones/{ejecucion_id}")
    assert respuesta.status_code == 200, f"la ejecución devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _tres_lineas(contenedor: Any, cliente: Any, licitacion_id: str) -> tuple[str, list[dict[str, Any]]]:
    """Pliego de una página con tres requisitos; el modelo valida el primero y rechaza los otros dos."""
    documento_id = _validar(cliente, contenedor, licitacion_id, _pliego(1, LINEA_A, LINEA_B, LINEA_C))
    return documento_id, _requisitos(cliente, licitacion_id)["elementos"]


RESPUESTAS_TRES = [
    {"requisitos": [_propuesta(LINEA_A, 1), _propuesta(LINEA_B, 1), _propuesta(LINEA_C, 1)]},
    _veredicto(True),
    _veredicto(False, MOTIVO_NO),
    _veredicto(False, MOTIVO_NO),
]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:propuesta-respaldada")
@pytest.mark.usa_modelo
@pytest.mark.parametrize("contenedor", ["reproducir"], indirect=True)
def test_propuesta_respaldada(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _validar(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    propuestas = _requisitos(cliente_admin, licitacion_id)["elementos"]
    assert propuestas, "la extracción no produjo propuestas"
    for propuesta in propuestas:
        assert propuesta["estado_revision"] in {VALIDADO, PENDIENTE}, f"estado: {propuesta['estado_revision']}"
        assert propuesta["motivo_revision"], "toda propuesta lleva el motivo de su estado"
    existencia = _con_texto(propuestas, REQUISITO_EXISTENCIA)
    assert existencia["estado_revision"] == VALIDADO
    assert existencia["motivo_revision"]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:propuesta-no-respaldada")
@pytest.mark.parametrize(
    "contenedor",
    [
        [
            {"requisitos": [_propuesta(REQUISITO_EXISTENCIA, 1)]},
            {"requisitos": [_propuesta(REQUISITO_EXPERIENCIA, 2)]},
            {"requisitos": [_propuesta(REQUISITO_SEMBRADO_S1_07, 3)]},
            _veredicto(True),
            _veredicto(True),
            _veredicto(False, MOTIVO_NO),
        ]
    ],
    indirect=True,
)
def test_propuesta_no_respaldada(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _validar(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    propuestas = _requisitos(cliente_admin, licitacion_id)["elementos"]
    assert len(propuestas) == 3
    sembrada = _con_texto(propuestas, REQUISITO_SEMBRADO_S1_07)
    assert sembrada["estado_revision"] == PENDIENTE
    assert sembrada["motivo_revision"] == MOTIVO_NO
    for texto in (REQUISITO_EXISTENCIA, REQUISITO_EXPERIENCIA):
        otra = _con_texto(propuestas, texto)
        assert otra["estado_revision"] == VALIDADO
        assert otra["motivo_revision"] == MOTIVO_SI


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:fallo-del-modelo")
@pytest.mark.parametrize(
    "contenedor", [[{"requisitos": [_propuesta(LINEA_A, 1)]}, MAL_FORMADA, MAL_FORMADA]], indirect=True
)
def test_fallo_del_modelo(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _validar(cliente_admin, contenedor, licitacion_id, _pliego(1, LINEA_A))
    (propuesta,) = _requisitos(cliente_admin, licitacion_id)["elementos"]
    assert propuesta["estado_revision"] == PENDIENTE, "un fallo del modelo nunca valida"
    assert propuesta["motivo_revision"] == "validación fallida"
    listado = cliente_admin.get(_ruta_docs(licitacion_id))
    assert listado.status_code == 200
    (doc,) = [d for d in listado.json()["elementos"] if str(d["id"]) == documento_id]
    assert doc["estado"] == "procesado", f"el documento quedó {doc['estado']}: la validación no lo cambia"
    avance = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion_id}/avance")
    assert avance.status_code == 200, f"el avance devolvió {avance.status_code}"
    etapas = {e["etapa"]: e for e in avance.json()["etapas"]}
    assert "validacion" in etapas, f"el avance no incluye la etapa validacion: {sorted(etapas)}"
    validacion = etapas["validacion"]
    assert validacion["fallido"] == 1
    assert validacion["hecho"] == 0
    assert [f["unidad_id"] for f in validacion["fallidos"]] == [propuesta["id"]]
    assert validacion["fallidos"][0]["causa"], "el avance debe llevar la causa del trabajo fallido"


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:detalle-de-la-propuesta")
@pytest.mark.parametrize("contenedor", [RESPUESTAS_TRES], indirect=True)
def test_detalle_de_la_propuesta(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id, propuestas = _tres_lineas(contenedor, cliente_admin, licitacion_id)
    validada = _con_texto(propuestas, LINEA_A)
    detalle = _detalle(cliente_admin, licitacion_id, validada["id"])
    assert detalle["id"] == validada["id"]
    assert detalle["documento_id"] == documento_id
    assert detalle["documento_nombre"] == "SINT-pliego.pdf"
    assert _normalizar(detalle["texto_literal"]) == _normalizar(LINEA_A)
    assert detalle["pagina"] == 1
    assert detalle["estado_revision"] == VALIDADO
    assert detalle["motivo_revision"] == MOTIVO_SI
    assert detalle["fragmento_citado"] == _fragmento_esperado(cliente_admin, licitacion_id, documento_id, detalle)
    assert _normalizar(LINEA_A) in _normalizar(detalle["fragmento_citado"])


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:detalle-de-la-propuesta")
@pytest.mark.parametrize(
    "contenedor",
    [
        [
            {"requisitos": [_propuesta(REQUISITO_EXISTENCIA, 1)]},
            {"requisitos": []},
            {"requisitos": [_propuesta(REQUISITO_SEMBRADO_S1_07, 3)]},
            _veredicto(True),
            _veredicto(True),
        ]
    ],
    indirect=True,
)
def test_fragmento_citado_en_el_borde_de_la_pagina(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento_id = _validar(cliente_admin, contenedor, licitacion_id, _pliego_s1())
    propuestas = _requisitos(cliente_admin, licitacion_id)["elementos"]
    for texto in (REQUISITO_EXISTENCIA, REQUISITO_SEMBRADO_S1_07):
        propuesta = _con_texto(propuestas, texto)
        detalle = _detalle(cliente_admin, licitacion_id, propuesta["id"])
        esperado = _fragmento_esperado(cliente_admin, licitacion_id, documento_id, detalle)
        assert detalle["fragmento_citado"] == esperado
        assert detalle["fragmento_citado"].strip(), "el fragmento citado no puede quedar vacío"


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:detalle-de-la-propuesta")
@pytest.mark.parametrize("contenedor", [RESPUESTAS_TRES], indirect=True)
def test_detalle_de_un_requisito_inexistente(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _tres_lineas(contenedor, cliente_admin, licitacion_id)
    inexistente = "00000000-0000-4000-8000-0000000000ff"
    respuesta = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/{inexistente}")
    assert respuesta.status_code == 404, f"el detalle inexistente devolvió {respuesta.status_code}"
    assert respuesta.json()["type"].endswith("/requisito-no-encontrado")


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:filtro-de-pendientes")
@pytest.mark.parametrize("contenedor", [RESPUESTAS_TRES], indirect=True)
def test_filtro_de_pendientes(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _tres_lineas(contenedor, cliente_admin, licitacion_id)
    pendientes = _requisitos(cliente_admin, licitacion_id, estado_revision=PENDIENTE)
    assert pendientes["total"] == 2
    assert sorted(_normalizar(p["texto_literal"]) for p in pendientes["elementos"]) == sorted(
        [_normalizar(LINEA_B), _normalizar(LINEA_C)]
    )
    assert all(p["estado_revision"] == PENDIENTE for p in pendientes["elementos"])
    validados = _requisitos(cliente_admin, licitacion_id, estado_revision=VALIDADO)
    assert validados["total"] == 1
    assert [_normalizar(p["texto_literal"]) for p in validados["elementos"]] == [_normalizar(LINEA_A)]
    todos = _requisitos(cliente_admin, licitacion_id)
    assert todos["total"] == 3


@pytest.mark.fr("FR-30")
@pytest.mark.scenario("validar-requisitos:recuento-por-estado")
@pytest.mark.parametrize("contenedor", [RESPUESTAS_TRES], indirect=True)
def test_recuento_por_estado(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    _tres_lineas(contenedor, cliente_admin, licitacion_id)
    registro = _ejecucion(cliente_admin, licitacion_id)
    etapas = {e["etapa"]: e for e in registro["etapas"]}
    assert "validacion" in etapas, f"la ejecución no registra la etapa validacion: {sorted(etapas)}"
    assert etapas["validacion"]["por_estado"] == {VALIDADO: 1, PENDIENTE: 2}
    assert etapas["validacion"]["elementos"] == 3
    for nombre, etapa in etapas.items():
        if nombre != "validacion":
            assert "por_estado" in etapa, f"la etapa {nombre} debe traer `por_estado` (null)"
            assert etapa["por_estado"] is None, f"la etapa {nombre} no tiene recuento por estado"
