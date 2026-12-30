"""Aceptación de resolver pendientes y publicar (EBI-75, change `publicar-licitacion`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»).

Supuestos de interfaz que fija este archivo:
- El contenedor se construye con `etapas={"lectura", "extraccion", "validacion"}` y el helper
  `licitacion_con_requisitos` (conftest) le asigna `cliente_modelo`; se lee al ejecutar cada trabajo.
- `PATCH .../requisitos/{id}` con `{"accion": "confirmar"}` o `{"accion": "descartar", "motivo": str}` devuelve el
  `Requisito` con `estado_revision` `confirmado` o `descartado`, `decidido_por` (el `cuenta_id` de quien decide, como
  texto), `decidido_en` (fecha con zona) y `motivo_descarte`.
- `contenedor.almacen_cuentas.cuenta_por_usuario("admin").id` es el `cuenta_id` esperado en `decidido_por`.
- `POST .../requisitos/confirmar-pendientes` → 200 `{"confirmados": n}`; `POST .../publicar` → 200 `Licitacion`.
- Los problemas 409 tienen `type` terminado en `/transicion-no-valida`, `/publicacion-no-permitida` o
  `/licitacion-publicada`; el de publicación trae `condiciones_incumplidas` en el cuerpo, en el orden del design.
- La condición de «ningún documento» se llama `sin_documentos_vigentes` (spec; el design dice `sin_documentos`: lo
  resuelve una persona). Está en la constante `SIN_DOCUMENTOS`.
- Con la licitación publicada manda `licitacion-publicada` sobre `transicion-no-valida`.
- Un requisito que no es del administrador viene con `decidido_por`, `motivo_revision` y `motivo_descarte` a `null`.
"""

import importlib
import inspect
from datetime import datetime
from typing import Any

import pytest

from tests.aceptacion.conftest import licitacion_con_requisitos
from tests.fabricas.pdf import REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11, REQUISITO_SEMBRADO_S1_07
from tests.rutas import RAIZ

