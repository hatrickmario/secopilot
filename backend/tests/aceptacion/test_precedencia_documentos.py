"""Aceptación de la precedencia entre documentos y los avisos del borrador (EBI-79, change `precedencia-documentos`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta por la API,
el rol y la versión se siembran con `PATCH …/documentos/{d}` (la etapa `clasificacion` no está activa, salvo en la
prueba que necesita un documento `sin_clasificar`), se corre la cola con un `Contenedor.en_memoria(...)` y se consultan
la licitación, los documentos y los requisitos. Sin modelo real, grabaciones ni OCR: un `ClienteSimulado` responde según
el texto de cada petición, no según su orden. Los trabajos se miran con `listar_ambito_global` (solo para pruebas).

Supuestos que fija este archivo:
- Con la vigencia fijada por administración, `vigencia.sistema` sigue siendo la calculada sin esa corrección.
- La extracción omitida no deja ningún trabajo `extraccion` del documento (lectura en frío, respuesta 1).
"""

import contextlib
import importlib
import uuid
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN, CLAVE_SINT_A, EMPRESA_SINT_A
from tests.fabricas.pdf import pliego_sint
from tests.fabricas.zip import zip_sint
from tests.rutas import RAIZ

CHANGE = "precedencia-documentos"
CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
VIGENTE = "vigente"
SUSTITUIDO = "sustituido"
PENDIENTE = "pendiente_revision"

FUENTE_FALTANTE = "fuente_faltante_cuestionario"
PLURALES = "proponentes_plurales"
AMBIGUAS = "versiones_ambiguas"
NO_VIGENTE = "propuestas_de_documento_no_vigente"
TEXTOS = {
    FUENTE_FALTANTE: "Fuente faltante: cuestionario de SECOP II",
    PLURALES: "El pliego tiene reglas para consorcios o uniones temporales; el análisis no las valora",
    AMBIGUAS: "Hay varias versiones de un mismo tipo de documento; revisa cuál está vigente",
    NO_VIGENTE: "Las propuestas de este documento no cuentan porque no está vigente",
}

# Requisitos sintéticos: una línea cada uno, para que la cita se verifique.
REQ_PROYECTO = "SINT El proponente debe aportar la garantia del proyecto."
REQ_PROYECTO_2 = "SINT El proponente debe aportar el estado financiero del proyecto."
REQ_DEFINITIVO = "SINT El proponente debe aportar la garantia definitiva."
REQ_ANEXO = "SINT El proponente debe entregar la ficha del equipo."
REQ_ANEXO_2 = "SINT El proponente debe entregar el manual del equipo."
REQ_ANEXO_3 = "SINT El proponente debe entregar la muestra del equipo."
REQ_ADENDA = "SINT El proponente debe ampliar la vigencia de su oferta."
REQUISITOS = (
    REQ_PROYECTO,
    REQ_PROYECTO_2,
    REQ_DEFINITIVO,
    REQ_ANEXO,
    REQ_ANEXO_2,
    REQ_ANEXO_3,
    REQ_ADENDA,
)


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _pdf(*lineas: str) -> bytes:
    return pliego_sint(1, "\n".join(lineas))


# --- Montaje ------------------------------------------------------------------------------------------------------


