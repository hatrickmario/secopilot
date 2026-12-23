"""Aceptación de la valoración de dos requisitos (EBI-132, change `valorar-requisitos`).

Caja negra sobre la interfaz pública de `design.md` y sus «Respuestas de la lectura en frío»: se publica la
licitación de `pliego_sint_s1()`, `SINT-A` vincula evidencias, confirma, se drena la cola y se lee
`GET /postulaciones/{id}/resultados`.

Supuestos de interfaz que fija este archivo, además de los del design:
- `contenedor.valorador = ValoradorModelo(ReordenadorDeterminista())` (`secopilot.servicios.valorador`,
  `secopilot.ia.reordenador`). Los módulos se importan dentro de la prueba; si aún no existen, el contenedor conserva
  `ValoradorFijo({})` y la prueba falla por aserción (el resultado queda `no_analizado`).
- Sin `usa_modelo`, la extracción y la validación del pliego se preparan con `ClienteSimulado` (como
  `licitacion_publicada_s1`, pero con la categoría `experiencia` en el requisito de experiencia, que el helper común no
  fija), y la valoración usa un cliente propio.
- Con `usa_modelo` (EBI-145, change `valoracion-extraccion-real`), la licitación se publica con
  `_licitacion_publicada_grabada`: la extracción y la validación se reproducen siempre de `backend/tests/grabaciones`,
  también en `make grabar`, y solo la valoración usa el cliente del entorno. Así la petición de valoración es la misma
  que hace el recorrido de empresa de G3.
- Cada requisito con evidencias hace una sola llamada con `prompt_id="valoracion"`. Los fragmentos de evidencia van
  en el mensaje de usuario como `<evidencia id="E1" pagina="1">texto</evidencia>`, con etiquetas por posición `E1` a
  `E6`; ni el `documento_id` ni ningún UUID entran en la petición (la huella de la grabación sería inestable).
- La salida del modelo es la del design (`estado_propuesto`, `explicacion`, `cita_requisito`, `cita_evidencia`,
  `confianza`, `subcondiciones`). En la API `relacionado` pasa a `cumple`, `no_relacionado` a `no_cumple` e
  `indeterminado` a `incierto`; las citas salen como `{documento_id, pagina, texto}`.
- Una cita no verificada (texto que no es subcadena del fragmento citado, o `fragmento_id` inexistente) deja
  `cita_evidencia` en `null`; `cumple`, `no_cumple` y `insuficiente` pasan a `incierto` con el motivo
  «cita no verificada». Una subcondición con la cita no verificada queda `incierto` y con `cita` `null`.
- La experiencia queda siempre `incierto` con el motivo «faltan subcondiciones por valorar».
- Con 8 documentos vinculados (más de 6 fragmentos) la petición lleva exactamente los 6 fragmentos de la empresa,
  etiquetados `E1` a `E6`.
- Los escenarios con `usa_modelo` siguen en rojo mientras falte la grabación de su valoración (`make grabar`).
"""

import importlib
import json
import os
import re
from collections.abc import Callable
from typing import Any

import pytest

from secopilot.ia.modelo import ClienteSimulado, ClienteValidado, Cruda, PeticionModelo
from tests.fabricas.pdf import (
    OBJETO_CONTRATO_SINT_C_001,
    OBJETO_SOCIAL_SINT_A,
    REQUISITO_EXISTENCIA_S1_11,
    REQUISITO_EXPERIENCIA_S1_11,
    REQUISITO_SEMBRADO_S1_07,
    certificado_existencia_sint_a,
    certificado_experiencia_sint_a,
    pliego_sint,
    pliego_sint_s1,
)
from tests.rutas import RAIZ

RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
CODIGO_DEMO = "CO1.NTC.10633812"
MOTIVO_CITA = "cita no verificada"
MOTIVO_EXPERIENCIA = "faltan subcondiciones por valorar"
ESTADOS_VALORADOS = {"cumple", "no_cumple", "insuficiente", "incierto"}
CLAVES_CITA = {"documento_id", "pagina", "texto"}
PATRON_EVIDENCIA = re.compile(r'<evidencia id="([^"]+)" pagina="(\d+)">(.*?)</evidencia>', re.DOTALL)
PATRON_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
MARCA_DISTRACTOR = "SINT-DISTRACTOR-77"


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