RUTA_LICITACIONES = "/api/v1/licitaciones"
VALIDADO = "validado_automaticamente"
PENDIENTE = "pendiente_revision"
CONFIRMADO = "confirmado"
DESCARTADO = "descartado"
SIN_DOCUMENTOS = "sin_documentos_vigentes"
EN_PROCESO = "documentos_en_proceso"
CON_PENDIENTES = "requisitos_pendientes"
MOTIVO = "SINT el requisito no aplica a esta contratación"
INEXISTENTE = "00000000-0000-4000-8000-0000000000ff"


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con lectura, extracción y validación; el helper pone el cliente simulado."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
        ia = importlib.import_module("secopilot.ia.modelo")
    except ImportError:
        return None
    cliente = ia.ClienteValidado(ia.ClienteSimulado([]), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml")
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
def id_admin(contenedor: Any) -> str:
    registro = contenedor.almacen_cuentas.cuenta_por_usuario("admin")
    return str(registro.id)


def _borrador(cliente: Any) -> str:
    consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": "CO1.NTC.10633812"})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    url = consulta.json()["fichas"][0]["url"]
    creada = cliente.post(RUTA_LICITACIONES, json={"codigo": "CO1.NTC.10633812", "url_proceso": url})
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _adjuntar(cliente: Any, licitacion_id: str, pdf: bytes, nombre: str = "SINT-otro.pdf") -> Any:
    partes = [("archivos", (nombre, pdf, "application/octet-stream"))]
    return cliente.post(f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", files=partes)


def _pliego_extra() -> bytes:
    contenido: bytes = importlib.import_module("tests.fabricas.pdf").pliego_sint(
        1, "SINT El proponente debe presentar el RUT actualizado."
    )
    return contenido


def _requisitos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


def _con_texto(requisitos: list[dict[str, Any]], texto: str) -> dict[str, Any]:
    halladas = [r for r in requisitos if " ".join(r["texto_literal"].split()) == " ".join(texto.split())]
    assert len(halladas) == 1, f"debe haber un requisito con el texto {texto!r}, hay {len(halladas)}"
    return halladas[0]


def _por_estado(cliente: Any, licitacion_id: str) -> dict[str, str]:
    return {r["texto_literal"]: r["estado_revision"] for r in _requisitos(cliente, licitacion_id)}


def _ruta_requisito(licitacion_id: str, requisito_id: str) -> str:
    return f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/{requisito_id}"


def _confirmar(cliente: Any, licitacion_id: str, requisito_id: str) -> Any:
    return cliente.patch(_ruta_requisito(licitacion_id, requisito_id), json={"accion": "confirmar"})


def _descartar(cliente: Any, licitacion_id: str, requisito_id: str, **cuerpo: Any) -> Any:
    return cliente.patch(_ruta_requisito(licitacion_id, requisito_id), json={"accion": "descartar", **cuerpo})


def _confirmar_pendientes(cliente: Any, licitacion_id: str) -> Any:
    return cliente.post(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/confirmar-pendientes")


def _publicar(cliente: Any, licitacion_id: str) -> Any:
    return cliente.post(f"{RUTA_LICITACIONES}/{licitacion_id}/publicar")


def _licitacion(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}")
    assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _instantanea(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    documentos = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/documentos")
    assert documentos.status_code == 200
    return {
        "licitacion": _licitacion(cliente, licitacion_id),
        "requisitos": _requisitos(cliente, licitacion_id),
        "documentos": documentos.json(),
    }


def _esperar_conflicto(respuesta: Any, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == 409, f"se esperaba 409 `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _condiciones(respuesta: Any) -> list[str]:
    cuerpo = _esperar_conflicto(respuesta, "publicacion-no-permitida")
    condiciones: list[str] = cuerpo["condiciones_incumplidas"]
    return condiciones


def _con_fecha_y_zona(valor: Any) -> None:
    assert isinstance(valor, str), f"`decidido_en` debe ser una fecha, no {valor!r}"
    assert datetime.fromisoformat(valor).tzinfo is not None, f"`decidido_en` sin zona: {valor}"


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicar-licitacion:confirmar-uno")
def test_confirmar_uno(cliente_admin: Any, contenedor: Any, id_admin: str) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    pendiente = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)
    assert pendiente["estado_revision"] == PENDIENTE

    respuesta = _confirmar(cliente_admin, licitacion_id, pendiente["id"])

    assert respuesta.status_code == 200, f"el PATCH devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["id"] == pendiente["id"]
    assert cuerpo["estado_revision"] == CONFIRMADO
    assert cuerpo["decidido_por"] == id_admin
    _con_fecha_y_zona(cuerpo["decidido_en"])
    relectura = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)
    assert relectura["estado_revision"] == CONFIRMADO
    assert relectura["decidido_por"] == id_admin


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicar-licitacion:confirmar-uno")
def test_confirmar_lo_que_no_esta_pendiente(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    requisitos = _requisitos(cliente_admin, licitacion_id)
    pendiente = _con_texto(requisitos, REQUISITO_EXISTENCIA_S1_11)
    validado = _con_texto(requisitos, REQUISITO_EXPERIENCIA_S1_11)
    assert _confirmar(cliente_admin, licitacion_id, pendiente["id"]).status_code == 200

    _esperar_conflicto(_confirmar(cliente_admin, licitacion_id, pendiente["id"]), "transicion-no-valida")
    _esperar_conflicto(_descartar(cliente_admin, licitacion_id, pendiente["id"], motivo=MOTIVO), "transicion-no-valida")
    _esperar_conflicto(_confirmar(cliente_admin, licitacion_id, validado["id"]), "transicion-no-valida")
    _esperar_conflicto(_descartar(cliente_admin, licitacion_id, validado["id"], motivo=MOTIVO), "transicion-no-valida")
    estados = _por_estado(cliente_admin, licitacion_id)
    assert estados[REQUISITO_EXISTENCIA_S1_11] == CONFIRMADO
    assert estados[REQUISITO_EXPERIENCIA_S1_11] == VALIDADO


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicar-licitacion:confirmar-uno")
def test_confirmar_un_requisito_inexistente(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    respuesta = _confirmar(cliente_admin, licitacion_id, INEXISTENTE)
    assert respuesta.status_code == 404, f"el PATCH inexistente devolvió {respuesta.status_code}"
    assert respuesta.json()["type"].endswith("/requisito-no-encontrado")


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicar-licitacion:confirmar-todos-los-pendientes")
def test_confirmar_todos_los_pendientes(cliente_admin: Any, contenedor: Any, id_admin: str) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, False, False])
    requisitos = _requisitos(cliente_admin, licitacion_id)
    descartado = _con_texto(requisitos, REQUISITO_SEMBRADO_S1_07)
    assert _descartar(cliente_admin, licitacion_id, descartado["id"], motivo=MOTIVO).status_code == 200

    respuesta = _confirmar_pendientes(cliente_admin, licitacion_id)

    assert respuesta.status_code == 200, f"confirmar-pendientes devolvió {respuesta.status_code}"
    assert respuesta.json() == {"confirmados": 2}
    estados = _por_estado(cliente_admin, licitacion_id)
    assert estados[REQUISITO_EXISTENCIA_S1_11] == CONFIRMADO
    assert estados[REQUISITO_EXPERIENCIA_S1_11] == CONFIRMADO
    assert estados[REQUISITO_SEMBRADO_S1_07] == DESCARTADO
    confirmados = [r for r in _requisitos(cliente_admin, licitacion_id) if r["estado_revision"] == CONFIRMADO]
    assert [r["decidido_por"] for r in confirmados] == [id_admin, id_admin]
    for r in confirmados:
        _con_fecha_y_zona(r["decidido_en"])


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicar-licitacion:confirmar-todos-los-pendientes")
def test_confirmar_pendientes_solo_cambia_los_pendientes(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, False])
    primera = _confirmar_pendientes(cliente_admin, licitacion_id)
    assert primera.status_code == 200
    assert primera.json() == {"confirmados": 2}
    estados = _por_estado(cliente_admin, licitacion_id)
    assert estados[REQUISITO_EXISTENCIA_S1_11] == VALIDADO
    segunda = _confirmar_pendientes(cliente_admin, licitacion_id)
    assert segunda.status_code == 200
    assert segunda.json() == {"confirmados": 0}


@pytest.mark.fr("FR-09")
@pytest.mark.scenario("publicar-licitacion:descartar-sin-motivo")
@pytest.mark.parametrize("cuerpo", [{}, {"motivo": ""}, {"motivo": "   "}], ids=["ausente", "vacio", "espacios"])
def test_descartar_sin_motivo(cliente_admin: Any, contenedor: Any, cuerpo: dict[str, Any]) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    pendiente = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)

    respuesta = _descartar(cliente_admin, licitacion_id, pendiente["id"], **cuerpo)

    assert respuesta.status_code == 422, f"descartar sin motivo devolvió {respuesta.status_code}"
    relectura = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)
    assert relectura["estado_revision"] == PENDIENTE
    assert relectura["decidido_por"] is None
    assert relectura["motivo_descarte"] is None


