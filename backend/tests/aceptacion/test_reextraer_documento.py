"""Aceptación de reextraer los requisitos de un documento (EBI-156, change `reextraer-documento`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se opera por la API con
un `Contenedor.en_memoria(...)`, se corre la cola con `drenar` y se miran la licitación, los documentos, los requisitos
y los trabajos (`listar_ambito_global`, solo para pruebas). Sin modelo real, grabaciones ni servidor de OCR: un
`ClienteSimulado` responde según el texto de cada petición y cada prueba cambia entre extracciones lo que propone.
"""

import dataclasses
import importlib
import io
import re
import uuid
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN, CLAVE_SINT_A, EMPRESA_SINT_A
from tests.fabricas.pdf import pdf_cifrado, pliego_sint
from tests.rutas import RAIZ

CHANGE = "reextraer-documento"
CODIGO_DEMO = "CO1.NTC.10633812"
CODIGO_OTRO = "SINT-HUMO-001"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
MOTIVO = "SINT el requisito no aplica a esta contratacion"
CAUSA_CIFRADO = "lectura:pdf_cifrado"
CON_CLASIFICACION = ("lectura", "clasificacion", "extraccion", "validacion")

# Requisitos sintéticos: una línea cada uno, para que la cita se verifique. `REQ_A2` es el texto de `REQ_A` leído de
# otra forma, y `INVENTADO` no está en ningún documento.
REQ_A = "SINT El proponente debe aportar la garantia de seriedad."
REQ_A2 = "SINT El proponente debe aportar la garantia de cumplimiento."
REQ_B = "SINT El proponente debe aportar el estado financiero."
REQ_C = "SINT El proponente debe entregar la ficha del equipo."
REQ_D = "SINT El proponente debe entregar el manual del equipo."
INVENTADO = "SINT El proponente debe entregar una muestra que el documento no pide."
REQUISITOS = (REQ_A, REQ_A2, REQ_B, REQ_C, REQ_D)


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _pdf(*lineas: str) -> bytes:
    return pliego_sint(1, "\n".join(lineas))


def _servicio_reextraer() -> Any:
    servicios = _importar("secopilot.servicios.documentos")
    assert hasattr(servicios, "reextraer_documento"), "falta `servicios.documentos.reextraer_documento`"
    return servicios.reextraer_documento


def _owner_admin() -> Any:
    return _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION


# --- Montaje ------------------------------------------------------------------------------------------------------