class _Montaje:
    """Contenedor en memoria, clientes HTTP, peticiones enviadas al modelo y un borrador recién creado.

    El modelo simulado extrae los `REQUISITOS` que aparezcan en el texto de la petición; la validación responde que no
    respalda si la petición trae uno de `dudosos`.
    """

    def __init__(
        self,
        *,
        dudosos: tuple[str, ...] = (),
        etapas: tuple[str, ...] = ("lectura", "extraccion", "validacion"),
        clasificaciones: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        modelo = _importar("secopilot.ia.modelo")
        peticiones: list[Any] = []
        roles = dict(clasificaciones or {})

        def _respuesta(peticion: Any) -> dict[str, Any]:
            enviado = _normalizado("\n".join(m.contenido for m in peticion.mensajes))
            if peticion.prompt_id == "clasificacion":
                (nombre,) = [n for n in roles if n in enviado]
                return roles[nombre]
            if peticion.prompt_id == "validacion":
                respalda = not any(d in enviado for d in dudosos)
                return {"respalda": respalda, "motivo": "SINT motivo"}
            return {
                "requisitos": [
                    {"texto_literal": t, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}
                    for t in REQUISITOS
                    if t in enviado
                ]
            }

        class Dirigido(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
            def completar(self, peticion: Any, intento: int = 0) -> Any:
                peticiones.append(peticion)
                return modelo.ClienteSimulado([_respuesta(peticion)]).completar(peticion, intento)

        self.peticiones = peticiones
        self.contenedor = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas=set(etapas),
            cliente_modelo=modelo.ClienteValidado(
                Dirigido([]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
            ),
            motor_ocr=_importar("secopilot.lectores.ocr").MotorOcrDeterminista(),
        )
        self.contenedor.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
        self.contenedor.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
        self.admin = self._cliente("admin", CLAVE_ADMIN)
        self.empresa = self._cliente("SINT-A", CLAVE_SINT_A)
        consulta = self.admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
        assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
        creada = self.admin.post(
            RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
        )
        assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
        self.id = str(creada.json()["id"])
        self.licitacion = f"{RUTA_LICITACIONES}/{self.id}"

    def _cliente(self, usuario: str, clave: str) -> Any:
        from fastapi.testclient import TestClient

        app = _importar("secopilot.api.app").crear_app(self.contenedor)
        cliente = TestClient(app, headers=dict(CABECERA_CSRF))
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
        return cliente

    # --- Documentos -----------------------------------------------------------------------------------------------

    def adjuntar(self, nombre: str, contenido: bytes, **clasificacion: str) -> str:
        """Sube un documento y, si se pide, fija su `rol` y su `version` antes de drenar la cola."""
        partes = [("archivos", (nombre, contenido, "application/octet-stream"))]
        respuesta = self.admin.post(f"{self.licitacion}/documentos", files=partes)
        assert respuesta.status_code == 201, f"la subida devolvió {respuesta.status_code}"
        assert respuesta.json()["rechazados"] == [], f"rechazados: {respuesta.json()['rechazados']}"
        documento_id = str(respuesta.json()["guardados"][0]["id"])
        if clasificacion:
            self.corregir(documento_id, **clasificacion)
        return documento_id

    def corregir(self, documento_id: str, **cuerpo: Any) -> None:
        respuesta = self.admin.patch(f"{self.licitacion}/documentos/{documento_id}", json=cuerpo)
        assert respuesta.status_code == 200, f"el PATCH {cuerpo} devolvió {respuesta.status_code}: {respuesta.text}"

    def drenar(self, etapas: set[str] | None = None) -> None:
        _importar("secopilot.trabajos.worker").drenar(self.contenedor, etapas=etapas)

    def documento(self, documento_id: str) -> dict[str, Any]:
        respuesta = self.admin.get(f"{self.licitacion}/documentos", params={"limite": 100})
        assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
        (documento,) = [d for d in respuesta.json()["elementos"] if str(d["id"]) == documento_id]
        resultado: dict[str, Any] = documento
        return resultado

    def vigencia(self, documento_id: str) -> str | None:
        valor = self.documento(documento_id)["vigencia"]
        return None if valor is None else str(valor["efectivo"])

    def extracciones(self, documento_id: str) -> list[str]:
        """Los estados de los trabajos `extraccion` del documento."""
        ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
        trabajos = self.contenedor.trabajos.listar_ambito_global(ambito, uuid.UUID(self.id))
        return [
            str(t.estado.value) for t in trabajos if t.etapa.value == "extraccion" and str(t.unidad_id) == documento_id
        ]

    def enviado_a_extraer(self) -> list[str]:
        return [
            _normalizado("\n".join(m.contenido for m in p.mensajes))
            for p in self.peticiones
            if p.prompt_id == "extraccion"
        ]

    def veces_extraido(self, texto: str) -> int:
        return sum(texto in enviado for enviado in self.enviado_a_extraer())

    # --- Licitación y requisitos ----------------------------------------------------------------------------------

    def avisos(self, cliente: Any = None) -> list[dict[str, Any]]:
        respuesta = (cliente or self.admin).get(self.licitacion)
        assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
        cuerpo = respuesta.json()
        assert "avisos" in cuerpo, "`Licitacion` debe traer `avisos`"
        avisos: list[dict[str, Any]] = cuerpo["avisos"]
        return avisos

    def codigos(self) -> list[str]:
        return [a["codigo"] for a in self.avisos()]

    def requisitos(self, cliente: Any = None, **parametros: Any) -> list[dict[str, Any]]:
        respuesta = (cliente or self.admin).get(f"{self.licitacion}/requisitos", params={"limite": 100, **parametros})
        assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def vigentes_por_texto(self) -> dict[str, bool]:
        requisitos = self.requisitos()
        for requisito in requisitos:
            assert "documento_vigente" in requisito, "`Requisito` debe traer `documento_vigente`"
        resultado = {_normalizado(r["texto_literal"]): r["documento_vigente"] for r in requisitos}
        assert len(resultado) == len(requisitos), "hay requisitos repetidos"
        return resultado

    def publicar(self) -> Any:
        return self.admin.post(f"{self.licitacion}/publicar")

    def confirmar_pendientes(self) -> int:
        respuesta = self.admin.post(f"{self.licitacion}/requisitos/confirmar-pendientes")
        assert respuesta.status_code == 200, f"confirmar-pendientes devolvió {respuesta.status_code}"
        return int(respuesta.json()["confirmados"])


def _aviso(codigo: str, detalle: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"codigo": codigo, "texto": TEXTOS[codigo], "detalle": detalle}


def _textos(requisitos: list[dict[str, Any]]) -> list[str]:
    return sorted(_normalizado(r["texto_literal"]) for r in requisitos)


def _publicada(respuesta: Any) -> None:
    assert respuesta.status_code == 200, f"publicar devolvió {respuesta.status_code}: {respuesta.text}"
    assert respuesta.json()["estado"] == "publicada"


def _condiciones(respuesta: Any) -> list[str]:
    assert respuesta.status_code == 409, f"se esperaba 409 y devolvió {respuesta.status_code}: {respuesta.text}"
    assert respuesta.json()["type"].endswith("/publicacion-no-permitida")
    condiciones: list[str] = respuesta.json()["condiciones_incumplidas"]
    return condiciones


def _par_de_pliegos(montaje: _Montaje) -> tuple[str, str]:
    """Pliego en versión proyecto y su definitivo, ya clasificados antes de leerse."""
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_PROYECTO), rol="pliego", version="proyecto")
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO), rol="pliego", version="definitivo")
    montaje.drenar()
    return proyecto, definitivo