@pytest.mark.fr("FR-09")
@pytest.mark.scenario("publicar-licitacion:descartar-con-motivo")
def test_descartar_con_motivo(cliente_admin: Any, contenedor: Any, id_admin: str) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    pendiente = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)

    respuesta = _descartar(cliente_admin, licitacion_id, pendiente["id"], motivo=MOTIVO)

    assert respuesta.status_code == 200, f"descartar devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["estado_revision"] == DESCARTADO
    assert cuerpo["motivo_descarte"] == MOTIVO
    assert cuerpo["decidido_por"] == id_admin
    _con_fecha_y_zona(cuerpo["decidido_en"])
    conservado = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)
    assert conservado["estado_revision"] == DESCARTADO
    assert conservado["motivo_descarte"] == MOTIVO
    assert _confirmar_pendientes(cliente_admin, licitacion_id).json() == {"confirmados": 0}
    assert _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)["estado_revision"] == (
        DESCARTADO
    )


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicar-con-pendientes")
@pytest.mark.scenario("clasificar-documentos:publicar-con-pendientes")
@pytest.mark.scenario("precedencia-documentos:publicar-con-pendientes")
def test_publicar_con_pendientes(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, True])

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert _condiciones(respuesta) == [CON_PENDIENTES]
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicar-con-documentos-en-proceso")
@pytest.mark.scenario("clasificar-documentos:publicar-con-documentos-en-proceso")
@pytest.mark.scenario("precedencia-documentos:publicar-con-documentos-en-proceso")
def test_publicar_con_documentos_en_proceso(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, True])
    subida = _adjuntar(cliente_admin, licitacion_id, _pliego_extra())
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert _condiciones(respuesta) == [EN_PROCESO]
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicar-con-documentos-en-proceso")
def test_publicar_con_varias_condiciones_en_el_orden_fijo(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, True])
    assert _adjuntar(cliente_admin, licitacion_id, _pliego_extra()).status_code == 201

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert _condiciones(respuesta) == [EN_PROCESO, CON_PENDIENTES]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicar-sin-documentos")
@pytest.mark.scenario("clasificar-documentos:publicar-sin-documentos")
@pytest.mark.scenario("precedencia-documentos:publicar-sin-documentos")
def test_publicar_sin_documentos(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = _borrador(cliente_admin)

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert _condiciones(respuesta) == [SIN_DOCUMENTOS]
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicacion-correcta")
def test_publicacion_correcta(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, True])
    pendiente = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXPERIENCIA_S1_11)
    assert _descartar(cliente_admin, licitacion_id, pendiente["id"], motivo=MOTIVO).status_code == 200

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert respuesta.status_code == 200, f"publicar devolvió {respuesta.status_code}"
    assert respuesta.json()["estado"] == "publicada"
    assert respuesta.json()["publicada_en"] is not None
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "publicada"
    listado = cliente_sint_a.get(RUTA_LICITACIONES)
    assert listado.status_code == 200
    assert licitacion_id in [str(item["id"]) for item in listado.json()["elementos"]]
    vistos = _requisitos(cliente_sint_a, licitacion_id)
    assert sorted(r["texto_literal"] for r in vistos) == sorted([REQUISITO_EXISTENCIA_S1_11, REQUISITO_SEMBRADO_S1_07])
    assert {r["estado_revision"] for r in vistos} == {VALIDADO}


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:publicacion-correcta")
def test_empresa_no_ve_descartados_ni_datos_de_la_decision(
    cliente_admin: Any, cliente_sint_a: Any, contenedor: Any
) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, False])
    requisitos = _requisitos(cliente_admin, licitacion_id)
    confirmado = _con_texto(requisitos, REQUISITO_EXPERIENCIA_S1_11)
    descartado = _con_texto(requisitos, REQUISITO_SEMBRADO_S1_07)
    assert _confirmar(cliente_admin, licitacion_id, confirmado["id"]).status_code == 200
    assert _descartar(cliente_admin, licitacion_id, descartado["id"], motivo=MOTIVO).status_code == 200
    assert _publicar(cliente_admin, licitacion_id).status_code == 200

    vistos = _requisitos(cliente_sint_a, licitacion_id)

    assert sorted(r["estado_revision"] for r in vistos) == [CONFIRMADO, VALIDADO]
    assert REQUISITO_SEMBRADO_S1_07 not in [r["texto_literal"] for r in vistos]
    for requisito in vistos:
        for campo in ("decidido_por", "motivo_revision", "motivo_descarte"):
            assert campo in requisito, f"el requisito debe traer `{campo}` (a null para una empresa)"
            assert requisito[campo] is None, f"una empresa no debe recibir `{campo}`"
    en_admin = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_SEMBRADO_S1_07)
    assert en_admin["estado_revision"] == DESCARTADO


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:solo-lectura-tras-publicar")
def test_solo_lectura_tras_publicar(cliente_admin: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, True])
    assert _publicar(cliente_admin, licitacion_id).status_code == 200
    antes = _instantanea(cliente_admin, licitacion_id)
    requisito = antes["requisitos"][0]

    _esperar_conflicto(_adjuntar(cliente_admin, licitacion_id, _pliego_extra()), "licitacion-publicada")
    _esperar_conflicto(_confirmar(cliente_admin, licitacion_id, requisito["id"]), "licitacion-publicada")
    _esperar_conflicto(_descartar(cliente_admin, licitacion_id, requisito["id"], motivo=MOTIVO), "licitacion-publicada")
    _esperar_conflicto(_confirmar_pendientes(cliente_admin, licitacion_id), "licitacion-publicada")
    _esperar_conflicto(_publicar(cliente_admin, licitacion_id), "licitacion-publicada")

    assert _instantanea(cliente_admin, licitacion_id) == antes


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicar-licitacion:solo-lectura-tras-publicar")
def test_la_empresa_no_resuelve_ni_publica(cliente_admin: Any, cliente_sint_a: Any, contenedor: Any) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[False, True, True])
    pendiente = _con_texto(_requisitos(cliente_admin, licitacion_id), REQUISITO_EXISTENCIA_S1_11)
    antes = _instantanea(cliente_admin, licitacion_id)

    assert _confirmar(cliente_sint_a, licitacion_id, pendiente["id"]).status_code == 403
    assert _descartar(cliente_sint_a, licitacion_id, pendiente["id"], motivo=MOTIVO).status_code == 403
    assert _confirmar_pendientes(cliente_sint_a, licitacion_id).status_code == 403
    assert _publicar(cliente_sint_a, licitacion_id).status_code == 403

    assert _instantanea(cliente_admin, licitacion_id) == antes