class _Montaje:
    """Contenedor en memoria, clientes HTTP, peticiones enviadas al modelo y un borrador recién creado.

    El modelo simulado propone los `REQUISITOS` que aparezcan en la página pedida, salvo los de `omitidos`, y además los
    `inventados`; `clases` cambia el tipo y la categoría con que propone un texto. La validación no respalda los de
    `dudosos` y mira solo la `<propuesta>`, no los bloques vecinos del fragmento. Una petición cuyo `(prompt_id, texto)`
    esté en `rotas` recibe una salida que incumple el esquema. La clasificación responde según el nombre de archivo.
    """

    def __init__(
        self,
        *,
        dudosos: tuple[str, ...] = (),
        etapas: tuple[str, ...] = ("lectura", "extraccion", "validacion"),
        clasificaciones: dict[str, dict[str, Any]] | None = None,
        motor_ocr: Any = None,
    ) -> None:
        modelo = _importar("secopilot.ia.modelo")
        self.peticiones: list[Any] = []
        self.dudosos = set(dudosos)
        self.omitidos: set[str] = set()
        self.inventados: list[str] = []
        self.rotas: set[tuple[str, str]] = set()
        self.clases: dict[str, tuple[str, str]] = {}
        roles = dict(clasificaciones or {})
        montaje = self

        def _respuesta(peticion: Any) -> dict[str, Any]:
            crudo = "\n".join(m.contenido for m in peticion.mensajes)
            enviado = _normalizado(crudo)
            propio = enviado
            if peticion.prompt_id == "validacion":
                propio = enviado.split("<propuesta>")[1].split("</propuesta>")[0]
            if any(peticion.prompt_id == prompt and texto in propio for prompt, texto in montaje.rotas):
                return {"SINT": "salida que incumple el esquema"}
            if peticion.prompt_id == "clasificacion":
                (nombre,) = [n for n in roles if n in enviado]
                return roles[nombre]
            if peticion.prompt_id == "validacion":
                return {"respalda": not any(d in propio for d in montaje.dudosos), "motivo": "SINT motivo"}
            pagina = re.search(r"Página (\d+):", crudo)
            assert pagina is not None, "la petición de extracción debe decir la página"
            textos = [t for t in REQUISITOS if t in enviado and t not in montaje.omitidos] + montaje.inventados
            propuestas = []
            for texto in textos:
                tipo, categoria = montaje.clases.get(texto, ("habilitante", "documental"))
                propuestas.append(
                    {"texto_literal": texto, "pagina": int(pagina[1]), "tipo": tipo, "categoria": categoria}
                )
            return {"requisitos": propuestas}

        class Dirigido(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
            def completar(self, peticion: Any, intento: int = 0) -> Any:
                montaje.peticiones.append(peticion)
                return modelo.ClienteSimulado([_respuesta(peticion)]).completar(peticion, intento)

        opciones: dict[str, Any] = {} if motor_ocr is None else {"motor_ocr": motor_ocr}
        self.contenedor = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas=set(etapas),
            cliente_modelo=modelo.ClienteValidado(
                Dirigido([]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
            ),
            **opciones,
        )
        self.contenedor.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
        self.contenedor.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
        self.admin = self._cliente("admin", CLAVE_ADMIN)
        self.empresa = self._cliente("SINT-A", CLAVE_SINT_A)
        self.id = self.crear_licitacion()
        self.licitacion = f"{RUTA_LICITACIONES}/{self.id}"

    def _cliente(self, usuario: str, clave: str) -> Any:
        from fastapi.testclient import TestClient

        app = _importar("secopilot.api.app").crear_app(self.contenedor)
        cliente = TestClient(app, headers=dict(CABECERA_CSRF))
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
        return cliente

    def crear_licitacion(self, codigo: str = CODIGO_DEMO) -> str:
        consulta = self.admin.get("/api/v1/secop/procesos", params={"codigo": codigo})
        assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
        creada = self.admin.post(
            RUTA_LICITACIONES, json={"codigo": codigo, "url_proceso": consulta.json()["fichas"][0]["url"]}
        )
        assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
        return str(creada.json()["id"])

    # --- Documentos -----------------------------------------------------------------------------------------------

    def adjuntar(self, nombre: str, contenido: bytes, **clasificacion: str) -> str:
        """Sube un documento y, si se pide, fija su clasificación antes de drenar la cola."""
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

    def retirar(self, documento_id: str) -> None:
        respuesta = self.admin.delete(f"{self.licitacion}/documentos/{documento_id}")
        assert respuesta.status_code == 200, f"retirar devolvió {respuesta.status_code}: {respuesta.text}"

    def documentos(self) -> list[dict[str, Any]]:
        respuesta = self.admin.get(f"{self.licitacion}/documentos", params={"limite": 100})
        assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def documento(self, documento_id: str) -> dict[str, Any]:
        (documento,) = [d for d in self.documentos() if str(d["id"]) == documento_id]
        return documento

    def bloques(self, documento_id: str) -> list[dict[str, Any]]:
        respuesta = self.admin.get(f"{self.licitacion}/documentos/{documento_id}/bloques", params={"limite": 200})
        assert respuesta.status_code == 200
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def texto_leido(self, documento_id: str) -> str:
        return _normalizado(" ".join(b["texto"] for b in self.bloques(documento_id)))

    def sustituir_original(self, documento_id: str, contenido: bytes) -> None:
        """Cambia el objeto en el almacén en memoria: la relectura lee otra cosa y la huella del documento no cambia."""
        clave = self.clave(documento_id)
        assert clave in self.contenedor.objetos.claves()
        self.contenedor.objetos.guardar(clave, io.BytesIO(contenido), owner_id=_owner_admin())

    def clave(self, documento_id: str) -> str:
        dominio = _importar("secopilot.dominio.documentos")
        return str(dominio.clave_objeto(uuid.UUID(self.id), uuid.UUID(documento_id)))

    # --- Reextraer ------------------------------------------------------------------------------------------------

    def reextraer(self, documento_id: str) -> Any:
        return self.admin.post(f"{self.licitacion}/documentos/{documento_id}/reextraer")

    def reextraido(self, documento_id: str) -> dict[str, Any]:
        respuesta = self.reextraer(documento_id)
        assert respuesta.status_code == 202, f"reextraer devolvió {respuesta.status_code}: {respuesta.text}"
        cuerpo: dict[str, Any] = respuesta.json()
        return cuerpo

    # --- Trabajos y modelo ----------------------------------------------------------------------------------------

    def drenar(self, etapas: set[str] | None = None) -> None:
        _importar("secopilot.trabajos.worker").drenar(self.contenedor, etapas=etapas)

    def trabajos(self) -> dict[str, Any]:
        ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
        return {str(t.id): t for t in self.contenedor.trabajos.listar_ambito_global(ambito, uuid.UUID(self.id))}

    def nuevos(self, anteriores: dict[str, Any]) -> list[Any]:
        return [t for i, t in self.trabajos().items() if i not in anteriores]

    def enviados(self, prompt_id: str, desde: int = 0) -> list[str]:
        return [
            _normalizado("\n".join(m.contenido for m in p.mensajes))
            for p in self.peticiones[desde:]
            if p.prompt_id == prompt_id
        ]

    # --- Licitación y requisitos ----------------------------------------------------------------------------------

    def detalle(self) -> dict[str, Any]:
        respuesta = self.admin.get(self.licitacion)
        assert respuesta.status_code == 200, f"el detalle devolvió {respuesta.status_code}"
        cuerpo: dict[str, Any] = respuesta.json()
        return cuerpo

    def requisitos(self, documento_id: str | None = None, cliente: Any = None, **parametros: Any) -> list[Any]:
        respuesta = (cliente or self.admin).get(f"{self.licitacion}/requisitos", params={"limite": 100, **parametros})
        assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
        elementos: list[Any] = sorted(respuesta.json()["elementos"], key=lambda r: str(r["id"]))
        return [r for r in elementos if documento_id is None or r["documento_id"] == documento_id]

    def por_texto(self, documento_id: str) -> dict[str, dict[str, Any]]:
        requisitos = self.requisitos(documento_id)
        resultado = {_normalizado(r["texto_literal"]): r for r in requisitos}
        assert len(resultado) == len(requisitos), "hay requisitos repetidos en el documento"
        return resultado

    def cuentan(self, documento_id: str) -> dict[str, bool | None]:
        return {t: r.get("en_ultima_extraccion") for t, r in self.por_texto(documento_id).items()}

    def decidir(self, requisito_id: str, accion: str) -> None:
        cuerpo = {"accion": accion, "motivo": MOTIVO} if accion == "descartar" else {"accion": accion}
        respuesta = self.admin.patch(f"{self.licitacion}/requisitos/{requisito_id}", json=cuerpo)
        assert respuesta.status_code == 200, f"la decisión devolvió {respuesta.status_code}: {respuesta.text}"

    def publicar(self) -> Any:
        return self.admin.post(f"{self.licitacion}/publicar")

    def publicada(self) -> None:
        respuesta = self.publicar()
        assert respuesta.status_code == 200, f"publicar devolvió {respuesta.status_code}: {respuesta.text}"

    def instantanea(self) -> dict[str, Any]:
        return {
            "licitacion": self.detalle(),
            "documentos": self.documentos(),
            "requisitos": self.requisitos(),
            "trabajos": {
                i: (t.etapa.value, t.estado.value, t.intentos, t.causa_fallo) for i, t in self.trabajos().items()
            },
            "objetos": self.contenedor.objetos.claves(),
        }


def _problema(respuesta: Any, status: int, tipo: str) -> dict[str, Any]:
    assert respuesta.status_code == status, f"se esperaba {status} `{tipo}` y devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    assert cuerpo["type"].endswith(f"/{tipo}"), f"problema {cuerpo['type']}"
    return cuerpo


def _condiciones(respuesta: Any) -> list[str]:
    condiciones: list[str] = _problema(respuesta, 409, "publicacion-no-permitida")["condiciones_incumplidas"]
    return condiciones


def _decision(requisito: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(requisito[c] for c in ("estado_revision", "decidido_por", "decidido_en", "motivo_descarte"))


def _etapas_y_revision(trabajos: list[Any]) -> list[tuple[str, Any]]:
    return sorted((t.etapa.value, getattr(t, "revision_unidad", None)) for t in trabajos)


def _un_documento(montaje: _Montaje, *lineas: str) -> str:
    """Un anexo vigente con esas líneas, ya procesado."""
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(*lineas), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    return anexo


# --- Reextraer ----------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_reextraer_un_documento(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    primero = montaje.adjuntar("SINT-anexo-1.pdf", _pdf(REQ_A, REQ_B), rol="anexo_tecnico", version="unica")
    segundo = montaje.adjuntar("SINT-anexo-2.pdf", _pdf(REQ_C), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    assert [d.get("revision") for d in montaje.documentos()] == [1, 1]
    assert [r.get("en_ultima_extraccion") for r in montaje.requisitos()] == [True, True, True]
    otro_documento = montaje.documento(segundo)
    otros_requisitos = montaje.requisitos(segundo)
    anteriores = montaje.trabajos()
    llamadas = len(montaje.peticiones)
    abiertos: list[str] = []
    abrir = montaje.contenedor.objetos.abrir

    def anotar_lectura(clave: str, *args: Any, **kwargs: Any) -> Any:
        abiertos.append(clave)
        return abrir(clave, *args, **kwargs)

    monkeypatch.setattr(montaje.contenedor.objetos, "abrir", anotar_lectura)

    cuerpo = montaje.reextraido(primero)

    assert (str(cuerpo["id"]), cuerpo["estado"], cuerpo["revision"]) == (primero, "en_cola", 2)
    nuevos = montaje.nuevos(anteriores)
    assert _etapas_y_revision(nuevos) == [("lectura", 2)]
    assert str(nuevos[0].unidad_id) == primero
    montaje.drenar()

    nuevos = montaje.nuevos(anteriores)
    assert _etapas_y_revision(nuevos) == [("extraccion", 2), ("lectura", 2), ("validacion", 2), ("validacion", 2)]
    assert {t.estado.value for t in nuevos} == {"hecho"}
    assert {t.version_ambito for t in nuevos} == {1}, "la versión de la licitación no sube"
    assert {i: montaje.trabajos()[i] for i in anteriores} == anteriores, "se tocó un trabajo anterior"
    assert abiertos == [montaje.clave(primero)], "se vuelve a leer desde el original, y solo ese"
    assert len(montaje.enviados("extraccion", llamadas)) == 1
    validados = montaje.enviados("validacion", llamadas)
    assert len(validados) == 2
    assert not any(REQ_C in v.split("</propuesta>")[0] for v in validados)
    documento = montaje.documento(primero)
    assert (documento["estado"], documento["revision"]) == ("procesado", 2)
    assert montaje.documento(segundo) == otro_documento
    assert montaje.requisitos(segundo) == otros_requisitos
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_cada_reextraccion_sube_la_revision_y_sustituye_los_descartados() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    assert montaje.documento(anexo)["requisitos_descartados"] == 0

    montaje.inventados = [INVENTADO]
    assert montaje.reextraido(anexo)["revision"] == 2
    montaje.drenar()
    assert montaje.documento(anexo)["requisitos_descartados"] == 1

    montaje.inventados = []
    assert montaje.reextraido(anexo)["revision"] == 3
    montaje.drenar()
    documento = montaje.documento(anexo)
    assert (documento["estado"], documento["revision"], documento["requisitos_descartados"]) == ("procesado", 3, 0)
    assert montaje.cuentan(anexo) == {REQ_A: True}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_reextraer_repite_la_clasificacion_y_conserva_la_correccion() -> None:
    montaje = _Montaje(
        etapas=CON_CLASIFICACION,
        clasificaciones={"SINT-anexo.pdf": {"rol": "formato", "version": "unica", "categorias": [], "motivo": "SINT"}},
    )
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    montaje.corregir(anexo, rol="anexo_tecnico")
    montaje.drenar()
    anteriores = montaje.trabajos()
    llamadas = len(montaje.peticiones)

    montaje.reextraido(anexo)
    montaje.drenar()

    assert _etapas_y_revision(montaje.nuevos(anteriores)) == [
        ("clasificacion", 2),
        ("extraccion", 2),
        ("lectura", 2),
        ("validacion", 2),
    ]
    assert len(montaje.enviados("clasificacion", llamadas)) == 1
    documento = montaje.documento(anexo)
    assert (documento["rol"]["sistema"], documento["rol"]["usuario"]) == ("formato", "anexo_tecnico")


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_el_estado_y_el_trabajo_fallido_son_los_de_la_revision_mas_alta() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    anteriores = montaje.trabajos()
    montaje.rotas.add(("extraccion", REQ_A))

    montaje.reextraido(anexo)
    montaje.drenar()

    (fallido,) = [t for t in montaje.nuevos(anteriores) if t.etapa.value == "extraccion"]
    documento = montaje.documento(anexo)
    assert (documento["estado"], documento["trabajo_fallido_id"]) == ("extraccion_fallida", str(fallido.id))
    assert montaje.cuentan(anexo) == {REQ_A: True}, "sigue contando la última extracción hecha"
    assert montaje.requisitos(solo_vigentes=True) == montaje.requisitos()

    montaje.rotas.clear()
    cuerpo = montaje.reextraido(anexo)

    assert (cuerpo["revision"], cuerpo["estado"]) == (3, "en_cola")
    assert cuerpo["trabajo_fallido_id"] is None
    assert cuerpo["causa_fallo"] is None
    montaje.drenar()
    documento = montaje.documento(anexo)
    assert (documento["estado"], documento["trabajo_fallido_id"]) == ("procesado", None)
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_si_la_relectura_falla_siguen_contando_las_propuestas_anteriores() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    antes = montaje.requisitos()
    anteriores = montaje.trabajos()
    montaje.sustituir_original(anexo, pdf_cifrado())

    montaje.reextraido(anexo)
    montaje.drenar()

    (fallido,) = montaje.nuevos(anteriores)
    documento = montaje.documento(anexo)
    assert (documento["estado"], documento["causa_fallo"]) == ("error_lectura", CAUSA_CIFRADO)
    assert documento["trabajo_fallido_id"] == str(fallido.id)
    assert montaje.requisitos() == antes
    assert montaje.cuentan(anexo) == {REQ_A: True}
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_reextraer_un_documento_sustituido_lo_relee_sin_extraer_hasta_que_vuelve_a_estar_vigente() -> None:
    montaje = _Montaje()
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_A), rol="pliego", version="proyecto")
    montaje.drenar()
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_B), rol="pliego", version="definitivo")
    montaje.drenar()
    anteriores = montaje.trabajos()
    llamadas = len(montaje.peticiones)

    assert montaje.reextraido(proyecto)["revision"] == 2
    montaje.drenar()

    assert _etapas_y_revision(montaje.nuevos(anteriores)) == [("lectura", 2)]
    assert len(montaje.peticiones) == llamadas, "un documento sustituido no se envía a extraer"
    assert montaje.documento(proyecto)["estado"] == "procesado"
    (propuesta,) = montaje.requisitos(proyecto)
    assert (propuesta["documento_vigente"], propuesta["en_ultima_extraccion"]) == (False, True)

    montaje.retirar(definitivo)
    montaje.drenar()

    extracciones = [t for t in montaje.nuevos(anteriores) if t.etapa.value == "extraccion"]
    assert [(str(t.unidad_id), t.revision_unidad) for t in extracciones] == [(proyecto, 2)]
    (vigente,) = montaje.requisitos(proyecto)
    assert vigente["id"] == propuesta["id"]
    assert (vigente["documento_vigente"], vigente["en_ultima_extraccion"]) == (True, True)


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_reextraer_un_documento_retirado() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    montaje.retirar(anexo)
    estado = montaje.instantanea()

    _problema(montaje.reextraer(anexo), 409, "documento-retirado")

    assert montaje.instantanea() == estado
    assert montaje.documento(anexo)["revision"] == 1


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
@pytest.mark.parametrize(
    "situacion", ["lectura_pendiente", "lectura_en_curso", "clasificacion_pendiente", "extraccion_pendiente"]
)
def test_reextraer_un_documento_en_proceso(situacion: str) -> None:
    etapas = CON_CLASIFICACION if situacion == "clasificacion_pendiente" else ("lectura", "extraccion", "validacion")
    montaje = _Montaje(etapas=etapas)
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    if situacion == "lectura_en_curso":
        lectura = _importar("secopilot.dominio.trabajos").Etapa.lectura
        assert _importar("secopilot.trabajos.cola").reclamar(montaje.contenedor, {lectura}) is not None
    elif situacion != "lectura_pendiente":
        montaje.drenar(etapas={"lectura"})
    etapa, _, estado_trabajo = situacion.partition("_")
    assert (etapa, estado_trabajo) in {(t.etapa.value, t.estado.value) for t in montaje.trabajos().values()}
    estado = montaje.instantanea()

    _problema(montaje.reextraer(anexo), 409, "documento-en-proceso")

    assert montaje.instantanea() == estado


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_las_validaciones_pendientes_no_impiden_reextraer() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.drenar(etapas={"lectura", "extraccion"})
    assert ("validacion", "pendiente") in {(t.etapa.value, t.estado.value) for t in montaje.trabajos().values()}

    assert montaje.reextraido(anexo)["revision"] == 2
    montaje.drenar()

    assert montaje.por_texto(anexo)[REQ_A]["estado_revision"] == "validado_automaticamente"
    assert montaje.cuentan(anexo) == {REQ_A: True}
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reextraer-un-documento")
def test_reextraer_un_documento_ajeno_o_sin_permiso() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    otra = montaje.crear_licitacion(CODIGO_OTRO)
    estado = montaje.instantanea()

    for ruta in (
        f"{montaje.licitacion}/documentos/{uuid.uuid4()}/reextraer",
        f"{RUTA_LICITACIONES}/{otra}/documentos/{anexo}/reextraer",
    ):
        _problema(montaje.admin.post(ruta), 404, "documento-no-encontrado")
    ajeno = montaje.empresa.post(f"{montaje.licitacion}/documentos/{anexo}/reextraer")
    _problema(ajeno, 403, "perfil-no-autorizado")

    assert montaje.instantanea() == estado


