"""Aceptación de abrir una postulación y asociar evidencias (EBI-96, change `abrir-postulacion`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»).

Supuestos de interfaz que fija este archivo:
- El contenedor se construye con `etapas={"lectura", "extraccion", "validacion", "indexacion"}` y el helper
  `licitacion_publicada_s1` (conftest) deja publicada la licitación con dos requisitos activos (existencia y
  experiencia) y uno descartado (sembrado). El embebedor es el determinista, sin red. Ninguna prueba usa `usa_modelo`.
- `GET /api/v1/postulaciones` devuelve `{"elementos": [Postulacion], "total": n}`, como el resto de listados.
- `Postulacion` tiene exactamente las claves del design; cada entrada de `requisitos` tiene `requisito_id`,
  `texto_literal`, `tipo`, `categoria` y `evidencias`. Empieza con `evidencias: []` y `sin_evidencia` igual al número de
  requisitos activos sin evidencia.
- `PUT …/evidencias` devuelve 200 `{"documento_ids": [uuid]}`, la misma forma que el cuerpo (el design solo dice «la
  lista guardada»).
- El 409 `documento-no-vinculable` trae `estado` (el del documento) en el cuerpo del problema, al nivel de `type`.
- Los errores se identifican por el final de `type`, como en el resto de historias.
- Cerrar sesión es `DELETE /api/v1/sesion`.
"""

import importlib
from collections.abc import Callable
from typing import Any

import pytest

from tests.aceptacion.conftest import CLAVE_SINT_A, licitacion_publicada_s1
from tests.fabricas.pdf import REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11, REQUISITO_SEMBRADO_S1_07

RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
CLAVES_POSTULACION = {"id", "licitacion_id", "estado", "requisitos", "sin_evidencia"}
CLAVES_REQUISITO = {"requisito_id", "texto_literal", "tipo", "categoria", "evidencias"}
CODIGO_BORRADOR = "SINT-HUMO-001"
INEXISTENTE = "00000000-0000-4000-8000-0000000000ff"


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con lectura, extracción, validación e indexación; el helper pone el cliente simulado."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B
    from tests.rutas import RAIZ

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
        ia = importlib.import_module("secopilot.ia.modelo")
    except ImportError:
        return None
    cliente = ia.ClienteValidado(ia.ClienteSimulado([]), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml")
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion", "indexacion"})
    instancia.cliente_modelo = cliente
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


@pytest.fixture
def publicada(contenedor: Any, cliente_admin: Any) -> str:
    return licitacion_publicada_s1(contenedor, cliente_admin)


def _fabrica(nombre: str) -> bytes:
    try:
        modulo = importlib.import_module("tests.fabricas.pdf")
    except ImportError as error:
        pytest.fail(f"no se puede importar `tests.fabricas.pdf`: {error}")
    contenido: bytes = getattr(modulo, nombre)()
    return contenido


def _existencia() -> bytes:
    return _fabrica("certificado_existencia_sint_a")


def _experiencia() -> bytes:
    return _fabrica("certificado_experiencia_sint_a")


def _drenar(contenedor: Any) -> None:
    try:
        worker = importlib.import_module("secopilot.trabajos.worker")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.trabajos.worker`: {error}")
    worker.drenar(contenedor)


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _cargar(cliente: Any, *archivos: tuple[str, bytes]) -> dict[str, str]:
    """Carga al repositorio y devuelve `{nombre: id}`."""
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    respuesta = cliente.post(RUTA_REPOSITORIO, files=partes)
    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    return {str(g["nombre"]): str(g["id"]) for g in cuerpo["guardados"]}


def _repositorio(cliente: Any) -> dict[str, dict[str, Any]]:
    respuesta = cliente.get(RUTA_REPOSITORIO)
    assert respuesta.status_code == 200, f"el listado del repositorio devolvió {respuesta.status_code}"
    return {str(e["id"]): e for e in respuesta.json()["elementos"]}


def _requisito_ids(cliente: Any, licitacion_id: str) -> dict[str, str]:
    """`{texto normalizado: id}` de los requisitos que ve la empresa de la licitación."""
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    return {_normalizado(r["texto_literal"]): str(r["id"]) for r in respuesta.json()["elementos"]}


def _id_de_existencia(cliente: Any, licitacion_id: str) -> str:
    return _requisito_ids(cliente, licitacion_id)[_normalizado(REQUISITO_EXISTENCIA_S1_11)]


def _id_de_experiencia(cliente: Any, licitacion_id: str) -> str:
    return _requisito_ids(cliente, licitacion_id)[_normalizado(REQUISITO_EXPERIENCIA_S1_11)]


def _aplicar(cliente: Any, licitacion_id: str) -> Any:
    return cliente.post(RUTA_POSTULACIONES, json={"licitacion_id": licitacion_id})


def _postulacion(cliente: Any, licitacion_id: str) -> str:
    """Abre la postulación (201 o 200) y devuelve su id."""
    respuesta = _aplicar(cliente, licitacion_id)
    assert respuesta.status_code in (200, 201), f"aplicar devolvió {respuesta.status_code}"
    return str(respuesta.json()["id"])


def _leer(cliente: Any, postulacion_id: str) -> dict[str, Any]:
    respuesta = cliente.get(f"{RUTA_POSTULACIONES}/{postulacion_id}")
    assert respuesta.status_code == 200, f"el detalle de la postulación devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    return cuerpo


def _evidencias(cuerpo: dict[str, Any]) -> dict[str, list[str]]:
    """`{texto normalizado: [documento_id]}` de una `Postulacion`."""
    return {_normalizado(r["texto_literal"]): [str(d) for d in r["evidencias"]] for r in cuerpo["requisitos"]}


def _ruta_evidencias(postulacion_id: str, requisito_id: str) -> str:
    return f"{RUTA_POSTULACIONES}/{postulacion_id}/requisitos/{requisito_id}/evidencias"


def _vincular(cliente: Any, postulacion_id: str, requisito_id: str, documento_ids: list[str]) -> Any:
    return cliente.put(_ruta_evidencias(postulacion_id, requisito_id), json={"documento_ids": documento_ids})


def _subir(cliente: Any, postulacion_id: str, requisito_id: str, *archivos: tuple[str, bytes]) -> Any:
    partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
    return cliente.post(_ruta_evidencias(postulacion_id, requisito_id), files=partes)


def _problema(respuesta: Any, estado: int, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == estado, f"se esperaba {estado} `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _documento_procesado(cliente_sint_a: Any, contenedor: Any, nombre: str, contenido: bytes) -> str:
    """Carga un PDF al repositorio de `SINT-A`, drena la cola y comprueba que queda `procesado`."""
    documento_id = _cargar(cliente_sint_a, (nombre, contenido))[nombre]
    _drenar(contenedor)
    assert _repositorio(cliente_sint_a)[documento_id]["estado"] == "procesado"
    return documento_id


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:licitacion-publicada-en-el-catalogo")
def test_licitacion_publicada_en_el_catalogo(cliente_admin: Any, cliente_sint_a: Any, publicada: str) -> None:
    # Escenario ya cubierto por S1-08 (`publicar-licitacion`): puede nacer en verde.
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_BORRADOR})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    borrador = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_BORRADOR, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert borrador.status_code == 201, f"la creación del borrador devolvió {borrador.status_code}"

    catalogo = cliente_sint_a.get(RUTA_LICITACIONES)

    assert catalogo.status_code == 200, f"el catálogo devolvió {catalogo.status_code}"
    assert [str(e["id"]) for e in catalogo.json()["elementos"]] == [publicada]
    respuesta = cliente_sint_a.get(f"{RUTA_LICITACIONES}/{publicada}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200
    visibles = {_normalizado(r["texto_literal"]): r for r in respuesta.json()["elementos"]}
    assert set(visibles) == {_normalizado(REQUISITO_EXISTENCIA_S1_11), _normalizado(REQUISITO_EXPERIENCIA_S1_11)}
    assert _normalizado(REQUISITO_SEMBRADO_S1_07) not in visibles
    for requisito in visibles.values():
        assert requisito["documento_id"]
        assert requisito["pagina"] >= 1


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:aplicar-a-la-licitacion")
def test_aplicar_a_la_licitacion(cliente_sint_a: Any, publicada: str) -> None:
    respuesta = _aplicar(cliente_sint_a, publicada)

    assert respuesta.status_code == 201, f"aplicar devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert set(cuerpo) == CLAVES_POSTULACION
    assert cuerpo["licitacion_id"] == publicada
    assert cuerpo["estado"] == "borrador"
    assert cuerpo["id"]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:aplicar-a-la-licitacion")
def test_la_postulacion_trae_solo_los_requisitos_activos_sin_evidencia(cliente_sint_a: Any, publicada: str) -> None:
    respuesta = _aplicar(cliente_sint_a, publicada)
    assert respuesta.status_code == 201, f"aplicar devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()

    assert len(cuerpo["requisitos"]) == 2
    for requisito in cuerpo["requisitos"]:
        assert set(requisito) == CLAVES_REQUISITO
        assert requisito["evidencias"] == []
    ids = _requisito_ids(cliente_sint_a, publicada)
    assert {_normalizado(r["texto_literal"]): str(r["requisito_id"]) for r in cuerpo["requisitos"]} == ids
    assert cuerpo["sin_evidencia"] == 2
    listado = cliente_sint_a.get(RUTA_POSTULACIONES)
    assert listado.status_code == 200
    assert [e["id"] for e in listado.json()["elementos"]] == [cuerpo["id"]]
    assert listado.json()["total"] == 1


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:aplicar-a-la-licitacion")
def test_aplicar_a_una_licitacion_en_borrador_o_inexistente(cliente_admin: Any, cliente_sint_a: Any) -> None:
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_BORRADOR})
    assert consulta.status_code == 200
    borrador = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_BORRADOR, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert borrador.status_code == 201

    _problema(_aplicar(cliente_sint_a, str(borrador.json()["id"])), 404, "licitacion-no-encontrada")
    _problema(_aplicar(cliente_sint_a, INEXISTENTE), 404, "licitacion-no-encontrada")
    assert cliente_sint_a.get(RUTA_POSTULACIONES).json()["elementos"] == []


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:aplicar-otra-vez")
def test_aplicar_otra_vez(cliente_sint_a: Any, publicada: str) -> None:
    primera = _aplicar(cliente_sint_a, publicada)
    assert primera.status_code == 201, f"la primera vez devolvió {primera.status_code}"

    segunda = _aplicar(cliente_sint_a, publicada)

    assert segunda.status_code == 200, f"la segunda vez devolvió {segunda.status_code}"
    assert segunda.json()["id"] == primera.json()["id"]
    assert len(cliente_sint_a.get(RUTA_POSTULACIONES).json()["elementos"]) == 1


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("abrir-postulacion:aplicar-otra-vez")
def test_aplicar_otra_vez_conserva_las_evidencias(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    documento_id = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)
    assert _vincular(cliente_sint_a, postulacion_id, requisito_id, [documento_id]).status_code == 200

    otra = _aplicar(cliente_sint_a, publicada)

    assert otra.status_code == 200
    assert _evidencias(otra.json())[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == [documento_id]


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_asociar_un_documento_del_repositorio(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    documento_id = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)

    respuesta = _vincular(cliente_sint_a, postulacion_id, requisito_id, [documento_id])

    assert respuesta.status_code == 200, f"el PUT devolvió {respuesta.status_code}"
    assert respuesta.json() == {"documento_ids": [documento_id]}
    cuerpo = _leer(cliente_sint_a, postulacion_id)
    evidencias = _evidencias(cuerpo)
    assert evidencias[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == [documento_id]
    assert evidencias[_normalizado(REQUISITO_EXPERIENCIA_S1_11)] == []
    assert cuerpo["sin_evidencia"] == 1


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_vincular_otra_vez_el_mismo_documento_es_idempotente(
    cliente_sint_a: Any, contenedor: Any, publicada: str
) -> None:
    documento_id = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)
    assert _vincular(cliente_sint_a, postulacion_id, requisito_id, [documento_id]).status_code == 200

    repetida = _vincular(cliente_sint_a, postulacion_id, requisito_id, [documento_id])

    assert repetida.status_code == 200
    assert repetida.json() == {"documento_ids": [documento_id]}
    assert _evidencias(_leer(cliente_sint_a, postulacion_id))[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == [
        documento_id
    ]


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_vincular_un_segundo_documento_conserva_el_primero(
    cliente_sint_a: Any, contenedor: Any, publicada: str
) -> None:
    primero = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    segundo = _documento_procesado(cliente_sint_a, contenedor, "SINT-experiencia.pdf", _experiencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_experiencia(cliente_sint_a, publicada)
    assert _vincular(cliente_sint_a, postulacion_id, requisito_id, [primero]).status_code == 200

    respuesta = _vincular(cliente_sint_a, postulacion_id, requisito_id, [primero, segundo])

    assert respuesta.status_code == 200
    assert sorted(respuesta.json()["documento_ids"]) == sorted([primero, segundo])
    guardados = _evidencias(_leer(cliente_sint_a, postulacion_id))[_normalizado(REQUISITO_EXPERIENCIA_S1_11)]
    assert sorted(guardados) == sorted([primero, segundo])


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_un_documento_sin_procesar_no_se_vincula(cliente_sint_a: Any, publicada: str) -> None:
    documento_id = _cargar(cliente_sint_a, ("SINT-existencia.pdf", _existencia()))["SINT-existencia.pdf"]
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)

    respuesta = _vincular(cliente_sint_a, postulacion_id, requisito_id, [documento_id])

    cuerpo = _problema(respuesta, 409, "documento-no-vinculable")
    assert cuerpo["estado"] == "en_cola"
    assert _leer(cliente_sint_a, postulacion_id)["sin_evidencia"] == 2


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_no_se_puede_quitar_un_vinculo_existente(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    primero = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    segundo = _documento_procesado(cliente_sint_a, contenedor, "SINT-experiencia.pdf", _experiencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)
    assert _vincular(cliente_sint_a, postulacion_id, requisito_id, [primero]).status_code == 200

    _problema(_vincular(cliente_sint_a, postulacion_id, requisito_id, []), 409, "quitar-no-disponible")
    _problema(_vincular(cliente_sint_a, postulacion_id, requisito_id, [segundo]), 409, "quitar-no-disponible")

    esperado = [primero]
    assert _evidencias(_leer(cliente_sint_a, postulacion_id))[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == esperado


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:asociar-un-documento-del-repositorio")
def test_requisito_que_no_es_de_la_licitacion_o_no_esta_activo(
    cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, publicada: str
) -> None:
    documento_id = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    todos = cliente_admin.get(f"{RUTA_LICITACIONES}/{publicada}/requisitos", params={"limite": 100}).json()
    descartado = [r for r in todos["elementos"] if r["estado_revision"] == "descartado"]
    assert len(descartado) == 1, "el helper deja un requisito descartado"

    ajeno = _vincular(cliente_sint_a, postulacion_id, INEXISTENTE, [documento_id])
    inactivo = _vincular(cliente_sint_a, postulacion_id, str(descartado[0]["id"]), [documento_id])

    _problema(ajeno, 404, "requisito-no-encontrado")
    _problema(inactivo, 404, "requisito-no-encontrado")
    assert _leer(cliente_sint_a, postulacion_id)["sin_evidencia"] == 2


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:cargar-una-evidencia-nueva")
def test_cargar_una_evidencia_nueva(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_experiencia(cliente_sint_a, publicada)

    respuesta = _subir(cliente_sint_a, postulacion_id, requisito_id, ("SINT-experiencia.pdf", _experiencia()))

    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == []
    (guardado,) = cuerpo["guardados"]
    assert guardado["nombre"] == "SINT-experiencia.pdf"
    assert guardado["existente"] is False
    assert guardado["estado"] == "en_cola"
    assert guardado["huella_sha256"]
    documento_id = str(guardado["id"])
    # Se vincula al momento, aunque el documento siga en cola, y está en el repositorio.
    cuerpo_postulacion = _leer(cliente_sint_a, postulacion_id)
    assert _evidencias(cuerpo_postulacion)[_normalizado(REQUISITO_EXPERIENCIA_S1_11)] == [documento_id]
    assert cuerpo_postulacion["sin_evidencia"] == 1
    assert documento_id in _repositorio(cliente_sint_a)
    _drenar(contenedor)
    assert _repositorio(cliente_sint_a)[documento_id]["estado"] == "procesado"


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:cargar-una-evidencia-nueva")
def test_cargar_un_duplicado_del_repositorio_vincula_el_existente(cliente_sint_a: Any, publicada: str) -> None:
    existente_id = _cargar(cliente_sint_a, ("SINT-experiencia.pdf", _experiencia()))["SINT-experiencia.pdf"]
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_experiencia(cliente_sint_a, publicada)

    respuesta = _subir(cliente_sint_a, postulacion_id, requisito_id, ("SINT-otra-copia.pdf", _experiencia()))

    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == []
    (guardado,) = cuerpo["guardados"]
    assert str(guardado["id"]) == existente_id
    assert guardado["existente"] is True
    assert list(_repositorio(cliente_sint_a)) == [existente_id]
    evidencias = _evidencias(_leer(cliente_sint_a, postulacion_id))
    assert evidencias[_normalizado(REQUISITO_EXPERIENCIA_S1_11)] == [existente_id]


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:cargar-una-evidencia-nueva")
def test_cargar_un_archivo_que_no_es_pdf_se_rechaza_y_no_se_vincula(cliente_sint_a: Any, publicada: str) -> None:
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_experiencia(cliente_sint_a, publicada)

    respuesta = _subir(cliente_sint_a, postulacion_id, requisito_id, ("SINT-no-es-pdf.txt", b"SINT texto plano"))

    assert respuesta.status_code == 201, f"la carga devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["guardados"] == []
    assert [r["nombre"] for r in cuerpo["rechazados"]] == ["SINT-no-es-pdf.txt"]
    assert _leer(cliente_sint_a, postulacion_id)["sin_evidencia"] == 2
    assert _repositorio(cliente_sint_a) == {}


@pytest.mark.fr("FR-31")
@pytest.mark.scenario("abrir-postulacion:postulacion-reabierta")
def test_postulacion_reabierta(
    cliente_sint_a: Any, nuevo_cliente: Callable[[], Any], contenedor: Any, publicada: str
) -> None:
    existencia = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)
    assert _vincular(cliente_sint_a, postulacion_id, requisito_id, [existencia]).status_code == 200
    subida = _subir(
        cliente_sint_a,
        postulacion_id,
        _id_de_experiencia(cliente_sint_a, publicada),
        ("SINT-experiencia.pdf", _experiencia()),
    )
    assert subida.status_code == 201
    experiencia = str(subida.json()["guardados"][0]["id"])
    assert cliente_sint_a.delete("/api/v1/sesion").status_code == 204

    nuevo = nuevo_cliente()
    entrada = nuevo.post("/api/v1/sesion", json={"usuario": "SINT-A", "clave": CLAVE_SINT_A})
    assert entrada.status_code == 200, f"el nuevo inicio de sesión devolvió {entrada.status_code}"
    cuerpo = _leer(nuevo, postulacion_id)

    evidencias = _evidencias(cuerpo)
    assert evidencias[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == [existencia]
    assert evidencias[_normalizado(REQUISITO_EXPERIENCIA_S1_11)] == [experiencia]
    assert cuerpo["sin_evidencia"] == 0
    assert _aplicar(nuevo, publicada).json()["id"] == postulacion_id


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("abrir-postulacion:dos-empresas-en-la-misma-licitacion")
def test_dos_empresas_en_la_misma_licitacion(
    cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, publicada: str
) -> None:
    existencia = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    de_a = _postulacion(cliente_sint_a, publicada)
    assert (
        _vincular(cliente_sint_a, de_a, _id_de_existencia(cliente_sint_a, publicada), [existencia]).status_code == 200
    )
    de_b = _postulacion(cliente_sint_b, publicada)
    assert de_b != de_a

    ajena = cliente_sint_b.get(f"{RUTA_POSTULACIONES}/{de_a}")

    _problema(ajena, 404, "postulacion-no-encontrada")
    listado = cliente_sint_b.get(RUTA_POSTULACIONES)
    assert listado.status_code == 200
    assert [e["id"] for e in listado.json()["elementos"]] == [de_b]
    assert listado.json()["total"] == 1
    assert _evidencias(_leer(cliente_sint_b, de_b))[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == []
    assert _evidencias(_leer(cliente_sint_a, de_a))[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == [existencia]


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("abrir-postulacion:dos-empresas-en-la-misma-licitacion")
def test_otra_empresa_no_vincula_ni_carga_en_una_postulacion_ajena(
    cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, publicada: str
) -> None:
    existencia_de_a = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    de_a = _postulacion(cliente_sint_a, publicada)
    requisito_id = _id_de_existencia(cliente_sint_a, publicada)
    propio = _documento_procesado(cliente_sint_b, contenedor, "SINT-experiencia.pdf", _experiencia())

    vinculo = _vincular(cliente_sint_b, de_a, requisito_id, [propio])
    carga = _subir(cliente_sint_b, de_a, requisito_id, ("SINT-otro.pdf", _existencia() + b"SINT-b"))
    vinculo_ajeno = _vincular(cliente_sint_b, de_a, requisito_id, [existencia_de_a])

    for respuesta in (vinculo, carga, vinculo_ajeno):
        _problema(respuesta, 404, "postulacion-no-encontrada")
    assert _evidencias(_leer(cliente_sint_a, de_a))[_normalizado(REQUISITO_EXISTENCIA_S1_11)] == []
    assert list(_repositorio(cliente_sint_b)) == [propio]


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("abrir-postulacion:dos-empresas-en-la-misma-licitacion")
def test_administracion_no_usa_las_rutas_de_postulaciones(cliente_admin: Any, publicada: str) -> None:
    requisito = "/requisitos/" + INEXISTENTE + "/evidencias"
    respuestas = [
        cliente_admin.post(RUTA_POSTULACIONES, json={"licitacion_id": publicada}),
        cliente_admin.get(RUTA_POSTULACIONES),
        cliente_admin.get(f"{RUTA_POSTULACIONES}/{INEXISTENTE}"),
        cliente_admin.put(f"{RUTA_POSTULACIONES}/{INEXISTENTE}{requisito}", json={"documento_ids": []}),
        cliente_admin.post(
            f"{RUTA_POSTULACIONES}/{INEXISTENTE}{requisito}",
            files=[("archivos", ("SINT-x.pdf", b"SINT", "application/octet-stream"))],
        ),
    ]
    for respuesta in respuestas:
        _problema(respuesta, 403, "perfil-no-autorizado")


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("abrir-postulacion:documento-de-otra-empresa")
def test_documento_de_otra_empresa(cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, publicada: str) -> None:
    de_a = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    postulacion_id = _postulacion(cliente_sint_b, publicada)
    requisito_id = _id_de_existencia(cliente_sint_b, publicada)

    respuesta = _vincular(cliente_sint_b, postulacion_id, requisito_id, [de_a])

    _problema(respuesta, 404, "documento-no-encontrado")
    cuerpo = _leer(cliente_sint_b, postulacion_id)
    assert all(lista == [] for lista in _evidencias(cuerpo).values())
    assert cuerpo["sin_evidencia"] == 2


@pytest.mark.fr("FR-27")
@pytest.mark.scenario("abrir-postulacion:documento-de-otra-empresa")
def test_un_documento_ajeno_entre_otros_validos_no_guarda_ninguno(
    cliente_sint_a: Any, cliente_sint_b: Any, contenedor: Any, publicada: str
) -> None:
    de_a = _documento_procesado(cliente_sint_a, contenedor, "SINT-existencia.pdf", _existencia())
    propio = _documento_procesado(cliente_sint_b, contenedor, "SINT-experiencia.pdf", _experiencia())
    postulacion_id = _postulacion(cliente_sint_b, publicada)
    requisito_id = _id_de_existencia(cliente_sint_b, publicada)

    mezcla = _vincular(cliente_sint_b, postulacion_id, requisito_id, [propio, de_a])
    inexistente = _vincular(cliente_sint_b, postulacion_id, requisito_id, [propio, INEXISTENTE])

    _problema(mezcla, 404, "documento-no-encontrado")
    _problema(inexistente, 404, "documento-no-encontrado")
    cuerpo = _leer(cliente_sint_b, postulacion_id)
    assert all(lista == [] for lista in _evidencias(cuerpo).values())
    assert cuerpo["sin_evidencia"] == 2