def _proyecto_ya_extraido(montaje: _Montaje) -> tuple[str, str]:
    """El proyecto se extrae con dos propuestas antes de que llegue el definitivo."""
    proyecto = montaje.adjuntar(
        "SINT-proyecto.pdf", _pdf(REQ_PROYECTO, REQ_PROYECTO_2), rol="pliego", version="proyecto"
    )
    montaje.drenar()
    assert montaje.veces_extraido(REQ_PROYECTO) == 1
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO), rol="pliego", version="definitivo")
    montaje.drenar()
    return proyecto, definitivo


# --- Vigencia calculada -------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:proyecto-sustituido-por-su-definitivo")
def test_proyecto_sustituido_por_su_definitivo() -> None:
    fabrica = _importar("tests.fabricas.carpeta_proceso")
    montaje = _Montaje()
    documentos = {}
    for nombre, contenido in fabrica.carpeta_proceso_sint():
        rol, version = fabrica.CLASIFICACION_ESPERADA[nombre]
        documentos[nombre] = montaje.adjuntar(nombre, contenido, rol=rol.value, version=version.value)
    montaje.drenar()

    proyecto = documentos[fabrica.PROYECTO]
    assert montaje.documento(proyecto)["vigencia"] == {
        "sistema": SUSTITUIDO,
        "usuario": None,
        "efectivo": SUSTITUIDO,
    }
    for nombre, documento_id in documentos.items():
        if nombre != fabrica.PROYECTO:
            assert montaje.vigencia(documento_id) == VIGENTE, nombre
            assert montaje.extracciones(documento_id) == ["hecho"], nombre
    assert montaje.extracciones(proyecto) == []
    enviado = montaje.enviado_a_extraer()
    assert not any("PROYECTO DE PLIEGO" in texto for texto in enviado), "se extrajo el documento sustituido"
    assert any("Versión definitiva" in texto for texto in enviado)


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:proyecto-sin-definitivo")
def test_proyecto_sin_definitivo() -> None:
    montaje = _Montaje()
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_PROYECTO), rol="pliego", version="proyecto")
    # Un definitivo de otro rol no sustituye al proyecto; un documento sin rol ni versión se calcula como vigente.
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="definitivo")
    sin_rol = montaje.adjuntar("SINT-suelto.pdf", _pdf(REQ_ANEXO_2))
    montaje.drenar()

    assert montaje.codigos() == []
    assert montaje.vigencia(proyecto) == VIGENTE
    assert montaje.vigencia(anexo) == VIGENTE
    assert montaje.vigencia(sin_rol) in (None, VIGENTE)
    assert montaje.vigentes_por_texto() == {REQ_PROYECTO: True, REQ_ANEXO: True, REQ_ANEXO_2: True}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:varias-versiones-de-un-mismo-rol")