# --- Publicar mientras se reextrae --------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:documento-en-procesamiento-durante-la-reextraccion")
def test_documento_en_procesamiento_durante_la_reextraccion() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)

    montaje.reextraido(anexo)

    assert montaje.documento(anexo)["estado"] == "en_cola"
    assert _condiciones(montaje.publicar()) == ["documentos_en_proceso"]
    assert montaje.cuentan(anexo) == {REQ_A: True}, "mientras dura siguen contando las anteriores"
    _problema(montaje.reextraer(anexo), 409, "documento-en-proceso")
    assert montaje.documento(anexo)["revision"] == 2

    lectura = _importar("secopilot.dominio.trabajos").Etapa.lectura
    assert _importar("secopilot.trabajos.cola").reclamar(montaje.contenedor, {lectura}) is not None
    assert montaje.documento(anexo)["estado"] == "en_procesamiento"
    assert _condiciones(montaje.publicar()) == ["documentos_en_proceso"]
    assert montaje.detalle()["estado"] == "borrador"


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:documento-en-procesamiento-durante-la-reextraccion")
@pytest.mark.parametrize("hasta", [("lectura",), ("lectura", "extraccion")], ids=["sin_extraer", "sin_validar"])
def test_no_se_publica_a_mitad_de_la_cadena(hasta: tuple[str, ...]) -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    montaje.reextraido(anexo)

    montaje.drenar(etapas=set(hasta))

    assert "documentos_en_proceso" in _condiciones(montaje.publicar())
    montaje.drenar()
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:documento-en-procesamiento-durante-la-reextraccion")
def test_reextraer_mientras_se_comprueba_la_publicacion_no_deja_publicar(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    reextraer = _servicio_reextraer()
    requisitos = montaje.contenedor.requisitos
    original = requisitos.pendientes
    resultados: list[Any] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not resultados:
            resultados.append(
                reextraer(montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(anexo), owner_id=_owner_admin())
            )
        return original(*args, **kwargs)

    monkeypatch.setattr(requisitos, "pendientes", envoltura)

    condiciones = _condiciones(montaje.publicar())

    assert [r.estado.value for r in resultados] == ["en_cola"]
    assert condiciones == ["cambios_concurrentes"]
    assert montaje.detalle()["estado"] == "borrador"


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:reextraer-en-una-licitacion-publicada")
@pytest.mark.parametrize("momento", ["antes_de_anotar", "despues_de_anotar"])
def test_publicar_a_la_vez_que_se_reextrae_no_deja_una_publicada_reextrayendo(
    momento: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    reextraer = _servicio_reextraer()
    publicacion = _importar("secopilot.servicios.publicacion")
    publicada_error = _importar("secopilot.servicios.licitaciones").LicitacionPublicada
    requisitos = montaje.requisitos()
    licitaciones = montaje.contenedor.licitaciones
    anotar = licitaciones.anotar_cambio
    intentos: list[bool] = []

    def publicar() -> None:
        intentos.append(False)
        try:
            publicacion.publicar_licitacion(montaje.contenedor, uuid.UUID(montaje.id), owner_id=_owner_admin())
        except publicacion.PublicacionNoPermitida:
            return
        intentos[-1] = True

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if momento == "antes_de_anotar" and not intentos:
            publicar()
        resultado = anotar(*args, **kwargs)
        if momento == "despues_de_anotar" and not intentos:
            publicar()
        return resultado

    monkeypatch.setattr(licitaciones, "anotar_cambio", envoltura)
    try:
        reextraer(montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(anexo), owner_id=_owner_admin())
        reextraido = True
    except publicada_error:
        reextraido = False

    assert intentos, "la reextracción no anotó el cambio en el borrador"
    (publicada,) = intentos
    assert publicada is not reextraido, "o se publica o se reextrae"
    assert (montaje.detalle()["estado"] == "publicada") is publicada
    pendientes = [t for t in montaje.trabajos().values() if t.estado.value == "pendiente"]
    assert len(pendientes) == (1 if reextraido else 0)
    if publicada:
        montaje.drenar()
        assert montaje.requisitos() == requisitos


# --- Conservación por huella --------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-con-la-misma-huella")
def test_propuesta_con_la_misma_huella() -> None:
    montaje = _Montaje(dudosos=(REQ_A, REQ_B))
    anexo = _un_documento(montaje, REQ_A, REQ_B)
    montaje.decidir(montaje.por_texto(anexo)[REQ_A]["id"], "confirmar")
    montaje.decidir(montaje.por_texto(anexo)[REQ_B]["id"], "descartar")
    antes = montaje.por_texto(anexo)

    montaje.reextraido(anexo)
    montaje.drenar()

    despues = montaje.por_texto(anexo)
    assert len(montaje.requisitos()) == 2, "hay propuestas duplicadas"
    for texto in (REQ_A, REQ_B):
        assert (despues[texto]["id"], despues[texto]["huella"]) == (antes[texto]["id"], antes[texto]["huella"])
        assert _decision(despues[texto]) == _decision(antes[texto])
        assert despues[texto]["en_ultima_extraccion"] is True
        assert despues[texto]["bloque_id"] in {b["id"] for b in montaje.bloques(anexo)}, "apunta a un bloque borrado"
    assert [despues[t]["estado_revision"] for t in (REQ_A, REQ_B)] == ["confirmado", "descartado"]
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-con-la-misma-huella")
def test_la_fila_conservada_toma_los_datos_de_la_nueva_extraccion_y_se_vuelve_a_validar() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    antes = montaje.por_texto(anexo)[REQ_A]
    assert antes["estado_revision"] == "validado_automaticamente"
    montaje.clases[REQ_A] = ("especificacion_tecnica", "tecnica")
    montaje.dudosos.add(REQ_A)

    montaje.reextraido(anexo)
    montaje.drenar()

    despues = montaje.por_texto(anexo)[REQ_A]
    assert despues["id"] == antes["id"]
    assert (despues["tipo"], despues["categoria"]) == ("especificacion_tecnica", "tecnica")
    assert despues["estado_revision"] == "pendiente_revision"
    assert _condiciones(montaje.publicar()) == ["requisitos_pendientes"]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-con-la-misma-huella")
def test_una_decision_tomada_mientras_se_reextrae_se_conserva() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    anexo = _un_documento(montaje, REQ_A)
    antes = montaje.por_texto(anexo)[REQ_A]

    montaje.reextraido(anexo)
    montaje.decidir(antes["id"], "confirmar")
    montaje.drenar()

    despues = montaje.por_texto(anexo)[REQ_A]
    assert (despues["id"], despues["estado_revision"]) == (antes["id"], "confirmado")
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-con-la-misma-huella")
def test_reextraer_un_reemplazo_no_toca_las_propuestas_del_documento_anterior() -> None:
    montaje = _Montaje()
    anterior = _un_documento(montaje, REQ_A)
    partes = {"archivo": ("SINT-nuevo.pdf", _pdf(REQ_A, REQ_B), "application/octet-stream")}
    reemplazo = montaje.admin.put(f"{montaje.licitacion}/documentos/{anterior}", files=partes)
    assert reemplazo.status_code == 201, f"reemplazar devolvió {reemplazo.status_code}: {reemplazo.text}"
    nuevo = str(reemplazo.json()["id"])
    montaje.drenar()
    (vieja,) = montaje.requisitos(anterior)
    propias = montaje.por_texto(nuevo)
    assert propias[REQ_A]["huella"] == vieja["huella"], "comparten linaje"

    montaje.reextraido(nuevo)
    montaje.drenar()

    assert montaje.requisitos(anterior) == [vieja]
    assert {t: r["id"] for t, r in montaje.por_texto(nuevo).items()} == {t: r["id"] for t, r in propias.items()}


# --- Lo que ya no aparece -----------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-que-ya-no-aparece")
def test_propuesta_que_ya_no_aparece() -> None:
    montaje = _Montaje(dudosos=(REQ_B, REQ_C), etapas=("lectura", "extraccion", "validacion", "valoracion"))
    anexo = _un_documento(montaje, REQ_A, REQ_B, REQ_C)
    montaje.decidir(montaje.por_texto(anexo)[REQ_B]["id"], "confirmar")
    antes = montaje.por_texto(anexo)
    montaje.omitidos = {REQ_B, REQ_C}
    llamadas = len(montaje.peticiones)

    montaje.reextraido(anexo)
    montaje.drenar()

    despues = montaje.por_texto(anexo)
    assert {t: r["id"] for t, r in despues.items()} == {t: r["id"] for t, r in antes.items()}
    assert montaje.cuentan(anexo) == {REQ_A: True, REQ_B: False, REQ_C: False}
    assert [despues[t]["documento_vigente"] for t in (REQ_A, REQ_B, REQ_C)] == [True, False, False]
    assert _decision(despues[REQ_B]) == _decision(antes[REQ_B])
    assert len(montaje.enviados("validacion", llamadas)) == 1, "solo se validan las que cuentan"
    assert [r["id"] for r in montaje.requisitos(solo_vigentes=True)] == [antes[REQ_A]["id"]]
    assert montaje.detalle()["avisos"] == [], "el documento sigue vigente"
    confirmacion = montaje.admin.post(f"{montaje.licitacion}/requisitos/confirmar-pendientes")
    assert confirmacion.status_code == 200
    assert confirmacion.json() == {"confirmados": 0}, "lo que ya no aparece no está pendiente"
    assert montaje.por_texto(anexo)[REQ_C]["estado_revision"] == antes[REQ_C]["estado_revision"]

    montaje.publicada()

    filtros: tuple[dict[str, Any], ...] = ({}, {"solo_vigentes": False})
    for parametros in filtros:
        vistos = montaje.requisitos(cliente=montaje.empresa, **parametros)
        assert [r["id"] for r in vistos] == [antes[REQ_A]["id"]]
    oculto = montaje.empresa.get(f"{montaje.licitacion}/requisitos/{antes[REQ_B]['id']}")
    _problema(oculto, 404, "requisito-no-encontrado")
    abierta = montaje.empresa.post(RUTA_POSTULACIONES, json={"licitacion_id": montaje.id})
    assert abierta.status_code == 201, f"aplicar devolvió {abierta.status_code}"
    assert [r["requisito_id"] for r in abierta.json()["requisitos"]] == [antes[REQ_A]["id"]]
    postulacion = f"{RUTA_POSTULACIONES}/{abierta.json()['id']}"
    assert montaje.empresa.post(f"{postulacion}/confirmar").status_code == 202
    montaje.drenar()
    resultados = montaje.empresa.get(f"{postulacion}/resultados", params={"limite": 100})
    assert resultados.status_code == 200
    assert [r["requisito_id"] for r in resultados.json()["elementos"]] == [antes[REQ_A]["id"]]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:propuesta-que-ya-no-aparece")
def test_una_extraccion_sin_propuestas_deja_sin_contar_las_anteriores_y_si_reaparecen_vuelven() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    anexo = _un_documento(montaje, REQ_A)
    montaje.decidir(montaje.por_texto(anexo)[REQ_A]["id"], "confirmar")
    antes = montaje.por_texto(anexo)[REQ_A]
    montaje.omitidos = {REQ_A}

    montaje.reextraido(anexo)
    montaje.drenar()

    assert montaje.cuentan(anexo) == {REQ_A: False}
    assert montaje.requisitos(solo_vigentes=True) == []

    montaje.omitidos = set()
    montaje.reextraido(anexo)
    montaje.drenar()

    despues = montaje.por_texto(anexo)[REQ_A]
    assert (despues["id"], despues["en_ultima_extraccion"]) == (antes["id"], True)
    assert _decision(despues) == _decision(antes)


# --- Relectura ----------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:texto-leido-distinto")
def test_texto_leido_distinto() -> None:
    montaje = _Montaje(dudosos=(REQ_A, REQ_A2))
    anexo = _un_documento(montaje, REQ_A, REQ_B)
    montaje.decidir(montaje.por_texto(anexo)[REQ_A]["id"], "confirmar")
    antes = montaje.por_texto(anexo)
    montaje.sustituir_original(anexo, _pdf(REQ_A2, REQ_B))

    montaje.reextraido(anexo)
    montaje.drenar()

    assert REQ_A2 in montaje.texto_leido(anexo)
    assert REQ_A not in montaje.texto_leido(anexo)
    despues = montaje.por_texto(anexo)
    assert montaje.cuentan(anexo) == {REQ_A: False, REQ_A2: True, REQ_B: True}
    nueva = despues[REQ_A2]
    assert nueva["id"] != antes[REQ_A]["id"]
    assert nueva["huella"] != antes[REQ_A]["huella"]
    assert (nueva["estado_revision"], nueva["decidido_por"]) == ("pendiente_revision", None)
    assert despues[REQ_B]["id"] == antes[REQ_B]["id"]
    assert _decision(despues[REQ_A]) == _decision(antes[REQ_A])
    detalle = montaje.admin.get(f"{montaje.licitacion}/requisitos/{antes[REQ_A]['id']}")
    assert detalle.status_code == 200, f"el detalle devolvió {detalle.status_code}"
    assert detalle.json()["fragmento_citado"] == antes[REQ_A]["fragmento_citado"]
    assert _condiciones(montaje.publicar()) == ["requisitos_pendientes"], "la nueva está pendiente"


class _MotorQueMejora:
    """El motor determinista, salvo que la primera vez lee mal la página: da `REQ_A` donde dice `REQ_A2`."""

    def __init__(self) -> None:
        self._motor = _importar("secopilot.lectores.ocr").MotorOcrDeterminista()
        self.version: str = self._motor.version
        self.paginas: list[int] = []

    def reconocer(self, entrada: Any) -> Any:
        self.paginas.append(entrada.numero_pagina)
        pagina = self._motor.reconocer(entrada)
        if len(self.paginas) > 1:
            return pagina
        return dataclasses.replace(pagina, bloques=[dataclasses.replace(b, texto=REQ_A) for b in pagina.bloques])


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:texto-leido-distinto")
def test_la_relectura_no_usa_la_cache_de_ocr() -> None:
    motor = _MotorQueMejora()
    montaje = _Montaje(motor_ocr=motor)
    contenido = pliego_sint(1, paginas_sin_texto=(1,), texto_ocr={1: REQ_A2})
    anexo = montaje.adjuntar("SINT-escaneado.pdf", contenido, rol="anexo_tecnico", version="unica")
    montaje.drenar()
    assert set(montaje.por_texto(anexo)) == {REQ_A}
    assert motor.paginas == [1]

    montaje.reextraido(anexo)
    montaje.drenar()

    assert motor.paginas == [1, 1], "la relectura volvió a pedir la página al motor"
    assert montaje.texto_leido(anexo) == REQ_A2
    assert montaje.cuentan(anexo) == {REQ_A: False, REQ_A2: True}


# --- Publicada ----------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:reextraer-en-una-licitacion-publicada")
def test_reextraer_en_una_licitacion_publicada() -> None:
    montaje = _Montaje()
    anexo = _un_documento(montaje, REQ_A)
    montaje.publicada()
    estado = montaje.instantanea()
    llamadas = len(montaje.peticiones)

    _problema(montaje.reextraer(anexo), 409, "licitacion-publicada")
    montaje.drenar()

    assert montaje.instantanea() == estado
    assert montaje.documento(anexo)["revision"] == 1
    assert len(montaje.peticiones) == llamadas