TEXTO_EXISTENCIA = _normalizado(f"SINT-A certificado de existencia {OBJETO_SOCIAL_SINT_A} Pagina 1 de 1")
TEXTOS_EXPERIENCIA = [
    _normalizado(f"SINT-A certificado de experiencia Contrato SINT-C-001 {OBJETO_CONTRATO_SINT_C_001} Pagina {n} de 3")
    for n in (1, 3)
]
AGUJA_EXISTENCIA = OBJETO_SOCIAL_SINT_A[:40]
AGUJA_EXPERIENCIA = OBJETO_CONTRATO_SINT_C_001[:40]


# --- Contenedor y clientes del modelo ---------------------------------------------------------------------------


def _validado(crudo: Any) -> ClienteValidado:
    return ClienteValidado(crudo, concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml")


def _cliente_reproductor() -> Any:
    """`crear_cliente_modelo(Config())`; sin `SECOPILOT_CLIENTE_MODELO` pide `reproducir` (nunca la red)."""
    try:
        modelo = importlib.import_module("secopilot.ia.modelo")
        config_modulo = importlib.import_module("secopilot.config")
    except ImportError as error:
        pytest.fail(f"no se puede importar el cliente del modelo: {error}")
    config = (
        config_modulo.Config()
        if "SECOPILOT_CLIENTE_MODELO" in os.environ
        else config_modulo.Config(cliente_modelo="reproducir")
    )
    return modelo.crear_cliente_modelo(config)


class ClienteEspia:
    """Cliente crudo que registra cada petición y responde con `responder(evidencias)` (JSON de la salida del modelo)."""

    def __init__(self, responder: Callable[[list[tuple[str, int, str]]], dict[str, Any]]) -> None:
        self.peticiones: list[PeticionModelo] = []
        self._responder = responder

    def completar(self, peticion: PeticionModelo, intento: int = 0) -> Cruda:
        self.peticiones.append(peticion)
        datos = self._responder(_evidencias(peticion))
        return Cruda(
            texto=json.dumps(datos), modelo=peticion.modelo, tokens_entrada=100, tokens_salida=50, duracion_s=0.0
        )

    def texto(self) -> str:
        """Todo lo que viaja al modelo: sistema y mensajes de todas las peticiones."""
        return "\n".join(p.sistema + "\n" + "\n".join(m.contenido for m in p.mensajes) for p in self.peticiones)


def _evidencias(peticion: PeticionModelo) -> list[tuple[str, int, str]]:
    usuario = "\n".join(m.contenido for m in peticion.mensajes if m.rol == "user")
    return [(i, int(p), t) for i, p, t in PATRON_EVIDENCIA.findall(usuario)]


@pytest.fixture
def contenedor() -> Any:
    """Contenedor en memoria con las etapas de la historia; los helpers ponen el cliente del modelo."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    try:
        modulo = importlib.import_module("secopilot.servicios.contenedor")
    except ImportError:
        return None
    instancia = modulo.Contenedor.en_memoria(etapas={"lectura", "extraccion", "validacion", "indexacion", "valoracion"})
    instancia.cliente_modelo = _validado(ClienteSimulado([]))
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


def _drenar(contenedor: Any) -> None:
    try:
        worker = importlib.import_module("secopilot.trabajos.worker")
    except ImportError as error:
        pytest.fail(f"no se puede importar `secopilot.trabajos.worker`: {error}")
    worker.drenar(contenedor)


def _instalar_valorador(contenedor: Any) -> None:
    """Asigna `ValoradorModelo(ReordenadorDeterminista())`; sin los módulos nuevos deja el valorador por defecto."""
    try:
        valorador = importlib.import_module("secopilot.servicios.valorador")
        reordenador = importlib.import_module("secopilot.ia.reordenador")
    except ImportError:
        return  # rojo por aserción: con `ValoradorFijo({})` el requisito queda `no_analizado`
    contenedor.valorador = valorador.ValoradorModelo(reordenador.ReordenadorDeterminista())


# --- Preparación de la licitación y de la postulación -----------------------------------------------------------


def _licitacion_publicada(contenedor: Any, cliente_admin: Any) -> str:
    """Como `licitacion_publicada_s1`, pero el requisito de experiencia lleva la categoría `experiencia`.

    Extracción y validación con `ClienteSimulado`: no necesitan grabación.
    """
    textos = [REQUISITO_EXISTENCIA_S1_11, REQUISITO_EXPERIENCIA_S1_11, REQUISITO_SEMBRADO_S1_07]
    categorias = ["documental", "experiencia", "documental"]
    respuestas: list[str | dict[str, Any]] = [
        {"requisitos": [{"texto_literal": t, "pagina": i + 1, "tipo": "habilitante", "categoria": c}]}
        for i, (t, c) in enumerate(zip(textos, categorias, strict=True))
    ]
    respuestas += [
        {"respalda": respalda, "motivo": "SINT el fragmento respalda la exigencia" if respalda else "SINT dudoso"}
        for respalda in (True, True, False)
    ]
    contenedor.cliente_modelo = _validado(ClienteSimulado(respuestas))

    licitacion_id = _borrador_procesado(contenedor, cliente_admin)
    sembrado = [
        r
        for r in _requisitos(cliente_admin, licitacion_id)
        if _normalizado(r["texto_literal"]) == REQUISITO_SEMBRADO_S1_07
    ]
    assert len(sembrado) == 1, "debe haber un requisito de sembrado"
    descarte = cliente_admin.patch(
        f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/{sembrado[0]['id']}",
        json={"accion": "descartar", "motivo": "SINT no aplica a esta contratación"},
    )
    assert descarte.status_code == 200, f"el descarte devolvió {descarte.status_code}"
    _publicar(cliente_admin, licitacion_id)
    return licitacion_id


def _borrador_procesado(contenedor: Any, cliente_admin: Any) -> str:
    """Crea el borrador, adjunta `pliego_sint_s1()` y drena la cola con el `cliente_modelo` del contenedor."""
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    licitacion_id = str(creada.json()["id"])
    partes = [("archivos", ("SINT-pliego.pdf", pliego_sint_s1(), "application/octet-stream"))]
    subida = cliente_admin.post(f"{RUTA_LICITACIONES}/{licitacion_id}/documentos", files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"
    _drenar(contenedor)
    return licitacion_id


def _requisitos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    listado = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert listado.status_code == 200, f"la ruta de requisitos devolvió {listado.status_code}"
    return list(listado.json()["elementos"])


def _publicar(cliente_admin: Any, licitacion_id: str) -> None:
    publicada = cliente_admin.post(f"{RUTA_LICITACIONES}/{licitacion_id}/publicar")
    assert publicada.status_code == 200, f"la publicación devolvió {publicada.status_code}"


def _licitacion_publicada_grabada(contenedor: Any, cliente_admin: Any) -> str:
    """Publica `pliego_sint_s1()` con la extracción y la validación grabadas; devuelve el id de la licitación.

    La validación grabada respalda también el requisito sembrado de S1-07: no queda pendiente y no se puede descartar
    (409), así que se publica con los tres requisitos, como en el recorrido de G3.

    El cliente es siempre el reproductor, diga lo que diga `SECOPILOT_CLIENTE_MODELO`: `make grabar` no debe volver a
    grabar la extracción ni la validación.
    """
    modelo = importlib.import_module("secopilot.ia.modelo")
    config = importlib.import_module("secopilot.config").Config(cliente_modelo="reproducir")
    contenedor.cliente_modelo = modelo.crear_cliente_modelo(config)

    licitacion_id = _borrador_procesado(contenedor, cliente_admin)
    # Si faltara una grabación habría menos requisitos, o alguno quedaría sin validar y `confirmar-pendientes` lo
    # taparía. Los tres salen de la extracción grabada y la validación grabada respalda los tres.
    extraidos = {
        _normalizado(r["texto_literal"]): (r["categoria"], r["estado_revision"])
        for r in _requisitos(cliente_admin, licitacion_id)
    }
    assert extraidos == {
        _normalizado(texto): (categoria, "validado_automaticamente")
        for texto, categoria in (
            (REQUISITO_EXISTENCIA_S1_11, "juridica"),
            (REQUISITO_EXPERIENCIA_S1_11, "experiencia"),
            (REQUISITO_SEMBRADO_S1_07, "documental"),
        )
    }, f"la extracción o la validación grabadas no se reprodujeron: {extraidos}"
    confirmados = cliente_admin.post(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/confirmar-pendientes")
    assert confirmados.status_code == 200, f"confirmar-pendientes devolvió {confirmados.status_code}"
    _publicar(cliente_admin, licitacion_id)
    return licitacion_id


@pytest.fixture
def publicada_grabada(contenedor: Any, cliente_admin: Any) -> str:
    return _licitacion_publicada_grabada(contenedor, cliente_admin)


@pytest.fixture
def publicada(contenedor: Any, cliente_admin: Any) -> str:
    return _licitacion_publicada(contenedor, cliente_admin)


def _cargar(cliente: Any, contenedor: Any, nombre: str, contenido: bytes) -> str:
    partes = [("archivos", (nombre, contenido, "application/octet-stream"))]
    respuesta = cliente.post(RUTA_REPOSITORIO, files=partes)
    assert respuesta.status_code == 201, f"la carga de {nombre} devolvió {respuesta.status_code}"
    documento_id = str(respuesta.json()["guardados"][0]["id"])
    _drenar(contenedor)
    listado = cliente.get(RUTA_REPOSITORIO, params={"limite": 100}).json()["elementos"]
    assert {str(e["id"]): e["estado"] for e in listado}[documento_id] == "procesado", f"{nombre} no quedó procesado"
    return documento_id


class Preparada:
    """Postulación de `SINT-A` con sus documentos cargados y los vínculos pedidos."""

    def __init__(
        self, postulacion_id: str, existencia_id: str, experiencia_id: str, documentos: dict[str, str]
    ) -> None:
        self.id = postulacion_id
        self.existencia_id = existencia_id
        self.experiencia_id = experiencia_id
        self.documentos = documentos


def _preparar(
    cliente: Any,
    contenedor: Any,
    publicada: str,
    *,
    existencia: list[tuple[str, bytes]] = (),  # type: ignore[assignment]
    experiencia: list[tuple[str, bytes]] = (),  # type: ignore[assignment]
    sin_asociar: list[tuple[str, bytes]] = (),  # type: ignore[assignment]
) -> Preparada:
    """Carga los documentos, abre la postulación y vincula `existencia` y `experiencia` a su requisito."""
    documentos = {
        nombre: _cargar(cliente, contenedor, nombre, pdf) for nombre, pdf in [*existencia, *experiencia, *sin_asociar]
    }
    abierta = cliente.post(RUTA_POSTULACIONES, json={"licitacion_id": publicada})
    assert abierta.status_code in (200, 201), f"aplicar devolvió {abierta.status_code}"
    postulacion_id = str(abierta.json()["id"])
    listado = cliente.get(f"{RUTA_LICITACIONES}/{publicada}/requisitos", params={"limite": 100})
    assert listado.status_code == 200, f"la ruta de requisitos devolvió {listado.status_code}"
    ids = {_normalizado(r["texto_literal"]): str(r["id"]) for r in listado.json()["elementos"]}
    existencia_id = ids[_normalizado(REQUISITO_EXISTENCIA_S1_11)]
    experiencia_id = ids[_normalizado(REQUISITO_EXPERIENCIA_S1_11)]
    for requisito_id, archivos in ((existencia_id, existencia), (experiencia_id, experiencia)):
        if not archivos:
            continue
        vinculo = cliente.put(
            f"{RUTA_POSTULACIONES}/{postulacion_id}/requisitos/{requisito_id}/evidencias",
            json={"documento_ids": [documentos[nombre] for nombre, _ in archivos]},
        )
        assert vinculo.status_code == 200, f"el PUT de evidencias devolvió {vinculo.status_code}"
    return Preparada(postulacion_id, existencia_id, experiencia_id, documentos)


def _valorar(cliente: Any, contenedor: Any, preparada: Preparada) -> dict[str, dict[str, Any]]:
    """Confirma, drena y devuelve los resultados por `requisito_id`."""
    confirmada = cliente.post(f"{RUTA_POSTULACIONES}/{preparada.id}/confirmar")
    assert confirmada.status_code == 202, f"confirmar devolvió {confirmada.status_code}"
    _drenar(contenedor)
    respuesta = cliente.get(f"{RUTA_POSTULACIONES}/{preparada.id}/resultados", params={"limite": 100})
    assert respuesta.status_code == 200, f"los resultados devolvieron {respuesta.status_code}"
    return {str(r["requisito_id"]): r for r in respuesta.json()["elementos"]}


# --- Salidas del modelo -----------------------------------------------------------------------------------------


def _cita_de(evidencias: list[tuple[str, int, str]], aguja: str) -> dict[str, str]:
    """Cita verdadera: el fragmento que contiene `aguja` y esa subcadena como texto."""
    for fragmento_id, _, texto in evidencias:
        if aguja in _normalizado(texto):
            return {"fragmento_id": fragmento_id, "texto": aguja}
    return {"fragmento_id": evidencias[0][0] if evidencias else "E1", "texto": aguja}


def _salida(
    estado: str,
    cita_evidencia: dict[str, str] | None,
    *,
    subcondiciones: list[dict[str, Any]] | None = None,
    explicacion: str = "SINT el fragmento respalda el requisito",
    requisito: str = REQUISITO_EXISTENCIA_S1_11,
) -> dict[str, Any]:
    return {
        "estado_propuesto": estado,
        "explicacion": explicacion,
        "cita_requisito": requisito[:70],
        "cita_evidencia": cita_evidencia,
        "confianza": 0.8,
        "subcondiciones": subcondiciones or [],
    }


def _subcondicion(resultado: str, cita: dict[str, str] | None) -> dict[str, Any]:
    return {
        "nombre": "objeto_relacionado",
        "resultado": resultado,
        "explicacion": "SINT el objeto coincide",
        "cita": cita,
    }


def _espia_existencia(contenedor: Any, estado: str = "cumple") -> ClienteEspia:
    espia = ClienteEspia(lambda evs: _salida(estado, _cita_de(evs, AGUJA_EXISTENCIA)))
    contenedor.cliente_modelo = _validado(espia)
    return espia


def _afirmar_cita_en(cita: dict[str, Any], documento_id: str, textos: list[str]) -> None:
    assert set(cita) == CLAVES_CITA, f"claves de la cita: {sorted(cita)}"
    assert str(cita["documento_id"]) == documento_id, "la cita debe estar en el documento asociado"
    assert cita["pagina"] >= 1
    texto = _normalizado(cita["texto"])
    assert texto, "la cita no puede estar vacía"
    assert any(texto in t for t in textos), f"la cita no es subcadena del documento: {texto!r}"


EXISTENCIA = [("SINT-existencia.pdf", certificado_existencia_sint_a())]
EXPERIENCIA = [("SINT-experiencia.pdf", certificado_experiencia_sint_a())]


# --- Escenarios con grabación (rojos mientras falte la de la valoración) -----------------------------------------


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("valorar-requisitos:existencia-y-representacion-legal")
@pytest.mark.usa_modelo
def test_existencia_y_representacion_legal(cliente_sint_a: Any, contenedor: Any, publicada_grabada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada_grabada, existencia=EXISTENCIA)
    contenedor.cliente_modelo = _cliente_reproductor()
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.existencia_id]

    assert resultado["estado"] in ESTADOS_VALORADOS, f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["origen"] == "ia"
    assert resultado["explicacion"], "la valoración lleva explicación"
    assert resultado["cita_requisito"]["texto"], "la valoración lleva la cita del requisito"
    assert resultado["cita_evidencia"] is not None, "la valoración lleva la cita de la evidencia"
    _afirmar_cita_en(resultado["cita_evidencia"], preparada.documentos["SINT-existencia.pdf"], [TEXTO_EXISTENCIA])
    assert 0 <= resultado["confianza"] <= 1
    assert resultado["subcondiciones"] == []


@pytest.mark.fr("FR-13")
@pytest.mark.scenario("valorar-requisitos:objeto-de-la-experiencia")
@pytest.mark.usa_modelo
def test_objeto_de_la_experiencia(cliente_sint_a: Any, contenedor: Any, publicada_grabada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada_grabada, experiencia=EXPERIENCIA)
    contenedor.cliente_modelo = _cliente_reproductor()
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.experiencia_id]

    assert resultado["estado"] == "incierto", f"la experiencia nunca pasa de incierto: {resultado['estado']}"
    assert resultado["motivo"] == MOTIVO_EXPERIENCIA
    assert resultado["origen"] == "ia"
    (objeto,) = [s for s in resultado["subcondiciones"] if s["nombre"] == "objeto_relacionado"]
    assert objeto["resultado"] in {"cumple", "no_cumple", "incierto"}
    assert objeto["explicacion"], "la subcondición lleva su explicación"
    assert objeto["cita"] is not None, "la subcondición cita el contrato"
    _afirmar_cita_en(objeto["cita"], preparada.documentos["SINT-experiencia.pdf"], TEXTOS_EXPERIENCIA)
    assert resultado["cita_requisito"]["texto"]


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("valoracion-extraccion-real:valoracion-sobre-la-extraccion-grabada")
@pytest.mark.usa_modelo
def test_valoracion_extraccion_real(cliente_sint_a: Any, contenedor: Any, publicada_grabada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada_grabada, existencia=EXISTENCIA)
    contenedor.cliente_modelo = _cliente_reproductor()
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.existencia_id]

    assert "grabacion_faltante" not in (resultado["motivo"] or ""), f"motivo: {resultado['motivo']}"
    assert resultado["estado"] in ESTADOS_VALORADOS, f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["origen"] == "ia"
    assert resultado["explicacion"], "la valoración lleva explicación"
    assert resultado["cita_requisito"]["texto"], "la valoración lleva la cita del requisito"
    assert resultado["cita_evidencia"] is not None, "la valoración lleva la cita de la evidencia"
    _afirmar_cita_en(resultado["cita_evidencia"], preparada.documentos["SINT-existencia.pdf"], [TEXTO_EXISTENCIA])


# --- Estado citado, con un cliente que responde ---------------------------------------------------------------------


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("valorar-requisitos:existencia-y-representacion-legal")
def test_una_cita_verdadera_conserva_el_estado_del_modelo(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, existencia=EXISTENCIA)
    espia = _espia_existencia(contenedor)
    _instalar_valorador(contenedor)

    resultados = _valorar(cliente_sint_a, contenedor, preparada)

    resultado = resultados[preparada.existencia_id]
    assert resultado["estado"] == "cumple", f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["origen"] == "ia"
    assert resultado["explicacion"] == "SINT el fragmento respalda el requisito"
    assert resultado["confianza"] == pytest.approx(0.8)
    assert resultado["cita_evidencia"]["texto"] == AGUJA_EXISTENCIA
    _afirmar_cita_en(resultado["cita_evidencia"], preparada.documentos["SINT-existencia.pdf"], [TEXTO_EXISTENCIA])
    assert resultado["cita_requisito"]["texto"]
    # Una sola llamada, para el requisito con evidencias; el de la experiencia no tiene y lo decide la regla.
    assert [p.prompt_id for p in espia.peticiones] == ["valoracion"]
    assert resultados[preparada.experiencia_id]["estado"] == "sin_evidencia"


# --- Documento no asociado ------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("valorar-requisitos:documento-no-asociado")
def test_documento_no_asociado(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    distractor = pliego_sint(1, f"{MARCA_DISTRACTOR} certificado de existencia\n{OBJETO_SOCIAL_SINT_A}")
    preparada = _preparar(
        cliente_sint_a,
        contenedor,
        publicada,
        existencia=EXISTENCIA,
        sin_asociar=[("SINT-distractor.pdf", distractor), *EXPERIENCIA],
    )
    espia = _espia_existencia(contenedor)
    _instalar_valorador(contenedor)

    resultados = _valorar(cliente_sint_a, contenedor, preparada)

    assert len(espia.peticiones) == 1, f"se esperaba una llamada y hubo {len(espia.peticiones)}"
    enviado = espia.texto()
    assert OBJETO_SOCIAL_SINT_A in enviado, "la petición debe llevar el certificado asociado"
    assert MARCA_DISTRACTOR not in enviado, "el documento no asociado llegó al modelo"
    assert "SINT-C-001" not in enviado, "el certificado de experiencia no asociado llegó al modelo"
    assert OBJETO_CONTRATO_SINT_C_001 not in enviado
    resultado = resultados[preparada.existencia_id]
    assert resultado["estado"] == "cumple"
    assert str(resultado["cita_evidencia"]["documento_id"]) == preparada.documentos["SINT-existencia.pdf"]


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("valorar-requisitos:documento-no-asociado")
def test_las_evidencias_van_etiquetadas_por_posicion(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, existencia=EXISTENCIA)
    espia = _espia_existencia(contenedor)
    _instalar_valorador(contenedor)

    _valorar(cliente_sint_a, contenedor, preparada)

    (peticion,) = espia.peticiones
    assert peticion.prompt_id == "valoracion"
    etiquetas = [i for i, _, _ in _evidencias(peticion)]
    assert etiquetas, "la petición debe llevar al menos una evidencia"
    assert etiquetas == [f"E{n}" for n in range(1, len(etiquetas) + 1)]
    enviado = espia.texto()
    assert preparada.documentos["SINT-existencia.pdf"] not in enviado, "el documento_id no debe entrar en la petición"
    assert not PATRON_UUID.search(enviado), "ningún UUID debe entrar en la petición (huella inestable)"


@pytest.mark.fr("FR-11")
@pytest.mark.scenario("valorar-requisitos:documento-no-asociado")
def test_la_peticion_lleva_como_mucho_seis_evidencias(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    ocho = [
        (
            f"SINT-existencia-{n}.pdf",
            pliego_sint(1, f"SINT-A certificado de existencia {n}\n{OBJETO_SOCIAL_SINT_A} variante {n}"),
        )
        for n in range(1, 9)
    ]
    preparada = _preparar(cliente_sint_a, contenedor, publicada, existencia=ocho)
    espia = _espia_existencia(contenedor)
    _instalar_valorador(contenedor)

    _valorar(cliente_sint_a, contenedor, preparada)

    (peticion,) = espia.peticiones
    etiquetas = [i for i, _, _ in _evidencias(peticion)]
    assert len(etiquetas) <= 6, f"la petición lleva {len(etiquetas)} evidencias"
    assert etiquetas == [f"E{n}" for n in range(1, 7)], f"con ocho documentos se esperan E1 a E6: {etiquetas}"


# --- Experiencia como requisito compuesto -----------------------------------------------------------------------------


@pytest.mark.fr("FR-13")
@pytest.mark.scenario("valorar-requisitos:objeto-de-la-experiencia")
@pytest.mark.parametrize(
    ("del_modelo", "en_la_api"),
    [("relacionado", "cumple"), ("no_relacionado", "no_cumple"), ("indeterminado", "incierto")],
)
@pytest.mark.parametrize("estado_propuesto", ["cumple", "no_cumple"])
def test_la_experiencia_guarda_la_subcondicion_y_nunca_pasa_de_incierto(
    cliente_sint_a: Any, contenedor: Any, publicada: str, del_modelo: str, en_la_api: str, estado_propuesto: str
) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, experiencia=EXPERIENCIA)
    espia = ClienteEspia(
        lambda evs: _salida(
            estado_propuesto,
            _cita_de(evs, AGUJA_EXPERIENCIA),
            subcondiciones=[_subcondicion(del_modelo, _cita_de(evs, AGUJA_EXPERIENCIA))],
            requisito=REQUISITO_EXPERIENCIA_S1_11,
        )
    )
    contenedor.cliente_modelo = _validado(espia)
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.experiencia_id]

    assert resultado["estado"] == "incierto", f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["motivo"] == MOTIVO_EXPERIENCIA
    assert resultado["origen"] == "ia"
    (objeto,) = resultado["subcondiciones"]
    assert objeto["nombre"] == "objeto_relacionado"
    assert objeto["resultado"] == en_la_api
    assert objeto["explicacion"] == "SINT el objeto coincide"
    _afirmar_cita_en(objeto["cita"], preparada.documentos["SINT-experiencia.pdf"], TEXTOS_EXPERIENCIA)
    assert [p.prompt_id for p in espia.peticiones] == ["valoracion"]


# --- Citas verificadas ------------------------------------------------------------------------------------------------


CITA_FALSA = "SINT texto que no aparece en ningún fragmento de la evidencia"


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("valorar-requisitos:cita-falsa")
@pytest.mark.parametrize("estado_propuesto", ["cumple", "no_cumple", "insuficiente"])
def test_cita_falsa(cliente_sint_a: Any, contenedor: Any, publicada: str, estado_propuesto: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, existencia=EXISTENCIA)
    contenedor.cliente_modelo = _validado(
        ClienteSimulado([_salida(estado_propuesto, {"fragmento_id": "E1", "texto": CITA_FALSA})])
    )
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.existencia_id]

    assert resultado["estado"] == "incierto", f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["motivo"] == MOTIVO_CITA
    assert resultado["cita_evidencia"] is None, "la cita falsa se descarta"
    assert resultado["origen"] == "ia"


@pytest.mark.fr("FR-14")
@pytest.mark.scenario("valorar-requisitos:cita-falsa")
@pytest.mark.parametrize("estado_propuesto", ["cumple", "no_cumple", "insuficiente"])
def test_fragmento_inexistente(cliente_sint_a: Any, contenedor: Any, publicada: str, estado_propuesto: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, existencia=EXISTENCIA)
    contenedor.cliente_modelo = _validado(
        ClienteSimulado([_salida(estado_propuesto, {"fragmento_id": "E99", "texto": AGUJA_EXISTENCIA})])
    )
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.existencia_id]

    assert resultado["estado"] == "incierto", f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["motivo"] == MOTIVO_CITA
    assert resultado["cita_evidencia"] is None, "una cita a un fragmento que no existe no se verifica"


@pytest.mark.fr("FR-13")
@pytest.mark.scenario("valorar-requisitos:cita-falsa")
def test_subcondicion_con_cita_falsa(cliente_sint_a: Any, contenedor: Any, publicada: str) -> None:
    preparada = _preparar(cliente_sint_a, contenedor, publicada, experiencia=EXPERIENCIA)
    contenedor.cliente_modelo = _validado(
        ClienteSimulado(
            [
                _salida(
                    "incierto",
                    None,
                    subcondiciones=[_subcondicion("relacionado", {"fragmento_id": "E1", "texto": CITA_FALSA})],
                    requisito=REQUISITO_EXPERIENCIA_S1_11,
                )
            ]
        )
    )
    _instalar_valorador(contenedor)

    resultado = _valorar(cliente_sint_a, contenedor, preparada)[preparada.experiencia_id]

    assert resultado["estado"] == "incierto", f"estado: {resultado['estado']} (motivo {resultado['motivo']})"
    assert resultado["motivo"], "el resultado explica por qué es incierto"
    (objeto,) = resultado["subcondiciones"]
    assert objeto["nombre"] == "objeto_relacionado"
    assert objeto["resultado"] == "incierto", "una subcondición con la cita no verificada queda incierta"
    assert objeto["cita"] is None, "la cita falsa de la subcondición se descarta"
