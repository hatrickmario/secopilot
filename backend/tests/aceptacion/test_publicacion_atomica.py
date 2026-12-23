"""Aceptación de publicar y escribir en un borrador de forma atómica (EBI-141, change `publicacion-atomica`).

Caja negra sobre `design.md` (`## Public interface`, «Costuras para las pruebas de aceptación» y «Respuestas de la
lectura en frío»). Las carreras se provocan sin hilos: se envuelve un método de un almacén del `contenedor` en memoria,
la envoltura actúa una sola vez, antes de delegar en la original, y dentro llama a los servicios. La operación de fuera
va por la API.

Supuestos de interfaz que fija este archivo:
- La decisión sobre un requisito es `servicios.requisitos.resolver_requisito` (el design la llama `decidir_requisito`);
  con `motivo_descarte` descarta y sin él confirma.
- «Publicar primero, decidir después» envuelve `contenedor.licitaciones.anotar_cambio`, no `requisitos.decidir`: con
  el requisito todavía pendiente, la publicación no puede terminar dentro de `decidir`. Dentro, otra sesión confirma
  los pendientes y publica, antes de que la decisión de fuera anote su cambio.
"""

import importlib
import io
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.aceptacion.conftest import (
    CLAVE_ADMIN,
    CLAVE_SINT_A,
    EMPRESA_SINT_A,
    licitacion_con_requisitos,
    licitacion_publicada_s1,
)
from tests.fabricas.pdf import (
    REQUISITO_EXISTENCIA_S1_11,
    REQUISITO_EXPERIENCIA_S1_11,
    certificado_existencia_sint_a,
    pliego_sint,
)
from tests.rutas import RAIZ

RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
CAMBIOS = "cambios_concurrentes"
MOTIVO = "SINT el requisito no aplica a esta contratación"
DECISIONES = ["confirmar", "descartar", "confirmar_pendientes"]


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con lectura, extracción, validación e indexación; el helper pone el cliente simulado."""
    modulo = importlib.import_module("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion", "indexacion"})
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    return instancia


def _servicio(nombre: str) -> Any:
    return importlib.import_module(f"secopilot.servicios.{nombre}")


def _valor(x: Any) -> Any:
    return getattr(x, "value", x)


def _trabajos(contenedor: Any, licitacion_id: str) -> list[Any]:
    ambito = importlib.import_module("secopilot.dominio.trabajos").Ambito.licitacion
    encontrados: list[Any] = contenedor.trabajos.listar_ambito_global(ambito, uuid.UUID(licitacion_id))
    return encontrados


def _duenos(contenedor: Any, licitacion_id: str) -> tuple[Any, Any]:
    """`(owner_id, cuenta_id)` con los que administración llama a los servicios de esta licitación."""
    owner_id = _trabajos(contenedor, licitacion_id)[0].owner_id
    return owner_id, contenedor.almacen_cuentas.cuenta_por_usuario("admin").id


def _publicar_por_servicio(contenedor: Any, licitacion_id: str) -> None:
    owner_id, _ = _duenos(contenedor, licitacion_id)
    _servicio("publicacion").publicar_licitacion(contenedor, uuid.UUID(licitacion_id), owner_id=owner_id)


def _adjuntar_por_servicio(contenedor: Any, licitacion_id: str, contenido: bytes) -> None:
    owner_id, _ = _duenos(contenedor, licitacion_id)
    documentos = _servicio("documentos")
    archivo = documentos.ArchivoSubido("SINT-adenda.pdf", io.BytesIO(contenido))
    documentos.adjuntar(contenedor, uuid.UUID(licitacion_id), [archivo], owner_id=owner_id)


def _decidir_por_servicio(contenedor: Any, licitacion_id: str, decision: str, requisito_id: str) -> None:
    owner_id, cuenta_id = _duenos(contenedor, licitacion_id)
    requisitos = _servicio("requisitos")
    if decision == "confirmar_pendientes":
        requisitos.confirmar_pendientes(contenedor, uuid.UUID(licitacion_id), owner_id=owner_id, cuenta_id=cuenta_id)
        return
    requisitos.resolver_requisito(
        contenedor,
        uuid.UUID(licitacion_id),
        uuid.UUID(requisito_id),
        owner_id=owner_id,
        cuenta_id=cuenta_id,
        motivo_descarte=MOTIVO if decision == "descartar" else None,
    )


def _decidir_por_api(cliente: Any, licitacion_id: str, decision: str, requisito_id: str) -> Any:
    base = f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos"
    if decision == "confirmar_pendientes":
        return cliente.post(f"{base}/confirmar-pendientes")
    cuerpo = {"accion": decision, "motivo": MOTIVO} if decision == "descartar" else {"accion": decision}
    return cliente.patch(f"{base}/{requisito_id}", json=cuerpo)


def _publicar(cliente: Any, licitacion_id: str) -> Any:
    return cliente.post(f"{RUTA_LICITACIONES}/{licitacion_id}/publicar")


def _adjuntar(cliente: Any, licitacion_id: str, contenido: bytes) -> Any:
    partes = [("archivos", ("SINT-adenda.pdf", contenido, "application/octet-stream"))]
    return cliente.post(f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", files=partes)


def _adenda() -> bytes:
    return pliego_sint(1, "SINT adenda que llega mientras se publica")


def _get(cliente: Any, ruta: str, **kwargs: Any) -> Any:
    respuesta = cliente.get(ruta, **kwargs)
    assert respuesta.status_code == 200, f"GET {ruta} devolvió {respuesta.status_code}"
    return respuesta.json()


def _licitacion(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    cuerpo: dict[str, Any] = _get(cliente, f"{RUTA_LICITACIONES}/{licitacion_id}")
    return cuerpo


def _requisitos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    ruta = f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos"
    elementos: list[dict[str, Any]] = _get(cliente, ruta, params={"limite": 100})["elementos"]
    return sorted(elementos, key=lambda r: str(r["id"]))


def _documentos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    elementos: list[dict[str, Any]] = _get(cliente, f"{RUTA_LICITACIONES}/{licitacion_id}/documentos")["elementos"]
    return elementos


def _instantanea(cliente: Any, contenedor: Any, licitacion_id: str) -> dict[str, Any]:
    return {
        "licitacion": _licitacion(cliente, licitacion_id),
        "requisitos": _requisitos(cliente, licitacion_id),
        "documentos": _documentos(cliente, licitacion_id),
        "trabajos": sorted(str(t.id) for t in _trabajos(contenedor, licitacion_id)),
        "objetos": contenedor.objetos.claves(),
    }


def _con_pendiente(contenedor: Any, cliente_admin: Any) -> tuple[str, str]:
    """Borrador con un único requisito pendiente (el de experiencia); devuelve `(licitacion_id, requisito_id)`."""
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, False, True])
    pendientes = [r for r in _requisitos(cliente_admin, licitacion_id) if r["estado_revision"] == "pendiente_revision"]
    assert [" ".join(r["texto_literal"].split()) for r in pendientes] == [REQUISITO_EXPERIENCIA_S1_11]
    return licitacion_id, str(pendientes[0]["id"])


def _antes_de(monkeypatch: pytest.MonkeyPatch, objeto: Any, metodo: str, accion: Callable[[], None]) -> list[str]:
    """Envuelve `objeto.metodo`: la primera vez ejecuta `accion` antes de delegar. Devuelve la marca de que actuó."""
    assert hasattr(objeto, metodo), f"`{type(objeto).__name__}` debe tener `{metodo}` (design, «Public interface»)"
    original: Callable[..., Any] = getattr(objeto, metodo)
    actuaciones: list[str] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not actuaciones:
            actuaciones.append(metodo)
            accion()
        return original(*args, **kwargs)

    monkeypatch.setattr(objeto, metodo, envoltura)
    return actuaciones


def _esperar_conflicto(respuesta: Any, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == 409, f"se esperaba 409 `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _esperar_cambios_concurrentes(respuesta: Any) -> None:
    cuerpo = _esperar_conflicto(respuesta, "publicacion-no-permitida")
    assert cuerpo["condiciones_incumplidas"] == [CAMBIOS]


def _publicar_antes_de_adjuntar(
    cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, Any, dict[str, Any]]:
    """La licitación se publica cuando la subida va a guardar el objeto.

    Devuelve `(licitacion_id, respuesta de la subida, instantánea justo después de publicar)`.
    """
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, True])
    al_publicar: dict[str, Any] = {}

    def publicar() -> None:
        _publicar_por_servicio(contenedor, licitacion_id)
        al_publicar.update(_instantanea(cliente_admin, contenedor, licitacion_id))

    actuaciones = _antes_de(monkeypatch, contenedor.objetos, "guardar", publicar)
    respuesta = _adjuntar(cliente_admin, licitacion_id, _adenda())
    assert actuaciones, "la subida debe guardar su objeto con `objetos.guardar`"
    return licitacion_id, respuesta, al_publicar


def _publicar_antes_de_decidir(
    cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch, decision: str
) -> tuple[str, Any, dict[str, Any]]:
    """Otra sesión confirma los pendientes y publica antes de que la decisión de fuera anote su cambio."""
    licitacion_id, requisito_id = _con_pendiente(contenedor, cliente_admin)
    al_publicar: dict[str, Any] = {}

    def publicar() -> None:
        _decidir_por_servicio(contenedor, licitacion_id, "confirmar_pendientes", requisito_id)
        _publicar_por_servicio(contenedor, licitacion_id)
        al_publicar.update(_instantanea(cliente_admin, contenedor, licitacion_id))

    actuaciones = _antes_de(monkeypatch, contenedor.licitaciones, "anotar_cambio", publicar)
    respuesta = _decidir_por_api(cliente_admin, licitacion_id, decision, requisito_id)
    assert actuaciones, "la decisión debe anotar el cambio con `licitaciones.anotar_cambio`"
    return licitacion_id, respuesta, al_publicar


def _decidir_durante_la_publicacion(
    cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch, decision: str
) -> tuple[str, str, Any]:
    """Otra sesión decide el único pendiente entre la comprobación y el paso a `publicada`."""
    licitacion_id, requisito_id = _con_pendiente(contenedor, cliente_admin)
    actuaciones = _antes_de(
        monkeypatch,
        contenedor.requisitos,
        "pendientes",
        lambda: _decidir_por_servicio(contenedor, licitacion_id, decision, requisito_id),
    )
    respuesta = _publicar(cliente_admin, licitacion_id)
    assert actuaciones, "`publicar` debe consultar `requisitos.pendientes`"
    return licitacion_id, requisito_id, respuesta


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicacion-atomica:documento-adjuntado-mientras-se-publica")
def test_documento_adjuntado_mientras_se_publica(
    cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    licitacion_id = licitacion_con_requisitos(contenedor, cliente_admin, validaciones=[True, True, True])
    antes = len(_documentos(cliente_admin, licitacion_id))
    actuaciones = _antes_de(
        monkeypatch,
        contenedor.requisitos,
        "pendientes",
        lambda: _adjuntar_por_servicio(contenedor, licitacion_id, _adenda()),
    )

    respuesta = _publicar(cliente_admin, licitacion_id)

    assert actuaciones, "`publicar` debe consultar `requisitos.pendientes`"
    _esperar_cambios_concurrentes(respuesta)
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "borrador"
    assert len(_documentos(cliente_admin, licitacion_id)) == antes + 1, "el documento queda en el borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicacion-atomica:publicacion-terminada-durante-una-subida")
def test_publicacion_terminada_durante_una_subida(
    cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    licitacion_id, respuesta, al_publicar = _publicar_antes_de_adjuntar(cliente_admin, contenedor, monkeypatch)

    _esperar_conflicto(respuesta, "licitacion-publicada")
    despues = _instantanea(cliente_admin, contenedor, licitacion_id)
    assert despues["licitacion"]["estado"] == "publicada"
    assert despues["documentos"] == al_publicar["documentos"], "no debe quedar la fila del documento"
    assert despues["objetos"] == al_publicar["objetos"], "no debe quedar el objeto en S3"
    assert despues["trabajos"] == al_publicar["trabajos"], "no debe quedar el trabajo `lectura`"


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicacion-atomica:decision-sobre-un-requisito-mientras-se-publica")
@pytest.mark.parametrize("decision", DECISIONES)
def test_la_decision_se_guarda_y_la_publicacion_se_rechaza(
    decision: str, cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    licitacion_id, requisito_id, respuesta = _decidir_durante_la_publicacion(
        cliente_admin, contenedor, monkeypatch, decision
    )

    _esperar_cambios_concurrentes(respuesta)
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "borrador"
    esperado = "descartado" if decision == "descartar" else "confirmado"
    decidido = next(r for r in _requisitos(cliente_admin, licitacion_id) if r["id"] == requisito_id)
    assert decidido["estado_revision"] == esperado


@pytest.mark.fr("FR-20")
@pytest.mark.scenario("publicacion-atomica:decision-sobre-un-requisito-mientras-se-publica")
@pytest.mark.parametrize("decision", DECISIONES)
def test_la_publicacion_termina_y_la_decision_no_se_guarda(
    decision: str, cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    licitacion_id, respuesta, al_publicar = _publicar_antes_de_decidir(cliente_admin, contenedor, monkeypatch, decision)

    _esperar_conflicto(respuesta, "licitacion-publicada")
    assert _licitacion(cliente_admin, licitacion_id)["estado"] == "publicada"
    assert _requisitos(cliente_admin, licitacion_id) == al_publicar["requisitos"]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicacion-atomica:nada-posterior-a-la-publicacion")
@pytest.mark.parametrize("carrera", ["subida", "decision_primero", "publicacion_primero"])
def test_nada_posterior_a_la_publicacion(
    carrera: str, cliente_admin: Any, contenedor: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    if carrera == "subida":
        licitacion_id, _, al_publicar = _publicar_antes_de_adjuntar(cliente_admin, contenedor, monkeypatch)
    elif carrera == "publicacion_primero":
        licitacion_id, _, al_publicar = _publicar_antes_de_decidir(cliente_admin, contenedor, monkeypatch, "descartar")
    else:
        licitacion_id, _, rechazo = _decidir_durante_la_publicacion(cliente_admin, contenedor, monkeypatch, "confirmar")
        _esperar_cambios_concurrentes(rechazo)
        publicada = _publicar(cliente_admin, licitacion_id)
        assert publicada.status_code == 200, f"la segunda publicación devolvió {publicada.status_code}"
        al_publicar = _instantanea(cliente_admin, contenedor, licitacion_id)

    final = _instantanea(cliente_admin, contenedor, licitacion_id)

    assert final["licitacion"]["estado"] == "publicada"
    publicada_en = _en_utc(datetime.fromisoformat(final["licitacion"]["publicada_en"]))
    assert final["documentos"] == al_publicar["documentos"], "hay documentos posteriores a la publicación"
    assert final["requisitos"] == al_publicar["requisitos"], "hay decisiones posteriores a la publicación"
    assert final["trabajos"] == al_publicar["trabajos"], "hay trabajos posteriores a la publicación"
    for requisito in final["requisitos"]:
        if requisito["decidido_en"] is not None:
            assert _en_utc(datetime.fromisoformat(requisito["decidido_en"])) <= publicada_en
    for trabajo in _trabajos(contenedor, licitacion_id):
        assert _en_utc(trabajo.creado_en) <= publicada_en, f"trabajo {trabajo.etapa} posterior a la publicación"


def _en_utc(fecha: datetime) -> datetime:
    """El almacén en memoria puede guardar fechas sin zona: son UTC."""
    return fecha if fecha.tzinfo is not None else fecha.replace(tzinfo=UTC)


def _publicada_con_evidencia(contenedor: Any, cliente_admin: Any, cliente_sint_a: Any) -> tuple[str, str]:
    """Publicada de S1 con una postulación de `SINT-A` y una evidencia; devuelve `(licitacion_id, postulacion_id)`."""
    licitacion_id = licitacion_publicada_s1(contenedor, cliente_admin)
    partes = [("archivos", ("SINT-existencia.pdf", certificado_existencia_sint_a(), "application/octet-stream"))]
    carga = cliente_sint_a.post("/api/v1/repositorio/documentos", files=partes)
    assert carga.status_code == 201, f"la carga devolvió {carga.status_code}"
    documento_id = str(carga.json()["guardados"][0]["id"])
    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
    abierta = cliente_sint_a.post(RUTA_POSTULACIONES, json={"licitacion_id": licitacion_id})
    assert abierta.status_code == 201, f"aplicar devolvió {abierta.status_code}"
    postulacion_id = str(abierta.json()["id"])
    for requisito in abierta.json()["requisitos"]:
        ruta = f"{RUTA_POSTULACIONES}/{postulacion_id}/requisitos/{requisito['requisito_id']}/evidencias"
        vinculada = cliente_sint_a.put(ruta, json={"documento_ids": [documento_id]})
        assert vinculada.status_code == 200, f"vincular devolvió {vinculada.status_code}"
    return licitacion_id, postulacion_id


def _modelo_simulado(contenedor: Any, respuestas: list[Any]) -> None:
    modelo = importlib.import_module("secopilot.ia.modelo")
    contenedor.cliente_modelo = modelo.ClienteValidado(
        modelo.ClienteSimulado(respuestas), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml"
    )


@pytest.mark.fr("FR-01")
@pytest.mark.scenario("publicacion-atomica:extraccion-sobre-una-licitacion-publicada")
@pytest.mark.parametrize("etapa", ["extraccion", "validacion"])
def test_extraccion_sobre_una_licitacion_publicada(
    etapa: str, cliente_admin: Any, cliente_sint_a: Any, contenedor: Any
) -> None:
    licitacion_id, postulacion_id = _publicada_con_evidencia(contenedor, cliente_admin, cliente_sint_a)
    requisitos = _requisitos(cliente_admin, licitacion_id)
    postulacion = _get(cliente_sint_a, f"{RUTA_POSTULACIONES}/{postulacion_id}")
    anteriores = _trabajos(contenedor, licitacion_id)
    modelo_de = next(t for t in anteriores if _valor(t.etapa) == etapa)
    if etapa == "extraccion":
        # Una extracción que solo encuentra el primer requisito: reescribir borraría los demás.
        uno = {"texto_literal": REQUISITO_EXISTENCIA_S1_11, "pagina": 1, "tipo": "habilitante"}
        _modelo_simulado(
            contenedor,
            [{"requisitos": [{**uno, "categoria": "documental"}]}, {"requisitos": []}, {"requisitos": []}],
        )
    else:
        _modelo_simulado(contenedor, [{"respalda": False, "motivo": "SINT ahora dudoso"}] * 3)
    nuevo = importlib.import_module("secopilot.dominio.trabajos").NuevoTrabajo(
        tipo_propietario=modelo_de.tipo_propietario,
        owner_id=modelo_de.owner_id,
        ambito=modelo_de.ambito,
        ambito_id=modelo_de.ambito_id,
        etapa=modelo_de.etapa,
        unidad_id=modelo_de.unidad_id,
        version_prompt=modelo_de.version_prompt,
        version_ambito=modelo_de.version_ambito + 1,
    )
    trabajo_id = contenedor.trabajos.encolar(nuevo)
    assert trabajo_id not in [t.id for t in anteriores], "el trabajo encolado debe ser nuevo"

    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)

    assert _requisitos(cliente_admin, licitacion_id) == requisitos, "la publicada reescribió sus requisitos"
    assert _get(cliente_sint_a, f"{RUTA_POSTULACIONES}/{postulacion_id}") == postulacion
    assert _valor(contenedor.trabajos.obtener(trabajo_id).estado) == "hecho"
    assert len(_trabajos(contenedor, licitacion_id)) == len(anteriores) + 1, "no debe encolar trabajos siguientes"