@pytest.mark.parametrize(
    "versiones",
    [("proyecto", "proyecto", "definitivo"), ("proyecto", "definitivo", "definitivo")],
    ids=["dos-proyectos", "dos-definitivos"],
)
def test_varias_versiones_de_un_mismo_rol(versiones: tuple[str, str, str]) -> None:
    montaje = _Montaje()
    proyecto, definitivo = _par_de_pliegos(montaje)
    anexos = [
        montaje.adjuntar(f"SINT-anexo-{i}.pdf", _pdf(texto), rol="anexo_tecnico", version=version)
        for i, (texto, version) in enumerate(zip((REQ_ANEXO, REQ_ANEXO_2, REQ_ANEXO_3), versiones, strict=True))
    ]
    montaje.drenar()

    # La regla va por rol: la ambigüedad de los anexos no afecta a los pliegos.
    assert montaje.vigencia(proyecto) == SUSTITUIDO
    assert montaje.vigencia(definitivo) == VIGENTE
    assert [montaje.vigencia(a) for a in anexos] == [VIGENTE] * 3
    assert montaje.avisos() == [_aviso(AMBIGUAS, {"rol": "anexo_tecnico"})]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:vigencia-fijada-por-administracion")
def test_vigencia_fijada_por_administracion() -> None:
    montaje = _Montaje()
    proyecto = montaje.adjuntar(
        "SINT-proyecto.pdf", _pdf(REQ_PROYECTO), rol="pliego", version="proyecto", vigencia=VIGENTE
    )
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO), rol="pliego", version="definitivo")
    montaje.drenar()

    assert montaje.documento(proyecto)["vigencia"] == {
        "sistema": SUSTITUIDO,
        "usuario": VIGENTE,
        "efectivo": VIGENTE,
    }
    assert montaje.vigencia(definitivo) == VIGENTE
    assert montaje.extracciones(proyecto) == ["hecho"]
    assert montaje.vigentes_por_texto() == {REQ_PROYECTO: True, REQ_DEFINITIVO: True}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:vigencia-fijada-por-administracion")
def test_la_vigencia_sustituida_a_mano_se_respeta_y_se_puede_quitar() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar()

    montaje.corregir(anexo, vigencia=SUSTITUIDO)

    assert montaje.documento(anexo)["vigencia"] == {"sistema": VIGENTE, "usuario": SUSTITUIDO, "efectivo": SUSTITUIDO}
    assert montaje.vigentes_por_texto() == {REQ_ANEXO: False}

    montaje.corregir(anexo, vigencia=None)

    assert montaje.vigencia(anexo) == VIGENTE
    assert montaje.vigentes_por_texto() == {REQ_ANEXO: True}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:adenda-vigente")
