"""Aceptación de agregar, retirar, reemplazar y reintentar documentos (EBI-84, change `operar-documentos`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se opera por la API con
un `Contenedor.en_memoria(...)`, se corre la cola con `drenar` y se miran la licitación, los documentos, los requisitos,
los trabajos (`listar_ambito_global`, solo para pruebas) y los objetos en memoria. Sin modelo real, grabaciones ni OCR:
un `ClienteSimulado` responde según el texto y la página de cada petición, no según su orden.

El documento «En cola» sin trabajo se provoca como dice el plan (§4.1): fallan a la vez el encolado y la compensación.
`tests.fabricas.pdf.pliego_sint_variante` (la escribe el dev) se busca al usarla.
"""

import hashlib
import importlib
import io
import re
import threading
import time
import uuid
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN, CLAVE_SINT_A, EMPRESA_SINT_A
from tests.fabricas.pdf import certificado_existencia_sint_a, pdf_cifrado, pliego_sint
from tests.fabricas.zip import zip_sint
from tests.rutas import RAIZ

CHANGE = "operar-documentos"
CODIGO_DEMO = "CO1.NTC.10633812"
CODIGO_OTRO = "SINT-HUMO-001"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_POSTULACIONES = "/api/v1/postulaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
MOTIVO = "SINT el requisito no aplica a esta contratacion"
PENDIENTE = "pendiente_revision"
AVISO_NO_VIGENTE = "propuestas_de_documento_no_vigente"
CAUSA_CIFRADO = "lectura:pdf_cifrado"

# Requisitos sintéticos: una línea cada uno, para que la cita se verifique.
REQ_A = "SINT El proponente debe aportar la garantia de seriedad."
REQ_B = "SINT El proponente debe aportar el estado financiero."
REQ_C = "SINT El proponente debe entregar la ficha del equipo."
REQ_D = "SINT El proponente debe entregar el manual del equipo."
REQ_E = "SINT El proponente debe entregar la muestra del equipo."
REQUISITOS = (REQ_A, REQ_B, REQ_C, REQ_D, REQ_E)


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _pdf(*lineas: str) -> bytes:
    return pliego_sint(1, "\n".join(lineas))


def _fabrica_s1(sufijo: str | None = None) -> bytes:
    """`pliego_sint_s1()` o, con `sufijo`, la variante que cambia la huella sin cambiar el texto (`design.md`)."""
    fabrica = _importar("tests.fabricas.pdf")
    if sufijo is None:
        return bytes(fabrica.pliego_sint_s1())
    assert hasattr(fabrica, "pliego_sint_variante"), "falta la fábrica `pliego_sint_variante(sufijo)` (design)"
    return bytes(fabrica.pliego_sint_variante(sufijo))


# --- Montaje ------------------------------------------------------------------------------------------------------


