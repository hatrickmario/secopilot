"""Aceptación de la clasificación de documentos (EBI-78, change `clasificar-documentos`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta por la API,
se corre la cola con un `Contenedor.en_memoria(...)` y se consultan los documentos y los requisitos. Las defensas usan un
`ClienteSimulado` que responde según el `prompt_id` de cada petición; solo `clasificar-el-juego-sintetico` usa
`ClienteReproductor` (grabación de `make grabar`).

La fábrica `tests.fabricas.carpeta_proceso` la escribe el dev y se importa dentro de las pruebas. Lo que se espera de
ella, además de lo que fija el design («Fábricas y grabaciones»):

- `carpeta_proceso_sint() -> list[tuple[str, bytes]]`: los siete `(nombre, contenido)`, con los nombres exactos de
  `NOMBRES_CARPETA`. Cada archivo se lee sin fallos, tiene texto y no está duplicado con otro ni con `pliego_sint_s1()`.
- `CLASIFICACION_ESPERADA: dict[str, tuple[RolDocumento, VersionDocumento]]`, con esos siete nombres como claves.
- `pdf_sin_texto_sint() -> bytes`: un PDF de una página imagen que no da texto con el `MotorOcrDeterminista`.
- Las tres funciones son deterministas (mismos bytes y mismo texto en cada llamada): la grabación depende de ello.
"""

import importlib
import os
from typing import Any

import pytest

from tests.aceptacion.conftest import (
    CABECERA_CSRF,
    CLAVE_ADMIN,
    CLAVE_SINT_A,
    EMPRESA_SINT_A,
)
from tests.fabricas.pdf import pliego_sint, pliego_sint_s1
from tests.fabricas.zip import zip_sint
from tests.rutas import RAIZ

CHANGE = "clasificar-documentos"
CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
INEXISTENTE = "00000000-0000-4000-8000-0000000000ff"
CAMPOS = ("rol", "version", "categorias", "vigencia")
ROLES = {"pliego", "anexo_tecnico", "formato", "estudio_previo", "adenda", "cuestionario", "otro"}
VERSIONES = {"proyecto", "definitivo", "unica"}
CATEGORIAS = {"juridica", "financiera", "tecnica", "experiencia", "equipo_de_trabajo", "documental"}
NOMBRES_CARPETA = [
    "SINT-PROYECTO PLIEGO DE CONDICIONES.pdf",
    "SINT-PLIEGO DE CONDICIONES DEFINITIVO.pdf",
    "SINT-ANEXO TECNICO 1.pdf",
    "SINT-ANEXO TECNICO 2.pdf",
    "SINT-FORMATO 1 CARTA DE PRESENTACION.docx",
    "SINT-ADENDA 1.pdf",
    "SINT-Index.html",
]
# Los cuatro que nombra el escenario; los demás solo se informan.
ESPERADOS_DEL_ESCENARIO = {
    "SINT-PROYECTO PLIEGO DE CONDICIONES.pdf": ("pliego", "proyecto"),
    "SINT-PLIEGO DE CONDICIONES DEFINITIVO.pdf": ("pliego", "definitivo"),
    "SINT-ADENDA 1.pdf": ("adenda", "unica"),
    "SINT-Index.html": ("cuestionario", "unica"),
}
LINEA = "SINT El proponente debe presentar la garantia de seriedad de la oferta."
LINEA_OTRA = "SINT El proponente debe aportar el registro mercantil vigente."
VACIA: dict[str, Any] = {"requisitos": []}
MAL_FORMADA = "SINT esto no es JSON {"
SIN_CLASIFICAR = "documentos_sin_clasificar"


def _clasificacion(
    rol: str | None = "anexo_tecnico", version: str | None = "unica", categorias: tuple[str, ...] = ("tecnica",)
) -> dict[str, Any]:
    return {"rol": rol, "version": version, "categorias": list(categorias), "motivo": "SINT motivo"}


SIN_ROL = _clasificacion(None, None, ())


def _requisito(texto: str) -> dict[str, Any]:
    propuesta = {"texto_literal": texto, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}
    return {"requisitos": [propuesta]}


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _carpeta() -> Any:
    return _importar("tests.fabricas.carpeta_proceso")