def test_adenda_vigente() -> None:
    montaje = _Montaje()
    proyecto, definitivo = _par_de_pliegos(montaje)
    adendas = [
        montaje.adjuntar("SINT-adenda-1.pdf", _pdf(REQ_ADENDA), rol="adenda", version="unica"),
        montaje.adjuntar("SINT-adenda-2.pdf", _pdf(REQ_ANEXO), rol="adenda", version="unica"),
    ]
    montaje.drenar()

    assert montaje.vigencia(proyecto) == SUSTITUIDO
    assert [montaje.vigencia(a) for a in (definitivo, *adendas)] == [VIGENTE] * 3
    assert [montaje.extracciones(a) for a in adendas] == [["hecho"], ["hecho"]]
    assert montaje.veces_extraido(REQ_ADENDA) == 1
    assert montaje.vigentes_por_texto() == {REQ_DEFINITIVO: True, REQ_ADENDA: True, REQ_ANEXO: True}
    por_texto = {_normalizado(r["texto_literal"]): r for r in montaje.requisitos()}
    assert set(por_texto[REQ_ADENDA]) == set(por_texto[REQ_DEFINITIVO])
    assert por_texto[REQ_ADENDA]["estado_revision"] == por_texto[REQ_DEFINITIVO]["estado_revision"]
    assert montaje.avisos() == []


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:resultado-independiente-del-orden")
@pytest.mark.parametrize("orden", ["juntos", "proyecto-primero", "definitivo-primero"])
def test_resultado_independiente_del_orden(orden: str) -> None:
    montaje = _Montaje(dudosos=(REQ_PROYECTO,))
    pliegos = [
        ("SINT-proyecto.pdf", _pdf(REQ_PROYECTO), "proyecto"),
        ("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO), "definitivo"),
    ]
    if orden == "definitivo-primero":
        pliegos.reverse()
    ids = {}
    for nombre, contenido, version in pliegos:
        ids[version] = montaje.adjuntar(nombre, contenido, rol="pliego", version=version)
        if orden != "juntos":
            montaje.drenar()
    montaje.drenar()

    assert montaje.vigencia(ids["proyecto"]) == SUSTITUIDO
    assert montaje.vigencia(ids["definitivo"]) == VIGENTE
    assert _textos(montaje.requisitos(solo_vigentes=True)) == [REQ_DEFINITIVO]
    # La propuesta pendiente del proyecto, si llegó a extraerse, no cuenta.
    _publicada(montaje.publicar())


# --- Propuestas de documentos no vigentes -------------------------------------------------------------------------


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-sustituido-con-propuestas")
def test_documento_sustituido_con_propuestas() -> None:
    montaje = _Montaje(dudosos=(REQ_PROYECTO, REQ_PROYECTO_2, REQ_ANEXO))
    proyecto, _ = _proyecto_ya_extraido(montaje)
    montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar()

    assert montaje.vigentes_por_texto() == {
        REQ_PROYECTO: False,
        REQ_PROYECTO_2: False,
        REQ_DEFINITIVO: True,
        REQ_ANEXO: True,
    }
    assert _textos(montaje.requisitos(solo_vigentes=False)) == _textos(montaje.requisitos())
    assert _textos(montaje.requisitos(solo_vigentes=True)) == sorted([REQ_DEFINITIVO, REQ_ANEXO])
    # El filtro va antes de paginar: `total` cuenta solo las vigentes y la primera página ya es una de ellas.
    ruta = f"{montaje.licitacion}/requisitos"
    pagina = montaje.admin.get(ruta, params={"solo_vigentes": True, "limite": 1})
    assert pagina.status_code == 200
    assert pagina.json()["total"] == 2
    (primera,) = pagina.json()["elementos"]
    assert primera["documento_vigente"] is True
    assert montaje.admin.get(ruta, params={"limite": 1}).json()["total"] == 4
    uno = next(r for r in montaje.requisitos() if _normalizado(r["texto_literal"]) == REQ_PROYECTO)
    detalle = montaje.admin.get(f"{montaje.licitacion}/requisitos/{uno['id']}")
    assert detalle.status_code == 200
    assert detalle.json()["documento_vigente"] is False
    assert montaje.avisos() == [_aviso(NO_VIGENTE, {"documento_id": proyecto, "propuestas": 2})]

    assert montaje.confirmar_pendientes() == 1, "solo se confirma el pendiente del documento vigente"
    estados = {_normalizado(r["texto_literal"]): r["estado_revision"] for r in montaje.requisitos()}
    assert estados[REQ_ANEXO] == "confirmado"
    assert estados[REQ_PROYECTO] == PENDIENTE
    assert estados[REQ_PROYECTO_2] == PENDIENTE
    _publicada(montaje.publicar())


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-sustituido-con-propuestas")
def test_las_empresas_no_ven_ni_valoran_las_propuestas_no_vigentes() -> None:
    # Sin dudosos: las propuestas del proyecto están activas y solo la vigencia las excluye.
    montaje = _Montaje(etapas=("lectura", "extraccion", "validacion", "valoracion"))
    _proyecto_ya_extraido(montaje)
    assert len(montaje.requisitos()) == 3
    _publicada(montaje.publicar())

    for parametros in ({}, {"solo_vigentes": False}):
        assert _textos(montaje.requisitos(montaje.empresa, **parametros)) == [REQ_DEFINITIVO]
    assert montaje.avisos(montaje.empresa) == []
    abierta = montaje.empresa.post(RUTA_POSTULACIONES, json={"licitacion_id": montaje.id})
    assert abierta.status_code == 201, f"aplicar devolvió {abierta.status_code}"
    assert _textos(abierta.json()["requisitos"]) == [REQ_DEFINITIVO]
    postulacion = f"{RUTA_POSTULACIONES}/{abierta.json()['id']}"
    confirmada = montaje.empresa.post(f"{postulacion}/confirmar")
    assert confirmada.status_code == 202, f"confirmar devolvió {confirmada.status_code}"
    montaje.drenar()
    resultados = montaje.empresa.get(f"{postulacion}/resultados", params={"limite": 100})
    assert resultados.status_code == 200
    (definitivo,) = montaje.requisitos(montaje.empresa)
    assert [r["requisito_id"] for r in resultados.json()["elementos"]] == [definitivo["id"]]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-sustituido-con-propuestas")
def test_la_empresa_no_abre_el_detalle_de_una_propuesta_no_vigente() -> None:
    montaje = _Montaje()
    _proyecto_ya_extraido(montaje)
    ids = {_normalizado(r["texto_literal"]): r["id"] for r in montaje.requisitos()}
    _publicada(montaje.publicar())
    ruta = f"{montaje.licitacion}/requisitos"

    assert montaje.empresa.get(f"{ruta}/{ids[REQ_DEFINITIVO]}").status_code == 200
    no_vigente = montaje.empresa.get(f"{ruta}/{ids[REQ_PROYECTO]}")
    assert no_vigente.status_code == 404, f"la empresa recibió {no_vigente.status_code}: {no_vigente.text}"
    assert no_vigente.json()["type"].endswith("/requisito-no-encontrado")
    de_administracion = montaje.admin.get(f"{ruta}/{ids[REQ_PROYECTO]}")
    assert de_administracion.status_code == 200
    assert de_administracion.json()["documento_vigente"] is False


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-sustituido-con-propuestas")
def test_un_aviso_por_documento_no_vigente_ordenado_por_nombre() -> None:
    montaje = _Montaje()
    segundo = montaje.adjuntar("SINT-b.pdf", _pdf(REQ_ANEXO_2), rol="anexo_tecnico", version="unica")
    primero = montaje.adjuntar("SINT-a.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar()

    montaje.corregir(segundo, vigencia=SUSTITUIDO)
    montaje.corregir(primero, vigencia=SUSTITUIDO)

    assert montaje.avisos() == [
        _aviso(NO_VIGENTE, {"documento_id": primero, "propuestas": 1}),
        _aviso(NO_VIGENTE, {"documento_id": segundo, "propuestas": 1}),
    ]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-que-vuelve-a-estar-vigente")
def test_documento_que_vuelve_a_estar_vigente() -> None:
    montaje = _Montaje(dudosos=(REQ_PROYECTO,))
    proyecto, _ = _par_de_pliegos(montaje)
    assert montaje.extracciones(proyecto) == [], "el sustituido no se extrae"

    montaje.corregir(proyecto, vigencia=VIGENTE)

    assert montaje.extracciones(proyecto) == ["pendiente"]
    montaje.drenar()
    assert montaje.extracciones(proyecto) == ["hecho"]
    assert montaje.vigentes_por_texto() == {REQ_PROYECTO: True, REQ_DEFINITIVO: True}
    assert _condiciones(montaje.publicar()) == ["requisitos_pendientes"]
    # Perder y recuperar la vigencia no vuelve a extraer un documento ya extraído.
    montaje.corregir(proyecto, vigencia=None)
    montaje.corregir(proyecto, vigencia=VIGENTE)
    montaje.drenar()
    assert montaje.extracciones(proyecto) == ["hecho"]
    assert montaje.veces_extraido(REQ_PROYECTO) == 1


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-que-vuelve-a-estar-vigente")
def test_extraccion_omitida_se_vuelve_a_encolar() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar(etapas={"lectura"})
    assert montaje.extracciones(anexo) == ["pendiente"]
    montaje.corregir(anexo, vigencia=SUSTITUIDO)

    montaje.drenar()

    assert montaje.veces_extraido(REQ_ANEXO) == 0, "se llamó al modelo con un documento que ya no está vigente"
    assert montaje.extracciones(anexo) == [], "la extracción omitida borra su trabajo"
    assert montaje.requisitos() == []

    montaje.corregir(anexo, vigencia=None)

    assert montaje.extracciones(anexo) == ["pendiente"]
    montaje.drenar()
    assert montaje.veces_extraido(REQ_ANEXO) == 1
    assert montaje.vigentes_por_texto() == {REQ_ANEXO: True}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-que-vuelve-a-estar-vigente")
def test_cambiar_la_version_del_definitivo_devuelve_la_vigencia_al_proyecto() -> None:
    montaje = _Montaje()
    proyecto, definitivo = _par_de_pliegos(montaje)
    assert montaje.vigencia(proyecto) == SUSTITUIDO

    montaje.corregir(definitivo, version="unica")
    montaje.drenar()

    assert montaje.vigencia(proyecto) == VIGENTE
    assert montaje.vigentes_por_texto() == {REQ_PROYECTO: True, REQ_DEFINITIVO: True}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-que-vuelve-a-estar-vigente")
def test_un_segundo_definitivo_devuelve_la_vigencia_y_extrae_el_proyecto_sin_patch() -> None:
    def _pliego(version: str) -> dict[str, Any]:
        return {"rol": "pliego", "version": version, "categorias": [], "motivo": "SINT"}

    montaje = _Montaje(
        etapas=("lectura", "clasificacion", "extraccion", "validacion"),
        clasificaciones={
            "SINT-definitivo.pdf": _pliego("definitivo"),
            "SINT-proyecto.pdf": _pliego("proyecto"),
            "SINT-definitivo-2.pdf": _pliego("definitivo"),
        },
    )
    montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO))
    montaje.drenar()
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_PROYECTO))
    montaje.drenar()
    assert montaje.vigencia(proyecto) == SUSTITUIDO
    assert montaje.extracciones(proyecto) == []

    montaje.adjuntar("SINT-definitivo-2.pdf", _pdf(REQ_ANEXO))
    montaje.drenar()

    assert montaje.vigencia(proyecto) == VIGENTE
    assert montaje.extracciones(proyecto) == ["hecho"]
    assert montaje.veces_extraido(REQ_PROYECTO) == 1
    assert montaje.vigentes_por_texto() == {REQ_DEFINITIVO: True, REQ_PROYECTO: True, REQ_ANEXO: True}