class _Montaje:
    """Contenedor en memoria, clientes HTTP, peticiones enviadas al modelo y un borrador recién creado.

    El modelo simulado extrae los `REQUISITOS` (y los de `pliego_sint_s1()`) que aparezcan en la página pedida. La
    validación no respalda los de `dudosos`. Una petición cuyo `(prompt_id, texto)` esté en `rotas` recibe una salida
    que incumple el esquema. La clasificación responde según el nombre de archivo de `clasificaciones`.
    """

    def __init__(
        self,
        *,
        dudosos: tuple[str, ...] = (),
        etapas: tuple[str, ...] = ("lectura", "extraccion", "validacion"),
        clasificaciones: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        modelo = _importar("secopilot.ia.modelo")
        fabrica = _importar("tests.fabricas.pdf")
        conocidos = (
            *REQUISITOS,
            fabrica.REQUISITO_EXISTENCIA_S1_11,
            fabrica.REQUISITO_EXPERIENCIA_S1_11,
            fabrica.REQUISITO_SEMBRADO_S1_07,
        )
        peticiones: list[Any] = []
        rotas: set[tuple[str, str]] = set()
        roles = dict(clasificaciones or {})

        def _respuesta(peticion: Any) -> dict[str, Any]:
            crudo = "\n".join(m.contenido for m in peticion.mensajes)
            enviado = _normalizado(crudo)
            # La validación lleva además el fragmento citado, con los bloques vecinos (FR-30): solo cuenta la propuesta.
            propio = enviado.split("<fragmento>")[0]
            if any(peticion.prompt_id == prompt and texto in propio for prompt, texto in rotas):
                return {"SINT": "salida que incumple el esquema"}
            if peticion.prompt_id == "clasificacion":
                (nombre,) = [n for n in roles if n in enviado]
                return roles[nombre]
            if peticion.prompt_id == "validacion":
                respalda = not any(d in propio for d in dudosos)
                return {"respalda": respalda, "motivo": "SINT motivo"}
            pagina = re.search(r"Página (\d+):", crudo)
            assert pagina is not None, "la petición de extracción debe decir la página"
            return {
                "requisitos": [
                    {"texto_literal": t, "pagina": int(pagina[1]), "tipo": "habilitante", "categoria": "documental"}
                    for t in conocidos
                    if t in enviado
                ]
            }

        class Dirigido(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
            def completar(self, peticion: Any, intento: int = 0) -> Any:
                peticiones.append(peticion)
                return modelo.ClienteSimulado([_respuesta(peticion)]).completar(peticion, intento)

        self.peticiones = peticiones
        self.rotas = rotas
        self.contenedor = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas=set(etapas),
            cliente_modelo=modelo.ClienteValidado(
                Dirigido([]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
            ),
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

    def retirar(self, documento_id: str) -> Any:
        return self.admin.delete(f"{self.licitacion}/documentos/{documento_id}")

    def retirado(self, documento_id: str) -> dict[str, Any]:
        respuesta = self.retirar(documento_id)
        assert respuesta.status_code == 200, f"retirar devolvió {respuesta.status_code}: {respuesta.text}"
        cuerpo: dict[str, Any] = respuesta.json()
        return cuerpo

    def reemplazar(self, documento_id: str, contenido: bytes, nombre: str = "SINT-nuevo.pdf") -> Any:
        partes = {"archivo": (nombre, contenido, "application/octet-stream")}
        return self.admin.put(f"{self.licitacion}/documentos/{documento_id}", files=partes)

    def reemplazado(self, documento_id: str, contenido: bytes, nombre: str = "SINT-nuevo.pdf") -> dict[str, Any]:
        respuesta = self.reemplazar(documento_id, contenido, nombre)
        assert respuesta.status_code == 201, f"reemplazar devolvió {respuesta.status_code}: {respuesta.text}"
        cuerpo: dict[str, Any] = respuesta.json()
        return cuerpo

    def documentos(self) -> list[dict[str, Any]]:
        respuesta = self.admin.get(f"{self.licitacion}/documentos", params={"limite": 100})
        assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def documento(self, documento_id: str) -> dict[str, Any]:
        (documento,) = [d for d in self.documentos() if str(d["id"]) == documento_id]
        return documento

    def vigencia(self, documento_id: str) -> str | None:
        valor = self.documento(documento_id)["vigencia"]
        return None if valor is None else str(valor["efectivo"])

    def bloques(self, documento_id: str) -> Any:
        respuesta = self.admin.get(f"{self.licitacion}/documentos/{documento_id}/bloques")
        assert respuesta.status_code == 200
        return respuesta.json()

    def sustituir_original(self, documento_id: str, contenido: bytes) -> None:
        """Cambia el objeto en el almacén en memoria, para que el reintento de la lectura lea otra cosa."""
        clave = _importar("secopilot.dominio.documentos").clave_objeto(uuid.UUID(self.id), uuid.UUID(documento_id))
        owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
        assert clave in self.contenedor.objetos.claves()
        self.contenedor.objetos.guardar(clave, io.BytesIO(contenido), owner_id=owner_id)

    # --- Trabajos y modelo ----------------------------------------------------------------------------------------

    def drenar(self, etapas: set[str] | None = None) -> None:
        _importar("secopilot.trabajos.worker").drenar(self.contenedor, etapas=etapas)

    def trabajos(self) -> dict[str, Any]:
        ambito = _importar("secopilot.dominio.trabajos").Ambito.licitacion
        return {str(t.id): t for t in self.contenedor.trabajos.listar_ambito_global(ambito, uuid.UUID(self.id))}

    def trabajo_de(self, etapa: str, unidad_id: str) -> Any:
        (trabajo,) = [t for t in self.trabajos().values() if t.etapa.value == etapa and str(t.unidad_id) == unidad_id]
        return trabajo

    def extracciones(self, documento_id: str) -> list[str]:
        return [
            str(t.estado.value)
            for t in self.trabajos().values()
            if t.etapa.value == "extraccion" and str(t.unidad_id) == documento_id
        ]

    def veces_enviado(self, texto: str, prompt_id: str = "extraccion") -> int:
        return sum(
            texto in _normalizado("\n".join(m.contenido for m in p.mensajes))
            for p in self.peticiones
            if p.prompt_id == prompt_id
        )

    def reintentar(self, trabajo_id: str) -> Any:
        return self.admin.post(f"{self.licitacion}/trabajos/{trabajo_id}/reintentar")

    def reintentado(self, trabajo_id: str) -> None:
        respuesta = self.reintentar(trabajo_id)
        assert respuesta.status_code == 202, f"reintentar devolvió {respuesta.status_code}: {respuesta.text}"
        assert respuesta.json() == {"trabajo_id": trabajo_id, "estado": "pendiente"}

    def reconciliar(self) -> int:
        cola = _importar("secopilot.trabajos.cola")
        assert hasattr(cola, "reconciliar_documentos_sin_trabajo"), "falta `cola.reconciliar_documentos_sin_trabajo`"
        return int(cola.reconciliar_documentos_sin_trabajo(self.contenedor))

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


def _fallar(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("SINT fallo de infraestructura")


def _huerfano(montaje: _Montaje, contenido: bytes) -> str:
    """Un documento «En cola» sin ningún trabajo: fallan el encolado y la compensación (S2-plan §4.1)."""
    servicio = _importar("secopilot.servicios.documentos")
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    antes = {str(d["id"]) for d in montaje.documentos()}
    contenedor = montaje.contenedor
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(contenedor.trabajos, "encolar", _fallar)
        parche.setattr(contenedor.documentos, "eliminar", _fallar)
        parche.setattr(contenedor.objetos, "eliminar", _fallar)
        archivo = servicio.ArchivoSubido("SINT-huerfano.pdf", io.BytesIO(contenido))
        with pytest.raises(RuntimeError):
            servicio.adjuntar(contenedor, uuid.UUID(montaje.id), [archivo], owner_id=owner_id)
    (documento_id,) = {str(d["id"]) for d in montaje.documentos()} - antes
    assert montaje.documento(documento_id)["estado"] == "en_cola"
    assert not any(str(t.unidad_id) == documento_id for t in montaje.trabajos().values())
    return documento_id


# --- Agregar ------------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-02")
@pytest.mark.scenario(f"{CHANGE}:agregar-a-un-borrador-procesado")
def test_agregar_a_un_borrador_procesado() -> None:
    montaje = _Montaje(dudosos=(REQ_B,))
    primero = montaje.adjuntar("SINT-anexo-1.pdf", _pdf(REQ_A, REQ_B), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    montaje.decidir(montaje.por_texto(primero)[REQ_B]["id"], "confirmar")
    requisitos = montaje.requisitos()
    documento = montaje.documento(primero)
    anteriores = montaje.instantanea()["trabajos"]
    llamadas = len(montaje.peticiones)

    segundo = montaje.adjuntar("SINT-anexo-2.pdf", _pdf(REQ_C), rol="anexo_tecnico", version="unica")

    nuevos = [t for i, t in montaje.trabajos().items() if i not in anteriores]
    assert [(t.etapa.value, str(t.unidad_id)) for t in nuevos] == [("lectura", segundo)]
    montaje.drenar()

    trabajos = montaje.instantanea()["trabajos"]
    assert {i: trabajos[i] for i in anteriores} == anteriores, "se repitió el trabajo de un documento anterior"
    assert len(montaje.peticiones) == llamadas + 2, "una extracción y una validación, las del documento nuevo"
    assert montaje.documento(primero) == documento
    assert montaje.requisitos(primero) == requisitos, "las propuestas anteriores cambiaron"
    assert set(montaje.por_texto(segundo)) == {REQ_C}
    assert len(montaje.requisitos()) == 3


# --- Retirar ------------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_un_documento() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    retirado = montaje.adjuntar("SINT-anexo-1.pdf", _pdf(REQ_A, REQ_B), rol="anexo_tecnico", version="unica")
    queda = montaje.adjuntar("SINT-anexo-2.pdf", _pdf(REQ_C), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    antes = montaje.requisitos()
    bloques = montaje.bloques(retirado)
    objetos = montaje.contenedor.objetos.claves()
    assert montaje.publicar().status_code == 409, "antes de retirar hay un pendiente"

    cuerpo = montaje.retirado(retirado)

    assert str(cuerpo["id"]) == retirado
    assert cuerpo["vigencia"]["efectivo"] == "retirado"
    assert montaje.vigencia(retirado) == "retirado"
    assert montaje.vigencia(queda) == "vigente"
    despues = montaje.requisitos()
    assert [r["id"] for r in despues] == [r["id"] for r in antes], "las propuestas no se borran"
    assert {r["id"]: r["documento_vigente"] for r in despues} == {r["id"]: r["documento_id"] != retirado for r in antes}
    assert montaje.requisitos(solo_vigentes=True) == montaje.requisitos(queda)
    assert [(a["codigo"], a["detalle"]) for a in montaje.detalle()["avisos"]] == [
        (AVISO_NO_VIGENTE, {"documento_id": retirado, "propuestas": 2})
    ]
    assert montaje.bloques(retirado) == bloques, "los bloques se conservan"
    assert montaje.contenedor.objetos.claves() == objetos, "el original sigue en el almacén"

    montaje.publicada()
    assert [_normalizado(r["texto_literal"]) for r in montaje.requisitos(cliente=montaje.empresa)] == [REQ_C]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_manda_sobre_la_vigencia_del_usuario_y_no_se_deshace() -> None:
    montaje = _Montaje()
    contenido = _pdf(REQ_A)
    retirado = montaje.adjuntar("SINT-anexo.pdf", contenido, rol="anexo_tecnico", version="unica", vigencia="vigente")
    queda = montaje.adjuntar("SINT-otro.pdf", _pdf(REQ_B), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    montaje.retirado(retirado)
    assert montaje.vigencia(retirado) == "retirado"
    estado = montaje.instantanea()

    # Retirar otra vez no cambia nada.
    assert montaje.retirado(retirado)["vigencia"]["efectivo"] == "retirado"
    assert montaje.instantanea() == estado
    # Corregir la vigencia no lo recupera.
    montaje.corregir(retirado, vigencia="vigente")
    assert montaje.vigencia(retirado) == "retirado"
    # Volver a adjuntar el mismo archivo es un duplicado, y también reemplazar otro por él.
    partes = [("archivos", ("SINT-otra-vez.pdf", contenido, "application/octet-stream"))]
    subida = montaje.admin.post(f"{montaje.licitacion}/documentos", files=partes)
    assert subida.status_code == 201
    assert [r["causa"] for r in subida.json()["rechazados"]] == ["duplicado"]
    _problema(montaje.reemplazar(queda, contenido), 409, "documento-duplicado")
    _problema(montaje.reemplazar(retirado, _pdf(REQ_C)), 409, "documento-retirado")
    assert montaje.vigencia(retirado) == "retirado"
    assert len(montaje.documentos()) == 2


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_antes_de_extraer_no_llama_al_modelo() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.drenar(etapas={"lectura"})

    montaje.retirado(anexo)
    montaje.drenar()

    assert montaje.veces_enviado(REQ_A) == 0, "se llamó al modelo con un documento retirado"
    assert montaje.requisitos() == []


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_el_definitivo_devuelve_la_vigencia_al_proyecto() -> None:
    montaje = _Montaje()
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_A), rol="pliego", version="proyecto")
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_B), rol="pliego", version="definitivo")
    montaje.drenar()
    assert montaje.vigencia(proyecto) == "sustituido"

    montaje.retirado(definitivo)

    assert montaje.vigencia(proyecto) == "vigente"
    assert montaje.extracciones(proyecto) == ["pendiente"]
    montaje.drenar()
    assert set(montaje.por_texto(proyecto)) == {REQ_A}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_un_zip_retira_sus_hijos_en_la_misma_escritura(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    archivos = {"SINT-a.pdf": _pdf(REQ_A), "SINT-b.pdf": _pdf(REQ_B)}
    contenedor_zip = montaje.adjuntar("SINT-lote.zip", zip_sint(archivos))
    fuera = montaje.adjuntar("SINT-fuera.pdf", _pdf(REQ_C))
    montaje.drenar()
    hijos = [str(d["id"]) for d in montaje.documentos() if str(d["origen_zip_id"]) == contenedor_zip]
    assert len(hijos) == 2
    licitaciones = montaje.contenedor.licitaciones
    original = licitaciones.anotar_cambio
    anotaciones: list[int] = []

    def contar(*args: Any, **kwargs: Any) -> Any:
        anotaciones.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(licitaciones, "anotar_cambio", contar)

    respuesta = montaje.retirar(contenedor_zip)

    assert respuesta.status_code == 200, f"retirar devolvió {respuesta.status_code}"
    assert [montaje.vigencia(h) for h in hijos] == ["retirado", "retirado"]
    assert len(anotaciones) == 1, "el ZIP y sus hijos se retiran en una sola escritura"
    assert montaje.vigencia(fuera) == "vigente"
    assert {_normalizado(r["texto_literal"]): r["documento_vigente"] for r in montaje.requisitos()} == {
        REQ_A: False,
        REQ_B: False,
        REQ_C: True,
    }
    _problema(montaje.reemplazar(contenedor_zip, _pdf(REQ_D)), 409, "documento-retirado")


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_un_documento_ajeno_o_sin_permiso() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    otra = montaje.crear_licitacion(CODIGO_OTRO)

    for ruta in (
        f"{montaje.licitacion}/documentos/{uuid.uuid4()}",
        f"{RUTA_LICITACIONES}/{otra}/documentos/{anexo}",
    ):
        _problema(montaje.admin.delete(ruta), 404, "documento-no-encontrado")
        partes = {"archivo": ("SINT-nuevo.pdf", _pdf(REQ_B), "application/octet-stream")}
        _problema(montaje.admin.put(ruta, files=partes), 404, "documento-no-encontrado")
    _problema(montaje.empresa.delete(f"{montaje.licitacion}/documentos/{anexo}"), 403, "perfil-no-autorizado")
    assert montaje.vigencia(anexo) != "retirado"
    assert len(montaje.documentos()) == 1


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-el-ultimo-documento")
def test_retirar_el_ultimo_documento() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.drenar()

    montaje.retirado(anexo)

    cuerpo = _problema(montaje.publicar(), 409, "publicacion-no-permitida")
    assert cuerpo["condiciones_incumplidas"] == ["sin_documentos_vigentes"]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:retirar-un-documento")
def test_retirar_un_documento_con_la_lectura_pendiente_no_bloquea_publicar() -> None:
    montaje = _Montaje()
    montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    pendiente = montaje.adjuntar("SINT-pendiente.pdf", _pdf(REQ_B))
    assert montaje.trabajo_de("lectura", pendiente).estado.value == "pendiente"
    cuerpo = _problema(montaje.publicar(), 409, "publicacion-no-permitida")
    assert cuerpo["condiciones_incumplidas"] == ["documentos_en_proceso"]

    montaje.retirado(pendiente)

    montaje.publicada()
    assert montaje.detalle()["estado"] == "publicada"


# --- Reemplazar ---------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_reemplazar_un_documento() -> None:
    montaje = _Montaje()
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="definitivo")
    otro = montaje.adjuntar("SINT-otro.pdf", _pdf(REQ_C), rol="formato", version="unica")
    montaje.drenar()
    documento_otro = montaje.documento(otro)
    requisitos_otro = montaje.requisitos(otro)

    cuerpo = montaje.reemplazado(anterior, _pdf(REQ_B))

    nuevo = str(cuerpo["id"])
    assert nuevo not in (anterior, otro)
    assert cuerpo["nombre"] == "SINT-nuevo.pdf"
    assert cuerpo["estado"] == "en_cola"
    assert cuerpo["reemplaza_a"] == anterior
    assert cuerpo["reemplazado_por"] is None
    viejo = montaje.documento(anterior)
    assert viejo["vigencia"]["efectivo"] == "retirado"
    assert viejo["reemplazado_por"] == nuevo
    assert viejo["reemplaza_a"] is None

    montaje.drenar()

    documento = montaje.documento(nuevo)
    assert documento["estado"] == "procesado"
    assert documento["vigencia"]["efectivo"] == "vigente"
    # Hereda las correcciones de administración sobre el rol y la versión.
    assert documento["rol"]["usuario"] == "anexo_tecnico"
    assert documento["version"]["usuario"] == "definitivo"
    assert set(montaje.por_texto(nuevo)) == {REQ_B}
    assert [r["documento_vigente"] for r in montaje.requisitos(anterior)] == [False]
    assert [r["documento_vigente"] for r in montaje.requisitos(nuevo)] == [True]
    assert montaje.documento(otro) == documento_otro
    assert montaje.requisitos(otro) == requisitos_otro
    assert montaje.veces_enviado(REQ_C) == 1


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_el_reemplazo_no_hereda_la_vigencia_y_hereda_las_categorias() -> None:
    montaje = _Montaje()
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.corregir(anterior, categorias=["documental"], vigencia="sustituido")
    montaje.drenar()

    nuevo = str(montaje.reemplazado(anterior, _pdf(REQ_B))["id"])
    montaje.drenar()

    documento = montaje.documento(nuevo)
    assert documento["categorias"]["usuario"] == ["documental"]
    assert documento["vigencia"]["usuario"] is None
    assert documento["vigencia"]["efectivo"] == "vigente"
    assert set(montaje.por_texto(nuevo)) == {REQ_B}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
@pytest.mark.parametrize(
    ("nombre", "contenido", "causa"),
    [
        ("SINT-nuevo.txt", b"SINT texto", "formato_no_admitido"),
        ("SINT-nuevo.pdf", b"SINT no es un PDF", "firma_no_coincide"),
    ],
    ids=["formato", "firma"],
)
def test_un_archivo_rechazado_no_reemplaza(nombre: str, contenido: bytes, causa: str) -> None:
    montaje = _Montaje()
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    estado = montaje.instantanea()

    cuerpo = _problema(montaje.reemplazar(anterior, contenido, nombre), 422, "archivo-rechazado")

    assert cuerpo["causa"] == causa
    assert montaje.instantanea() == estado


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
@pytest.mark.parametrize("falla", ["objetos", "trabajos"])
def test_si_no_se_puede_guardar_el_nuevo_el_anterior_no_cambia(falla: str, monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    estado = montaje.instantanea()
    servicio = _importar("secopilot.servicios.documentos")
    assert hasattr(servicio, "reemplazar_documento"), "falta `servicios.documentos.reemplazar_documento`"
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    metodo = {"objetos": "guardar", "trabajos": "encolar"}[falla]
    monkeypatch.setattr(getattr(montaje.contenedor, falla), metodo, _fallar)

    archivo = servicio.ArchivoSubido("SINT-nuevo.pdf", io.BytesIO(_pdf(REQ_B)))
    with pytest.raises(RuntimeError):
        servicio.reemplazar_documento(
            montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(anterior), archivo, owner_id=owner_id
        )

    monkeypatch.undo()
    assert montaje.instantanea() == estado


def _por_huella(montaje: _Montaje, contenido: bytes) -> list[dict[str, Any]]:
    huella = hashlib.sha256(contenido).hexdigest()
    return [d for d in montaje.documentos() if d["huella_sha256"] == huella]


def _zip_procesado(montaje: _Montaje) -> tuple[str, bytes, bytes, bytes]:
    """`SINT-v1.zip` con `a` y `b` procesados; devuelve `(id del zip, a, b, v2)`, con el mismo `a` y otro `b` en v2."""
    a, b, otro_b = _pdf(REQ_A), _pdf(REQ_B), _pdf(REQ_C)
    v1 = montaje.adjuntar("SINT-v1.zip", zip_sint({"SINT-a.pdf": a, "SINT-b.pdf": b}))
    montaje.drenar()
    return v1, a, b, zip_sint({"SINT-a.pdf": a, "SINT-b.pdf": otro_b})


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_reemplazar_un_zip_conserva_el_hijo_que_no_cambia() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    v1, a, b, contenido_v2 = _zip_procesado(montaje)
    (hijo_a,) = _por_huella(montaje, a)
    montaje.decidir(montaje.por_texto(str(hijo_a["id"]))[REQ_A]["id"], "confirmar")
    decidido = montaje.por_texto(str(hijo_a["id"]))[REQ_A]

    v2 = str(montaje.reemplazado(v1, contenido_v2, "SINT-v2.zip")["id"])
    montaje.drenar()

    filas = _por_huella(montaje, a)
    activas = [d for d in filas if d["vigencia"]["efectivo"] != "retirado"]
    assert len(activas) == 1, "`a.pdf` debe seguir vigente, en una sola fila activa"
    (activa,) = activas
    assert activa["vigencia"]["efectivo"] == "vigente"
    assert str(activa["origen_zip_id"]) == v2
    assert montaje.documento(v2)["rechazados"] == []
    requisito = montaje.por_texto(str(activa["id"]))[REQ_A]
    assert requisito["documento_vigente"] is True
    for campo in ("estado_revision", "decidido_por", "decidido_en", "huella"):
        assert requisito[campo] == decidido[campo], campo
    vigentes = [_normalizado(r["texto_literal"]) for r in montaje.requisitos(solo_vigentes=True)]
    assert sorted(vigentes) == sorted([REQ_A, REQ_C])
    (viejo_b,) = _por_huella(montaje, b)
    assert viejo_b["vigencia"]["efectivo"] == "retirado"
    assert str(viejo_b["origen_zip_id"]) == v1


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_reemplazar_un_zip_no_recupera_un_hijo_retirado_a_mano() -> None:
    montaje = _Montaje()
    v1, a, _, contenido_v2 = _zip_procesado(montaje)
    (hijo_a,) = _por_huella(montaje, a)
    montaje.retirado(str(hijo_a["id"]))

    v2 = str(montaje.reemplazado(v1, contenido_v2, "SINT-v2.zip")["id"])
    montaje.drenar()

    (fila,) = _por_huella(montaje, a)
    assert fila["vigencia"]["efectivo"] == "retirado"
    assert str(fila["origen_zip_id"]) == v1
    assert [r["causa"] for r in montaje.documento(v2)["rechazados"]] == ["duplicado"]
    vigentes = [_normalizado(r["texto_literal"]) for r in montaje.requisitos(solo_vigentes=True)]
    assert vigentes == [REQ_C]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_si_no_se_puede_encolar_el_zip_nuevo_los_hijos_quedan_como_estaban(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    v1, _, _, contenido_v2 = _zip_procesado(montaje)
    estado = montaje.instantanea()
    servicio = _importar("secopilot.servicios.documentos")
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    monkeypatch.setattr(montaje.contenedor.trabajos, "encolar", _fallar)

    archivo = servicio.ArchivoSubido("SINT-v2.zip", io.BytesIO(contenido_v2))
    with pytest.raises(RuntimeError):
        servicio.reemplazar_documento(
            montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(v1), archivo, owner_id=owner_id
        )

    monkeypatch.undo()
    assert montaje.instantanea() == estado


def _pliegos_clasificados_por_el_sistema() -> tuple[_Montaje, str, str]:
    """Un proyecto y su definitivo, con rol y versión puestos por la clasificación; devuelve sus ids."""

    def pliego(version: str) -> dict[str, Any]:
        return {"rol": "pliego", "version": version, "categorias": [], "motivo": "SINT"}

    montaje = _Montaje(
        etapas=("lectura", "clasificacion", "extraccion", "validacion"),
        clasificaciones={
            "SINT-proyecto.pdf": pliego("proyecto"),
            "SINT-definitivo.pdf": pliego("definitivo"),
            "SINT-nuevo.pdf": pliego("definitivo"),
        },
    )
    definitivo = montaje.adjuntar("SINT-definitivo.pdf", _pdf(REQ_B))
    proyecto = montaje.adjuntar("SINT-proyecto.pdf", _pdf(REQ_A))
    montaje.drenar()
    assert montaje.vigencia(proyecto) == "sustituido"
    assert montaje.extracciones(proyecto) == []
    return montaje, proyecto, definitivo


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_reemplazar_el_definitivo_no_devuelve_la_vigencia_al_proyecto() -> None:
    montaje, proyecto, definitivo = _pliegos_clasificados_por_el_sistema()

    cuerpo = montaje.reemplazado(definitivo, _pdf(REQ_C))
    nuevo = str(cuerpo["id"])

    assert montaje.vigencia(proyecto) == "sustituido", "antes de procesar el nuevo, el proyecto no vuelve"
    assert montaje.extracciones(proyecto) == []
    documento = montaje.documento(nuevo)
    for campo, valor in (("rol", "pliego"), ("version", "definitivo")):
        assert documento[campo] is not None, f"el nuevo hereda `{campo}`"
        assert (documento[campo]["sistema"], documento[campo]["usuario"]) == (valor, None), campo
    montaje.drenar()
    assert montaje.vigencia(proyecto) == "sustituido"
    assert montaje.veces_enviado(REQ_A) == 0


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-un-documento")
def test_si_la_lectura_del_nuevo_definitivo_falla_el_proyecto_sigue_sustituido() -> None:
    montaje, proyecto, definitivo = _pliegos_clasificados_por_el_sistema()

    nuevo = str(montaje.reemplazado(definitivo, pdf_cifrado())["id"])
    montaje.drenar()

    assert montaje.documento(nuevo)["estado"] == "error_lectura"
    assert montaje.vigencia(proyecto) == "sustituido"
    assert montaje.extracciones(proyecto) == []
    assert montaje.veces_enviado(REQ_A) == 0


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazo-que-conserva-las-decisiones")
def test_reemplazo_que_conserva_las_decisiones() -> None:
    montaje = _Montaje(dudosos=(REQ_A, REQ_B, REQ_C))
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A, REQ_B, REQ_C), rol="anexo_tecnico", version="unica")
    # El mismo texto en otro documento no recibe las decisiones de este.
    otro = montaje.adjuntar("SINT-otro.pdf", _pdf(REQ_A, REQ_E), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    viejos = montaje.por_texto(anterior)
    montaje.decidir(viejos[REQ_A]["id"], "confirmar")
    montaje.decidir(viejos[REQ_B]["id"], "descartar")
    decididos = montaje.por_texto(anterior)

    nuevo = str(montaje.reemplazado(anterior, _pdf(REQ_A, REQ_B, REQ_C, REQ_D))["id"])
    montaje.drenar()

    nuevos = montaje.por_texto(nuevo)
    assert set(nuevos) == {REQ_A, REQ_B, REQ_C, REQ_D}
    for texto, estado in ((REQ_A, "confirmado"), (REQ_B, "descartado")):
        assert nuevos[texto]["id"] != viejos[texto]["id"]
        assert nuevos[texto]["estado_revision"] == estado, texto
        for campo in ("decidido_por", "decidido_en", "motivo_descarte", "huella"):
            assert nuevos[texto][campo] == decididos[texto][campo], (texto, campo)
    assert nuevos[REQ_B]["motivo_descarte"] == MOTIVO
    assert nuevos[REQ_C]["estado_revision"] == PENDIENTE
    assert nuevos[REQ_C]["decidido_en"] is None
    assert nuevos[REQ_C]["huella"] == viejos[REQ_C]["huella"]
    assert nuevos[REQ_D]["estado_revision"] == "validado_automaticamente"
    assert nuevos[REQ_D]["decidido_en"] is None
    assert montaje.por_texto(otro)[REQ_A]["estado_revision"] == PENDIENTE
    assert montaje.por_texto(otro)[REQ_A]["huella"] != nuevos[REQ_A]["huella"]


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazo-que-conserva-las-decisiones")
def test_las_decisiones_se_conservan_en_una_cadena_de_reemplazos() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    primero = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    montaje.decidir(montaje.por_texto(primero)[REQ_A]["id"], "confirmar")

    segundo = str(montaje.reemplazado(primero, _pdf(REQ_A, REQ_B), "SINT-v2.pdf")["id"])
    montaje.drenar()
    tercero = str(montaje.reemplazado(segundo, _pdf(REQ_A, REQ_C), "SINT-v3.pdf")["id"])
    montaje.drenar()

    assert montaje.por_texto(tercero)[REQ_A]["estado_revision"] == "confirmado"
    assert montaje.documento(tercero)["reemplaza_a"] == segundo
    assert montaje.documento(segundo)["reemplaza_a"] == primero
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazo-que-conserva-las-decisiones")
def test_un_texto_que_cambia_de_unidad_no_conserva_la_decision() -> None:
    montaje = _Montaje(dudosos=(REQ_A,))
    anterior = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    montaje.decidir(montaje.por_texto(anterior)[REQ_A]["id"], "confirmar")
    # La página 1 del nuevo es solo una imagen: el mismo texto queda en la página 2.
    movido = pliego_sint(2, REQ_A, paginas_sin_texto=[1])

    nuevo = str(montaje.reemplazado(anterior, movido)["id"])
    montaje.drenar()

    requisito = montaje.por_texto(nuevo)[REQ_A]
    assert requisito["pagina"] == 2
    assert requisito["estado_revision"] == PENDIENTE
    assert requisito["decidido_en"] is None


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazo-que-conserva-las-decisiones")
def test_la_variante_del_pliego_conserva_las_decisiones() -> None:
    fabrica = _importar("tests.fabricas.pdf")
    existencia, experiencia = fabrica.REQUISITO_EXISTENCIA_S1_11, fabrica.REQUISITO_EXPERIENCIA_S1_11
    montaje = _Montaje(dudosos=(existencia[:40], experiencia[:40]))
    original, variante = _fabrica_s1(), _fabrica_s1("v2")
    assert original != variante
    anterior = montaje.adjuntar("SINT-pliego.pdf", original, rol="pliego", version="definitivo")
    montaje.drenar()
    viejos = {r["pagina"]: r for r in montaje.requisitos(anterior)}
    montaje.decidir(viejos[1]["id"], "confirmar")
    montaje.decidir(viejos[2]["id"], "descartar")

    nuevo = str(montaje.reemplazado(anterior, variante)["id"])
    montaje.drenar()

    nuevos = {r["pagina"]: r for r in montaje.requisitos(nuevo)}
    assert {p: r["estado_revision"] for p, r in nuevos.items()} == {
        1: "confirmado",
        2: "descartado",
        3: "validado_automaticamente",
    }
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reemplazar-por-el-mismo-archivo")
def test_reemplazar_por_el_mismo_archivo() -> None:
    montaje = _Montaje()
    contenido, de_otro = _pdf(REQ_A), _pdf(REQ_B)
    anterior = montaje.adjuntar("SINT-anexo.pdf", contenido)
    montaje.adjuntar("SINT-otro.pdf", de_otro)
    montaje.drenar()
    estado = montaje.instantanea()

    # El propio archivo, con otro nombre, y el de otro documento de la licitación.
    for archivo in (contenido, de_otro):
        _problema(montaje.reemplazar(anterior, archivo), 409, "documento-duplicado")
        assert montaje.instantanea() == estado


# --- Reintentar ---------------------------------------------------------------------------------------------------


def _con_lectura_fallida(montaje: _Montaje) -> tuple[str, str, str]:
    """Un documento procesado y otro cifrado; devuelve `(bueno, fallido, trabajo_fallido_id)`."""
    bueno = montaje.adjuntar("SINT-bueno.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    fallido = montaje.adjuntar("SINT-cifrado.pdf", pdf_cifrado(), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    documento = montaje.documento(fallido)
    assert (documento["estado"], documento["causa_fallo"]) == ("error_lectura", CAUSA_CIFRADO)
    trabajo_id = str(montaje.trabajo_de("lectura", fallido).id)
    return bueno, fallido, trabajo_id


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-una-lectura-fallida")
def test_reintentar_una_lectura_fallida() -> None:
    montaje = _Montaje()
    bueno, fallido, trabajo_id = _con_lectura_fallida(montaje)
    assert montaje.documento(fallido).get("trabajo_fallido_id") == trabajo_id
    assert montaje.documento(bueno)["trabajo_fallido_id"] is None
    documento_bueno = montaje.documento(bueno)
    requisitos = montaje.requisitos()
    anteriores = montaje.instantanea()["trabajos"]
    llamadas = len(montaje.peticiones)
    montaje.sustituir_original(fallido, _pdf(REQ_B))

    montaje.reintentado(trabajo_id)

    trabajo = montaje.trabajos()[trabajo_id]
    assert (trabajo.estado.value, trabajo.intentos) == ("pendiente", 0)
    assert (trabajo.causa_fallo, trabajo.token_reclamo, trabajo.latido) == (None, None, None)
    ahora = montaje.instantanea()["trabajos"]
    assert {i: t for i, t in ahora.items() if i != trabajo_id} == {
        i: t for i, t in anteriores.items() if i != trabajo_id
    }, "solo se vuelve a encolar esa lectura"
    assert montaje.documento(fallido)["estado"] == "en_cola"

    montaje.drenar()

    documento = montaje.documento(fallido)
    assert (documento["estado"], documento["causa_fallo"]) == ("procesado", None)
    assert documento["trabajo_fallido_id"] is None
    assert set(montaje.por_texto(fallido)) == {REQ_B}
    assert montaje.documento(bueno) == documento_bueno
    assert montaje.requisitos(bueno) == requisitos
    assert len(montaje.peticiones) == llamadas + 2, "una extracción y una validación, las del documento releído"


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-una-lectura-fallida")
@pytest.mark.parametrize("etapa", ["extraccion", "validacion"])
def test_reintentar_las_demas_etapas(etapa: str) -> None:
    montaje = _Montaje()
    montaje.rotas.add((etapa, REQ_A))
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica")
    montaje.drenar()
    unidad = anexo if etapa == "extraccion" else str(montaje.requisitos(anexo)[0]["id"])
    trabajo_id = str(montaje.trabajo_de(etapa, unidad).id)
    assert montaje.trabajos()[trabajo_id].estado.value == "fallido"
    if etapa == "extraccion":
        assert montaje.documento(anexo).get("trabajo_fallido_id") == trabajo_id
    montaje.rotas.clear()

    montaje.reintentado(trabajo_id)
    montaje.drenar()

    assert montaje.trabajos()[trabajo_id].estado.value == "hecho"
    assert montaje.por_texto(anexo)[REQ_A]["estado_revision"] == "validado_automaticamente"
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-una-lectura-fallida")
def test_reintentar_una_clasificacion_fallida() -> None:
    montaje = _Montaje(
        etapas=("lectura", "clasificacion", "extraccion", "validacion"),
        clasificaciones={
            "SINT-anexo.pdf": {"rol": "anexo_tecnico", "version": "unica", "categorias": [], "motivo": "SINT"}
        },
    )
    montaje.rotas.add(("clasificacion", "SINT-anexo.pdf"))
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    assert montaje.documento(anexo)["estado"] == "sin_clasificar"
    trabajo_id = str(montaje.trabajo_de("clasificacion", anexo).id)
    assert montaje.documento(anexo)["trabajo_fallido_id"] == trabajo_id
    montaje.rotas.clear()

    montaje.reintentado(trabajo_id)
    montaje.drenar()

    documento = montaje.documento(anexo)
    assert (documento["estado"], documento["trabajo_fallido_id"]) == ("procesado", None)
    assert documento["rol"]["efectivo"] == "anexo_tecnico"
    assert set(montaje.por_texto(anexo)) == {REQ_A}
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-una-lectura-fallida")
def test_reintentar_mientras_se_publica_no_deja_publicar_con_un_trabajo_pendiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    montaje = _Montaje()
    _, _, trabajo_id = _con_lectura_fallida(montaje)
    servicio = _importar("secopilot.servicios.trabajos")
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    requisitos = montaje.contenedor.requisitos
    original = requisitos.pendientes
    actuaciones: list[int] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not actuaciones:
            actuaciones.append(1)
            servicio.reintentar_trabajo(
                montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(trabajo_id), owner_id=owner_id
            )
        return original(*args, **kwargs)

    monkeypatch.setattr(requisitos, "pendientes", envoltura)

    cuerpo = _problema(montaje.publicar(), 409, "publicacion-no-permitida")

    assert actuaciones
    assert cuerpo["condiciones_incumplidas"] == ["cambios_concurrentes"]
    assert montaje.detalle()["estado"] == "borrador"
    assert montaje.trabajos()[trabajo_id].estado.value == "pendiente"


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:la-lectura-vuelve-a-fallar")
def test_la_lectura_vuelve_a_fallar() -> None:
    montaje = _Montaje()
    bueno, fallido, trabajo_id = _con_lectura_fallida(montaje)
    documento_bueno = montaje.documento(bueno)
    requisitos = montaje.requisitos()
    trabajos = set(montaje.trabajos())

    montaje.reintentado(trabajo_id)
    assert montaje.documento(fallido)["causa_fallo"] is None
    montaje.drenar()

    documento = montaje.documento(fallido)
    assert (documento["estado"], documento["causa_fallo"]) == ("error_lectura", CAUSA_CIFRADO)
    assert documento["trabajo_fallido_id"] == trabajo_id
    assert set(montaje.trabajos()) == trabajos, "se reutiliza el trabajo"
    assert montaje.trabajos()[trabajo_id].causa_fallo == CAUSA_CIFRADO
    assert montaje.documento(bueno) == documento_bueno
    assert montaje.requisitos() == requisitos
    montaje.publicada()


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-un-trabajo-que-no-fallo")
@pytest.mark.parametrize("estado", ["pendiente", "en_curso", "hecho"])
def test_reintentar_un_trabajo_que_no_fallo(estado: str) -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    if estado == "hecho":
        montaje.drenar()
    elif estado == "en_curso":
        trabajos = _importar("secopilot.dominio.trabajos")
        reclamado = _importar("secopilot.trabajos.cola").reclamar(montaje.contenedor, {trabajos.Etapa.lectura})
        assert reclamado is not None
    trabajo = montaje.trabajo_de("lectura", anexo)
    assert trabajo.estado.value == estado

    respuesta = montaje.reintentar(str(trabajo.id))

    _problema(respuesta, 409, "trabajo-no-fallido")
    assert montaje.trabajos()[str(trabajo.id)] == trabajo


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reintentar-un-trabajo-que-no-fallo")
def test_reintentar_un_trabajo_de_otra_licitacion() -> None:
    montaje = _Montaje()
    _, _, trabajo_id = _con_lectura_fallida(montaje)
    otra = montaje.crear_licitacion(CODIGO_OTRO)
    estado = montaje.instantanea()

    for ruta in (
        f"{montaje.licitacion}/trabajos/{uuid.uuid4()}/reintentar",
        f"{RUTA_LICITACIONES}/{otra}/trabajos/{trabajo_id}/reintentar",
    ):
        _problema(montaje.admin.post(ruta), 404, "trabajo-no-encontrado")
    ajeno = montaje.empresa.post(f"{montaje.licitacion}/trabajos/{trabajo_id}/reintentar")
    _problema(ajeno, 403, "perfil-no-autorizado")
    assert montaje.instantanea() == estado


# --- Reconciliar --------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_reconciliar_un_documento_sin_trabajo() -> None:
    montaje = _Montaje()
    bueno = montaje.adjuntar("SINT-bueno.pdf", _pdf(REQ_A))
    montaje.drenar()
    huerfano = _huerfano(montaje, _pdf(REQ_B))
    anteriores = set(montaje.trabajos())

    assert montaje.reconciliar() == 1

    nuevos = [t for i, t in montaje.trabajos().items() if i not in anteriores]
    assert [(t.etapa.value, str(t.unidad_id)) for t in nuevos] == [("lectura", huerfano)]
    assert montaje.reconciliar() == 0, "no se encola dos veces"
    montaje.drenar()
    assert montaje.documento(huerfano)["estado"] == "procesado"
    assert set(montaje.por_texto(huerfano)) == {REQ_B}
    assert montaje.veces_enviado(REQ_A) == 1
    assert set(montaje.por_texto(bueno)) == {REQ_A}
    assert montaje.reconciliar() == 0


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_no_se_reconcilia_un_documento_retirado() -> None:
    montaje = _Montaje()
    huerfano = _huerfano(montaje, _pdf(REQ_A))
    montaje.retirado(huerfano)

    assert montaje.reconciliar() == 0
    assert montaje.trabajos() == {}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_reconciliar_un_documento_clasificado_sin_extraccion() -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A), rol="anexo_tecnico", version="unica", vigencia="sustituido")
    montaje.drenar()
    assert montaje.extracciones(anexo) == []
    servicio = _importar("secopilot.servicios.documentos")
    vigencia = _importar("secopilot.dominio.documentos").Vigencia
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    # La corrección se guarda, pero el encolado de la extracción falla.
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(montaje.contenedor.trabajos, "encolar", _fallar)
        with pytest.raises(RuntimeError):
            servicio.corregir_documento(
                montaje.contenedor,
                uuid.UUID(montaje.id),
                uuid.UUID(anexo),
                {"vigencia": vigencia.vigente},
                owner_id=owner_id,
            )
    assert montaje.vigencia(anexo) == "vigente"
    assert montaje.extracciones(anexo) == []

    montaje.reconciliar()

    assert montaje.extracciones(anexo) == ["pendiente"]
    montaje.drenar()
    assert set(montaje.por_texto(anexo)) == {REQ_A}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_reconciliar_un_documento_del_repositorio() -> None:
    montaje = _Montaje(etapas=("lectura", "indexacion"))
    partes = [("archivos", ("SINT-uno.pdf", _pdf(REQ_A), "application/octet-stream"))]
    assert montaje.empresa.post(RUTA_REPOSITORIO, files=partes).status_code == 201
    montaje.drenar()
    contenedor = montaje.contenedor
    partes = [("archivos", ("SINT-existencia.pdf", certificado_existencia_sint_a(), "application/octet-stream"))]
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(contenedor.trabajos, "encolar", _fallar)
        parche.setattr(contenedor.documentos_empresa, "eliminar", _fallar)
        parche.setattr(contenedor.objetos, "eliminar", _fallar)
        with pytest.raises(RuntimeError):
            montaje.empresa.post(RUTA_REPOSITORIO, files=partes)

    def repositorio() -> dict[str, str]:
        listado = montaje.empresa.get(RUTA_REPOSITORIO)
        assert listado.status_code == 200
        return {d["nombre"]: d["estado"] for d in listado.json()["elementos"]}

    assert repositorio() == {"SINT-uno.pdf": "procesado", "SINT-existencia.pdf": "en_cola"}

    assert montaje.reconciliar() == 1

    montaje.drenar()
    assert repositorio() == {"SINT-uno.pdf": "procesado", "SINT-existencia.pdf": "procesado"}


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_el_worker_reconcilia_al_arrancar() -> None:
    montaje = _Montaje()
    huerfano = _huerfano(montaje, _pdf(REQ_A))
    worker = _importar("secopilot.trabajos.worker")
    parar = threading.Event()
    hilo = threading.Thread(target=worker.ejecutar, args=(montaje.contenedor, parar), daemon=True)

    hilo.start()
    try:
        limite = time.monotonic() + 10
        while time.monotonic() < limite and montaje.documento(huerfano)["estado"] != "procesado":
            time.sleep(0.05)
    finally:
        parar.set()
        hilo.join(timeout=20)

    assert montaje.documento(huerfano)["estado"] == "procesado", "el worker no reconcilió el documento sin trabajo"


def _esperar(condicion: Any, tope_s: float = 10) -> bool:
    limite = time.monotonic() + tope_s
    while not condicion():
        if time.monotonic() >= limite:
            return False
        time.sleep(0.02)
    return True


@pytest.mark.fr("FR-30")
@pytest.mark.scenario(f"{CHANGE}:reconciliar-un-documento-sin-trabajo")
def test_el_worker_reconcilia_tambien_despues_de_arrancar(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    worker = _importar("secopilot.trabajos.worker")
    cola = _importar("secopilot.trabajos.cola")
    assert hasattr(worker, "INTERVALO_RECONCILIACION_S"), "falta el intervalo de la reconciliación"
    monkeypatch.setattr(worker, "INTERVALO_RECONCILIACION_S", 0.05)
    montaje.contenedor.umbrales = montaje.contenedor.umbrales.model_copy(update={"latido_intervalo_s": 1})
    original = cola.reconciliar_documentos_sin_trabajo
    cerrojo = threading.Lock()
    pasadas: list[int] = []

    def contada(contenedor: Any) -> int:
        with cerrojo:
            encolados = int(original(contenedor))
            pasadas.append(encolados)
            return encolados

    monkeypatch.setattr(cola, "reconciliar_documentos_sin_trabajo", contada)
    parar = threading.Event()
    hilo = threading.Thread(target=worker.ejecutar, args=(montaje.contenedor, parar), daemon=True)
    hilo.start()
    try:
        assert _esperar(lambda: bool(pasadas)), "el worker no reconcilió al arrancar"
        # Sin pasadas mientras se provoca el doble fallo: el huérfano aparece cuando la primera ya terminó.
        with cerrojo:
            huerfano = _huerfano(montaje, _pdf(REQ_A))
        procesado = _esperar(lambda: montaje.documento(huerfano)["estado"] == "procesado")
    finally:
        parar.set()
        hilo.join(timeout=20)

    assert procesado, "el worker no volvió a reconciliar después de arrancar"


# --- Solo en borrador ---------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:operar-en-una-licitacion-publicada")
@pytest.mark.parametrize("operacion", ["retirar", "reemplazar", "reintentar"])
def test_operar_en_una_licitacion_publicada(operacion: str) -> None:
    montaje = _Montaje()
    bueno, _, trabajo_id = _con_lectura_fallida(montaje)
    montaje.publicada()
    estado = montaje.instantanea()

    respuesta = {
        "retirar": lambda: montaje.retirar(bueno),
        "reemplazar": lambda: montaje.reemplazar(bueno, _pdf(REQ_B)),
        "reintentar": lambda: montaje.reintentar(trabajo_id),
    }[operacion]()

    _problema(respuesta, 409, "licitacion-publicada")
    assert montaje.instantanea() == estado


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:operar-en-una-licitacion-publicada")
@pytest.mark.parametrize(
    ("operacion", "almacen", "metodo"),
    [("retirar", "licitaciones", "anotar_cambio"), ("reemplazar", "objetos", "guardar")],
)
def test_la_licitacion_se_publica_mientras_se_opera(
    operacion: str, almacen: str, metodo: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.drenar()
    publicacion = _importar("secopilot.servicios.publicacion")
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    objeto = getattr(montaje.contenedor, almacen)
    original = getattr(objeto, metodo)
    al_publicar: dict[str, Any] = {}

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not al_publicar:
            al_publicar["en_curso"] = True
            publicacion.publicar_licitacion(montaje.contenedor, uuid.UUID(montaje.id), owner_id=owner_id)
            al_publicar.update(montaje.instantanea())
        return original(*args, **kwargs)

    monkeypatch.setattr(objeto, metodo, envoltura)

    respuesta = montaje.retirar(anexo) if operacion == "retirar" else montaje.reemplazar(anexo, _pdf(REQ_B))

    _problema(respuesta, 409, "licitacion-publicada")
    del al_publicar["en_curso"]
    assert montaje.instantanea() == al_publicar


@pytest.mark.fr("FR-01")
@pytest.mark.scenario(f"{CHANGE}:operar-en-una-licitacion-publicada")
def test_retirar_mientras_se_publica_rechaza_la_publicacion(monkeypatch: pytest.MonkeyPatch) -> None:
    montaje = _Montaje()
    anexo = montaje.adjuntar("SINT-anexo.pdf", _pdf(REQ_A))
    montaje.adjuntar("SINT-otro.pdf", _pdf(REQ_B))
    montaje.drenar()
    servicio = _importar("secopilot.servicios.documentos")
    assert hasattr(servicio, "retirar_documento"), "falta `servicios.documentos.retirar_documento`"
    owner_id = _importar("secopilot.dominio.cuentas").OWNER_ADMINISTRACION
    requisitos = montaje.contenedor.requisitos
    original = requisitos.pendientes
    actuaciones: list[int] = []

    def envoltura(*args: Any, **kwargs: Any) -> Any:
        if not actuaciones:
            actuaciones.append(1)
            servicio.retirar_documento(montaje.contenedor, uuid.UUID(montaje.id), uuid.UUID(anexo), owner_id=owner_id)
        return original(*args, **kwargs)

    monkeypatch.setattr(requisitos, "pendientes", envoltura)

    cuerpo = _problema(montaje.publicar(), 409, "publicacion-no-permitida")

    assert actuaciones
    assert cuerpo["condiciones_incumplidas"] == ["cambios_concurrentes"]
    assert montaje.vigencia(anexo) == "retirado"