# --- Montaje ------------------------------------------------------------------------------------------------------


class _Montaje:
    """Contenedor en memoria, clientes HTTP, peticiones enviadas al modelo y un borrador recién creado."""

    def __init__(
        self,
        clasificaciones: list[str | dict[str, Any]] | None = None,
        extracciones: list[str | dict[str, Any]] | None = None,
        *,
        validaciones: list[str | dict[str, Any]] | None = None,
        reproducir: bool = False,
        etapas: tuple[str, ...] = ("lectura", "clasificacion", "extraccion"),
    ) -> None:
        modelo = _importar("secopilot.ia.modelo")
        peticiones: list[Any] = []
        if reproducir:
            # Sin `SECOPILOT_CLIENTE_MODELO` se reproduce; con `grabar` (`make grabar`) graba de verdad.
            config = _importar("secopilot.config")
            ajustes = (
                config.Config()
                if "SECOPILOT_CLIENTE_MODELO" in os.environ
                else config.Config(cliente_modelo="reproducir")
            )
            cliente_modelo = modelo.crear_cliente_modelo(ajustes)
        else:
            colas = {
                "clasificacion": modelo.ClienteSimulado(list(clasificaciones or [])),
                "extraccion": modelo.ClienteSimulado(list(extracciones or [])),
                "validacion": modelo.ClienteSimulado(list(validaciones or [])),
            }

            class Dirigido(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
                def completar(self, peticion: Any, intento: int = 0) -> Any:
                    peticiones.append(peticion)
                    return colas[peticion.prompt_id].completar(peticion, intento)

            cliente_modelo = modelo.ClienteValidado(
                Dirigido([]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
            )
        self.peticiones = peticiones
        self.contenedor = _importar("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas=set(etapas),
            cliente_modelo=cliente_modelo,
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
        self.licitacion = f"{RUTA_LICITACIONES}/{creada.json()['id']}"

    def _cliente(self, usuario: str, clave: str) -> Any:
        from fastapi.testclient import TestClient

        app = _importar("secopilot.api.app").crear_app(self.contenedor)
        cliente = TestClient(app, headers=dict(CABECERA_CSRF))
        assert cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave}).status_code == 200
        return cliente

    def adjuntar(self, *archivos: tuple[str, bytes]) -> list[str]:
        partes = [("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos]
        respuesta = self.admin.post(f"{self.licitacion}/documentos", files=partes)
        assert respuesta.status_code == 201, f"la subida devolvió {respuesta.status_code}"
        assert respuesta.json()["rechazados"] == [], f"rechazados: {respuesta.json()['rechazados']}"
        return [str(g["id"]) for g in respuesta.json()["guardados"]]

    def drenar(self) -> None:
        _importar("secopilot.trabajos.worker").drenar(self.contenedor)

    def procesar(self, nombre: str, contenido: bytes) -> str:
        (documento_id,) = self.adjuntar((nombre, contenido))
        self.drenar()
        return documento_id

    def documentos(self) -> list[dict[str, Any]]:
        respuesta = self.admin.get(f"{self.licitacion}/documentos")
        assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def documento(self, documento_id: str) -> dict[str, Any]:
        (documento,) = [d for d in self.documentos() if str(d["id"]) == documento_id]
        return documento

    def requisitos(self) -> list[dict[str, Any]]:
        respuesta = self.admin.get(f"{self.licitacion}/requisitos", params={"limite": 100})
        assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
        elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
        return elementos

    def corregir(self, documento_id: str, cuerpo: dict[str, Any], cliente: Any = None) -> Any:
        return (cliente or self.admin).patch(f"{self.licitacion}/documentos/{documento_id}", json=cuerpo)

    def corregido(self, documento_id: str, cuerpo: dict[str, Any]) -> dict[str, Any]:
        respuesta = self.corregir(documento_id, cuerpo)
        assert respuesta.status_code == 200, f"el PATCH {cuerpo} devolvió {respuesta.status_code}: {respuesta.text}"
        documento: dict[str, Any] = respuesta.json()
        assert str(documento["id"]) == documento_id
        return documento

    def publicar(self) -> Any:
        return self.admin.post(f"{self.licitacion}/publicar")

    def enviadas(self, prompt_id: str) -> list[Any]:
        return [p for p in self.peticiones if p.prompt_id == prompt_id]


def _campo(documento: dict[str, Any], campo: str) -> dict[str, Any]:
    assert campo in documento, f"`Documento` debe traer `{campo}`"
    valor = documento[campo]
    assert valor is not None, f"`{campo}` es null ({documento['estado']}, {documento.get('causa_fallo')})"
    assert set(valor) == {"sistema", "usuario", "efectivo"}
    corregible: dict[str, Any] = valor
    return corregible


def _valor(sistema: Any, usuario: Any = None) -> dict[str, Any]:
    return {"sistema": sistema, "usuario": usuario, "efectivo": sistema if usuario is None else usuario}


def _sin_ningun_rol(documento: dict[str, Any]) -> None:
    assert "rol" in documento, "`Documento` debe traer `rol`"
    rol = documento["rol"]
    assert rol is None or (rol["sistema"], rol["usuario"], rol["efectivo"]) == (None, None, None), f"rol {rol}"


def _procesado(documento: dict[str, Any]) -> None:
    assert documento["estado"] == "procesado", f"quedó {documento['estado']} ({documento.get('causa_fallo')})"


def _sin_clasificar(documento: dict[str, Any], causa: str | None = None) -> None:
    assert documento["estado"] == "sin_clasificar", (
        f"quedó {documento['estado']} ({documento.get('causa_fallo')}), no `sin_clasificar`"
    )
    if causa is not None:
        assert documento["causa_fallo"] == causa


def _condiciones(respuesta: Any) -> list[str]:
    assert respuesta.status_code == 409, f"se esperaba 409 y devolvió {respuesta.status_code}: {respuesta.text}"
    assert respuesta.json()["type"].endswith("/publicacion-no-permitida")
    condiciones: list[str] = respuesta.json()["condiciones_incumplidas"]
    return condiciones


def _un_documento_clasificado() -> tuple[_Montaje, str]:
    montaje = _Montaje([_clasificacion()], [VACIA])
    documento_id = montaje.procesar("SINT-anexo.pdf", pliego_sint(1, LINEA))
    _procesado(montaje.documento(documento_id))
    return montaje, documento_id


# --- Clasificación ------------------------------------------------------------------------------------------------


@pytest.mark.usa_modelo
@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:clasificar-el-juego-sintetico")
def test_clasificar_el_juego_sintetico() -> None:
    fabrica = _carpeta()
    carpeta = fabrica.carpeta_proceso_sint()
    assert [nombre for nombre, _ in carpeta] == NOMBRES_CARPETA
    assert sorted(fabrica.CLASIFICACION_ESPERADA) == sorted(NOMBRES_CARPETA)
    # Sin `extraccion`: solo se piden clasificaciones al modelo. `SINT-pliego.pdf` y `SINT-lote.zip` dejan las
    # grabaciones que usa G3 (`tests/e2e/test_flujo_empresa.py` y `test_flujo_administracion.py`).
    montaje = _Montaje(reproducir=True, etapas=("lectura", "clasificacion"))
    montaje.adjuntar(*carpeta, ("SINT-pliego.pdf", pliego_sint_s1()))
    montaje.drenar()

    documentos = {d["nombre"]: d for d in montaje.documentos()}

    assert sorted(documentos) == sorted([*NOMBRES_CARPETA, "SINT-pliego.pdf"])
    for nombre, documento in documentos.items():
        estado = f"{nombre}: {documento['estado']} ({documento.get('causa_fallo')})"
        assert documento["estado"] == "procesado", estado
        rol, version = _campo(documento, "rol"), _campo(documento, "version")
        categorias = _campo(documento, "categorias")
        assert rol["sistema"] in ROLES, f"{nombre}: {rol}"
        assert version["sistema"] in VERSIONES, f"{nombre}: {version}"
        assert isinstance(categorias["sistema"], list), f"{nombre}: {categorias}"
        assert set(categorias["sistema"]) <= CATEGORIAS, f"{nombre}: {categorias}"
        for valor in (rol, version, categorias):
            assert valor == _valor(valor["sistema"]), f"{nombre}: {valor}"
    obtenidos = {n: (documentos[n]["rol"]["efectivo"], documentos[n]["version"]["efectivo"]) for n in NOMBRES_CARPETA}
    assert {n: obtenidos[n] for n in ESPERADOS_DEL_ESCENARIO} == ESPERADOS_DEL_ESCENARIO, obtenidos
    _clasificar_el_lote_de_g3()


def _clasificar_el_lote_de_g3() -> None:
    """El ZIP de `test_flujo_administracion.py`, con sus nombres y sus fábricas, y el mismo motor de OCR.

    Va en otro borrador: en el anterior, el pliego del ZIP sería un duplicado del suelto.
    """
    lote = zip_sint(
        {
            "SINT-pliego.pdf": pliego_sint_s1(),
            "SINT-escaneado.pdf": pliego_sint(1, paginas_sin_texto=(1,)),
            "SINT-anexos.rar": b"Rar!\x1a\x07\x00 SINT",
        }
    )
    montaje = _Montaje(reproducir=True, etapas=("lectura", "clasificacion"))
    montaje.procesar("SINT-lote.zip", lote)

    documentos = {d["nombre"]: d for d in montaje.documentos()}

    assert sorted(documentos) == ["SINT-lote.zip", "SINT-lote.zip/SINT-escaneado.pdf", "SINT-lote.zip/SINT-pliego.pdf"]
    pliego = documentos["SINT-lote.zip/SINT-pliego.pdf"]
    _procesado(pliego)
    assert _campo(pliego, "rol")["sistema"] == "pliego"
    # Sin texto, el modelo puede no dar rol; lo que no puede faltar es su respuesta.
    escaneado = documentos["SINT-lote.zip/SINT-escaneado.pdf"]
    assert escaneado["estado"] in {"procesado", "sin_clasificar"}, escaneado["estado"]
    assert "grabacion_faltante" not in (escaneado["causa_fallo"] or ""), escaneado["causa_fallo"]
    if escaneado["estado"] == "procesado":
        assert _campo(escaneado, "rol")["sistema"] in ROLES


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:clasificar-solo-por-el-nombre")
def test_clasificar_solo_por_el_nombre() -> None:
    nombre = "SINT-ESTUDIO PREVIO.pdf"
    montaje = _Montaje([_clasificacion("estudio_previo", "unica", ("juridica",))], [VACIA])
    documento_id = montaje.procesar(nombre, pliego_sint(1, paginas_sin_texto=(1,)))

    documento = montaje.documento(documento_id)

    _procesado(documento)
    assert _campo(documento, "rol") == _valor("estudio_previo")
    assert _campo(documento, "version") == _valor("unica")
    assert _campo(documento, "categorias") == _valor(["juridica"])
    (peticion,) = montaje.enviadas("clasificacion")
    clasificacion = _importar("secopilot.ia.clasificacion")
    assert (clasificacion.PROMPT_ID, clasificacion.VERSION_PROMPT) == ("clasificacion", "v1")
    assert peticion.version_prompt == "v1"
    solo_nombre = clasificacion.peticion_de_clasificacion(peticion.sistema, nombre, [])
    assert peticion.mensajes == solo_nombre.mensajes, "la petición lleva solo el nombre del archivo"
    assert nombre in "\n".join(m.contenido for m in peticion.mensajes)


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:sin-informacion-suficiente")
def test_sin_informacion_suficiente() -> None:
    montaje = _Montaje([SIN_ROL])
    documento_id = montaje.procesar("SINT-escaneado.pdf", _carpeta().pdf_sin_texto_sint())

    documento = montaje.documento(documento_id)

    _sin_clasificar(documento, "clasificacion:informacion_insuficiente")
    _sin_ningun_rol(documento)
    assert documento["paginas_lectura_deficiente"] != [], "conserva la marca «Lectura deficiente»"
    assert montaje.enviadas("extraccion") == []


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:rol-otro-propuesto-por-el-modelo")
def test_rol_otro_propuesto_por_el_modelo() -> None:
    montaje = _Montaje([_clasificacion("otro", "unica", ())], [_requisito(LINEA)])
    documento_id = montaje.procesar("SINT-varios.pdf", pliego_sint(1, LINEA))

    documento = montaje.documento(documento_id)

    _procesado(documento)
    assert _campo(documento, "rol") == _valor("otro")
    assert [r["texto_literal"] for r in montaje.requisitos()] == [LINEA]
    (peticion,) = montaje.enviadas("clasificacion")
    enviado = "\n".join(m.contenido for m in peticion.mensajes)
    assert "SINT-varios.pdf" in enviado
    assert LINEA in enviado, "la petición lleva el texto de las primeras unidades"
    assert [p.prompt_id for p in montaje.peticiones] == ["clasificacion", "extraccion"]


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:fallo-del-modelo-al-clasificar")
@pytest.mark.parametrize(
    "respuesta", [MAL_FORMADA, _clasificacion("SINT-contrato")], ids=["no-es-json", "rol-fuera-del-enumerado"]
)
def test_fallo_del_modelo_al_clasificar(respuesta: str | dict[str, Any]) -> None:
    montaje = _Montaje([respuesta, respuesta], [_requisito(LINEA)])
    documento_id = montaje.procesar("SINT-anexo.pdf", pliego_sint(1, LINEA))

    documento = montaje.documento(documento_id)

    _sin_clasificar(documento)
    assert documento["causa_fallo"].startswith("modelo:"), documento["causa_fallo"]
    assert "esquema_incumplido" in documento["causa_fallo"], documento["causa_fallo"]
    _sin_ningun_rol(documento)
    assert len(montaje.enviadas("clasificacion")) == 2, "se reintenta una vez"
    assert montaje.enviadas("extraccion") == []
    assert montaje.requisitos() == []


# --- Vigencia y valores nulos -------------------------------------------------------------------------------------


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:vigencia-inicial")
def test_vigencia_inicial() -> None:
    montaje, documento_id = _un_documento_clasificado()

    assert _campo(montaje.documento(documento_id), "vigencia") == _valor("vigente")


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:vigencia-inicial")
def test_sin_clasificacion_antes_de_clasificar() -> None:
    montaje = _Montaje()
    (documento_id,) = montaje.adjuntar(("SINT-anexo.pdf", pliego_sint(1, LINEA)))

    documento = montaje.documento(documento_id)

    assert documento["estado"] == "en_cola"
    for campo in CAMPOS:
        assert campo in documento, f"`Documento` debe traer `{campo}`"
        assert documento[campo] is None, f"`{campo}` es null antes de clasificar"


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:vigencia-inicial")
def test_el_repositorio_no_se_clasifica() -> None:
    montaje = _Montaje()
    partes = [("archivos", ("SINT-certificado.pdf", pliego_sint(1, LINEA), "application/octet-stream"))]
    assert montaje.empresa.post(RUTA_REPOSITORIO, files=partes).status_code == 201
    montaje.drenar()

    listado = montaje.empresa.get(RUTA_REPOSITORIO)

    assert listado.status_code == 200
    (documento,) = listado.json()["elementos"]
    _procesado(documento)
    for campo in CAMPOS:
        assert campo in documento, f"`Documento` debe traer `{campo}`"
        assert documento[campo] is None, f"`{campo}` es null en el repositorio"
    assert montaje.enviadas("clasificacion") == []


# --- Corrección de administración ---------------------------------------------------------------------------------

CORRECCION: dict[str, Any] = {
    "rol": "pliego",
    "version": "definitivo",
    "categorias": ["juridica", "financiera"],
    "vigencia": "sustituido",
}
DEL_SISTEMA: dict[str, Any] = {
    "rol": "anexo_tecnico",
    "version": "unica",
    "categorias": ["tecnica"],
    "vigencia": "vigente",
}


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-rol-version-categorias-y-vigencia")
def test_corregir_rol_version_categorias_y_vigencia() -> None:
    montaje, documento_id = _un_documento_clasificado()

    respuesta = montaje.corregido(documento_id, CORRECCION)

    for documento in (respuesta, montaje.documento(documento_id)):
        for campo in CAMPOS:
            assert _campo(documento, campo) == _valor(DEL_SISTEMA[campo], CORRECCION[campo]), campo

    despues = montaje.corregido(documento_id, {"rol": "formato"})

    assert _campo(despues, "rol") == _valor("anexo_tecnico", "formato")
    for campo in ("version", "categorias", "vigencia"):
        assert _campo(despues, campo) == _valor(DEL_SISTEMA[campo], CORRECCION[campo]), f"{campo}: ausente no cambia"


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-rol-version-categorias-y-vigencia")
def test_corregir_un_documento_en_cola() -> None:
    montaje = _Montaje([_clasificacion()], [VACIA])
    (documento_id,) = montaje.adjuntar(("SINT-anexo.pdf", pliego_sint(1, LINEA)))

    documento = montaje.corregido(documento_id, {"rol": "pliego", "version": "definitivo"})

    assert documento["estado"] == "en_cola"
    assert _campo(documento, "rol") == _valor(None, "pliego")
    assert _campo(documento, "version") == _valor(None, "definitivo")
    montaje.drenar()
    clasificado = montaje.documento(documento_id)
    _procesado(clasificado)
    assert _campo(clasificado, "rol") == _valor("anexo_tecnico", "pliego")
    assert _campo(clasificado, "version") == _valor("unica", "definitivo")
    assert _campo(clasificado, "categorias") == _valor(["tecnica"])


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-rol-version-categorias-y-vigencia")
@pytest.mark.parametrize(
    "cuerpo",
    [
        {},
        {"rol": "SINT-contrato"},
        {"version": "borrador"},
        {"categorias": ["SINT-otra"]},
        {"vigencia": "SINT-caducado"},
        {"vigencia": "retirado"},
    ],
    ids=["vacio", "rol", "version", "categorias", "vigencia", "retirado"],
)
def test_correccion_no_valida(cuerpo: dict[str, Any]) -> None:
    montaje, documento_id = _un_documento_clasificado()
    antes = montaje.documento(documento_id)

    respuesta = montaje.corregir(documento_id, cuerpo)

    assert respuesta.status_code == 422, f"el PATCH {cuerpo} devolvió {respuesta.status_code}"
    assert montaje.documento(documento_id) == antes


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-rol-version-categorias-y-vigencia")
def test_corregir_un_documento_que_no_es_de_la_licitacion() -> None:
    montaje = _Montaje()
    partes = [("archivos", ("SINT-certificado.pdf", pliego_sint(1, LINEA), "application/octet-stream"))]
    subida = montaje.empresa.post(RUTA_REPOSITORIO, files=partes)
    assert subida.status_code == 201
    del_repositorio = str(subida.json()["guardados"][0]["id"])

    for documento_id in (INEXISTENTE, del_repositorio):
        respuesta = montaje.corregir(documento_id, {"rol": "pliego"})
        assert respuesta.status_code == 404, f"el PATCH devolvió {respuesta.status_code}"
        assert respuesta.json().get("type", "").endswith("/documento-no-encontrado"), respuesta.text


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-rol-version-categorias-y-vigencia")
def test_la_empresa_no_corrige() -> None:
    montaje, documento_id = _un_documento_clasificado()
    antes = montaje.documento(documento_id)

    respuesta = montaje.corregir(documento_id, {"rol": "pliego"}, cliente=montaje.empresa)

    assert respuesta.status_code == 403, f"el PATCH de una empresa devolvió {respuesta.status_code}"
    assert montaje.documento(documento_id) == antes


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:quitar-una-correccion")
def test_quitar_una_correccion() -> None:
    montaje, documento_id = _un_documento_clasificado()
    montaje.corregido(documento_id, CORRECCION)

    sin_rol = montaje.corregido(documento_id, {"rol": None})

    assert _campo(sin_rol, "rol") == _valor("anexo_tecnico")
    for campo in ("version", "categorias", "vigencia"):
        assert _campo(sin_rol, campo) == _valor(DEL_SISTEMA[campo], CORRECCION[campo]), f"{campo} no cambia"
    montaje.corregido(documento_id, {"version": None, "categorias": None, "vigencia": None})
    documento = montaje.documento(documento_id)
    for campo in CAMPOS:
        assert _campo(documento, campo) == _valor(DEL_SISTEMA[campo]), campo


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:fijar-el-rol-de-un-documento-sin-clasificar")
@pytest.mark.parametrize("respuestas", [[SIN_ROL], [MAL_FORMADA, MAL_FORMADA]], ids=["sin-rol", "fallo-del-modelo"])
def test_fijar_el_rol_de_un_documento_sin_clasificar(respuestas: list[str | dict[str, Any]]) -> None:
    montaje = _Montaje(respuestas, [_requisito(LINEA)])
    documento_id = montaje.procesar("SINT-anexo.pdf", pliego_sint(1, LINEA))
    _sin_clasificar(montaje.documento(documento_id))
    assert montaje.requisitos() == []
    _sin_clasificar(montaje.corregido(documento_id, {"version": "unica"}))

    corregido = montaje.corregido(documento_id, {"rol": "pliego"})

    assert corregido["estado"] != "sin_clasificar"
    assert _campo(corregido, "rol")["efectivo"] == "pliego"
    montaje.drenar()
    _procesado(montaje.documento(documento_id))
    assert [r["texto_literal"] for r in montaje.requisitos()] == [LINEA]
    assert len(montaje.enviadas("extraccion")) == 1


@pytest.mark.fr("FR-06")
@pytest.mark.scenario(f"{CHANGE}:corregir-en-una-licitacion-publicada")
def test_corregir_en_una_licitacion_publicada() -> None:
    montaje, documento_id = _un_documento_clasificado()
    publicada = montaje.publicar()
    assert publicada.status_code == 200, f"publicar devolvió {publicada.status_code}: {publicada.text}"
    antes = montaje.documento(documento_id)

    respuesta = montaje.corregir(documento_id, {"rol": "pliego"})

    assert respuesta.status_code == 409, f"el PATCH devolvió {respuesta.status_code}"
    assert respuesta.json()["type"].endswith("/licitacion-publicada")
    despues = montaje.documento(documento_id)
    assert despues == antes
    assert _campo(despues, "rol") == _valor("anexo_tecnico")


# --- Publicación --------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-01")
@pytest.mark.fr("FR-06")
@pytest.mark.scenario("publicar-licitacion:publicar-con-un-documento-sin-clasificar")
def test_publicar_con_un_documento_sin_clasificar() -> None:
    montaje = _Montaje([_clasificacion(), SIN_ROL], [VACIA, VACIA])
    montaje.procesar("SINT-anexo.pdf", pliego_sint(1, LINEA))
    dudoso = montaje.procesar("SINT-dudoso.pdf", pliego_sint(1, LINEA_OTRA))

    respuesta = montaje.publicar()

    assert _condiciones(respuesta) == [SIN_CLASIFICAR]
    assert montaje.admin.get(montaje.licitacion).json()["estado"] == "borrador"
    montaje.corregido(dudoso, {"rol": "otro"})
    montaje.drenar()
    publicada = montaje.publicar()
    assert publicada.status_code == 200, f"publicar devolvió {publicada.status_code}: {publicada.text}"


@pytest.mark.fr("FR-01")
@pytest.mark.fr("FR-06")
@pytest.mark.scenario("publicar-licitacion:publicar-con-un-documento-sin-clasificar")
def test_publicar_sin_clasificar_en_el_orden_fijo() -> None:
    montaje = _Montaje(
        [_clasificacion(), SIN_ROL],
        [_requisito(LINEA)],
        validaciones=[{"respalda": False, "motivo": "SINT dudoso"}],
        etapas=("lectura", "clasificacion", "extraccion", "validacion"),
    )
    montaje.procesar("SINT-anexo.pdf", pliego_sint(1, LINEA))
    montaje.procesar("SINT-dudoso.pdf", pliego_sint(1, LINEA_OTRA))
    assert [r["estado_revision"] for r in montaje.requisitos()] == ["pendiente_revision"]
    montaje.adjuntar(("SINT-en-cola.pdf", pliego_sint(1, "SINT documento en cola")))

    respuesta = montaje.publicar()

    assert _condiciones(respuesta) == ["documentos_en_proceso", SIN_CLASIFICAR, "requisitos_pendientes"]