@pytest.mark.fr("FR-01")
@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:documento-que-vuelve-a-estar-vigente")
def test_publicar_con_un_vigente_sin_extraccion_pedida(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    proyecto, _ = _par_de_pliegos(montaje)
    assert montaje.extracciones(proyecto) == []
    caidas: list[Any] = []

    def _caida(*argumentos: Any, **opciones: Any) -> Any:
        caidas.append(argumentos)
        raise RuntimeError("SINT caída al encolar")

    # La caída ocurre después de confirmar la vigencia y antes de que la extracción quede encolada.
    with monkeypatch.context() as parche:
        parche.setattr(montaje.contenedor.trabajos, "encolar", _caida)
        with contextlib.suppress(RuntimeError):
            montaje.admin.patch(f"{montaje.licitacion}/documentos/{proyecto}", json={"vigencia": VIGENTE})
    assert caidas, "no se intentó encolar la extracción: la caída no se reprodujo"
    assert montaje.vigencia(proyecto) == VIGENTE
    assert montaje.extracciones(proyecto) == []

    assert _condiciones(montaje.publicar()) == ["documentos_en_proceso"]
    assert montaje.admin.get(montaje.licitacion).json()["estado"] == "borrador"


# --- Avisos del borrador ------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:fuente-faltante-del-cuestionario")
def test_fuente_faltante_del_cuestionario() -> None:
    montaje = _Montaje()
    pliego = montaje.adjuntar("SINT-pliego.pdf", _pdf("SINT Responda el CUESTIONARIO del proceso."))
    montaje.drenar()
    assert montaje.avisos() == [], "un documento sin rol `pliego` no se busca"

    montaje.corregir(pliego, rol="pliego")

    assert montaje.avisos() == [_aviso(FUENTE_FALTANTE)]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:fuente-faltante-del-cuestionario")
def test_los_terminos_solo_se_buscan_en_el_pliego() -> None:
    montaje = _Montaje()
    montaje.adjuntar(
        "SINT-anexo.pdf",
        _pdf("SINT El cuestionario admite un consorcio."),
        rol="anexo_tecnico",
        version="unica",
    )
    montaje.adjuntar("SINT-pliego.pdf", _pdf("SINT Pliego para consorcio."), rol="pliego", version="definitivo")
    montaje.drenar()

    assert montaje.codigos() == [PLURALES]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:cuestionario-adjunto")
def test_cuestionario_adjunto() -> None:
    montaje = _Montaje()
    montaje.adjuntar(
        "SINT-pliego.pdf",
        _pdf("SINT Responda el cuestionario como consorcio."),
        rol="pliego",
        version="definitivo",
    )
    cuestionario = montaje.adjuntar("SINT-preguntas.pdf", _pdf("SINT Preguntas."), rol="cuestionario", version="unica")
    montaje.drenar()

    assert montaje.avisos() == [_aviso(PLURALES)]

    # Un cuestionario que no está vigente no cubre la fuente; el orden es el del YAML.
    montaje.corregir(cuestionario, vigencia=SUSTITUIDO)

    assert montaje.avisos() == [_aviso(FUENTE_FALTANTE), _aviso(PLURALES)]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:proponentes-plurales")
@pytest.mark.parametrize(
    "linea",
    [
        "SINT Puede presentarse un consorcio.",
        "SINT Puede presentarse una UNIÓN   TEMPORAL.",
        "SINT Puede presentarse una union temporal.",
        "SINT Puede presentarse un Proponente Plural.",
    ],
    ids=["consorcio", "union-con-tilde", "union-sin-tilde", "proponente-plural"],
)
def test_proponentes_plurales(linea: str) -> None:
    montaje = _Montaje()
    montaje.adjuntar("SINT-pliego.pdf", _pdf(linea), rol="pliego", version="definitivo")
    montaje.drenar()

    assert montaje.avisos() == [_aviso(PLURALES)]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:terminos-en-un-documento-sustituido")
def test_terminos_en_un_documento_sustituido() -> None:
    montaje = _Montaje()
    proyecto = montaje.adjuntar(
        "SINT-proyecto.pdf", _pdf("SINT Puede presentarse un consorcio."), rol="pliego", version="proyecto"
    )
    montaje.adjuntar("SINT-definitivo.pdf", _pdf("SINT Responda el cuestionario."), rol="pliego", version="definitivo")
    montaje.drenar()

    assert montaje.avisos() == [_aviso(FUENTE_FALTANTE)]

    # Los avisos salen del estado actual: el mismo documento, vigente, sí cuenta.
    montaje.corregir(proyecto, vigencia=VIGENTE)
    montaje.drenar()

    assert montaje.avisos() == [_aviso(FUENTE_FALTANTE), _aviso(PLURALES)]


# --- Condiciones de publicación -----------------------------------------------------------------------------------


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:pendientes-de-un-documento-sustituido")
def test_pendientes_de_un_documento_sustituido() -> None:
    montaje = _Montaje(dudosos=(REQ_PROYECTO,))
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_PROYECTO), rol="pliego", version="proyecto")
    montaje.drenar()
    assert _condiciones(montaje.publicar()) == ["requisitos_pendientes"]
    montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_DEFINITIVO), rol="pliego", version="definitivo")
    montaje.drenar()
    assert montaje.vigencia(proyecto) == SUSTITUIDO

    _publicada(montaje.publicar())


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:publicar-sin-documentos")
def test_publicar_sin_documentos_vigentes() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar()

    montaje.corregir(anexo, vigencia=SUSTITUIDO)

    assert _condiciones(montaje.publicar()) == ["sin_documentos_vigentes"]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:publicar-sin-documentos")
def test_el_zip_contenedor_no_cuenta_como_documento_vigente() -> None:
    montaje = _Montaje()
    contenedor_zip = montaje.adjuntar("SINT-lote.zip", zip_sint({"SINT-anexo.pdf": _pdf(REQ_ANEXO)}))
    montaje.drenar()
    assert montaje.documento(contenedor_zip)["vigencia"] is None
    listado = montaje.admin.get(f"{montaje.licitacion}/documentos").json()["elementos"]
    (hijo,) = [str(d["id"]) for d in listado if str(d["id"]) != contenedor_zip]

    montaje.corregir(hijo, vigencia=SUSTITUIDO)

    assert _condiciones(montaje.publicar()) == ["sin_documentos_vigentes"]


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:publicar-con-documentos-en-proceso")
def test_un_documento_sustituido_en_cola_no_bloquea() -> None:
    montaje = _Montaje()
    montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    en_cola = montaje.adjuntar("SINT-viejo.pdf", _pdf(REQ_ANEXO_2))
    assert _condiciones(montaje.publicar()) == ["documentos_en_proceso"]

    montaje.corregir(en_cola, vigencia=SUSTITUIDO)

    _publicada(montaje.publicar())


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:publicar-con-un-documento-sin-clasificar")
def test_un_documento_sustituido_sin_clasificar_no_bloquea() -> None:
    montaje = _Montaje(
        etapas=("lectura", "clasificacion", "extraccion", "validacion"),
        clasificaciones={
            "SINT-anexo.pdf": {"rol": "anexo_tecnico", "version": "unica", "categorias": [], "motivo": "SINT"},
            "SINT-dudoso.pdf": {"rol": None, "version": None, "categorias": [], "motivo": "SINT"},
        },
    )
    montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_ANEXO))
    dudoso = montaje.adjuntar("SINT-dudoso.pdf", _pdf(REQ_ANEXO_2))
    montaje.drenar()
    assert _condiciones(montaje.publicar()) == ["documentos_sin_clasificar"]

    montaje.corregir(dudoso, vigencia=SUSTITUIDO)

    _publicada(montaje.publicar())
