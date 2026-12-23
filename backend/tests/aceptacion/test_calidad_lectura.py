"""Aceptación de la calidad de lectura por página (EBI-155, change `calidad-lectura`).

Caja negra sobre la interfaz pública de `design.md` (`## Public interface` y «Respuestas de la lectura en frío»):
se adjunta el PDF por la API, se drena la cola y se consulta el listado de documentos y los requisitos.

Supuestos de interfaz que fija este archivo:
- `pliego_sint(..., paginas_degradadas=[n])` y `TEXTO_CALIDAD_MEDIA` en `tests/fabricas/pdf.py` (los añade el dev).
  Se importan al usarlos para que la prueba falle por aserción mientras no existan. La página degradada conserva al
  menos una línea legible (sin `(cid:`), distinta del pie «Pagina N de M»: es la cita de la propuesta deficiente.
- `ClienteSimulado` responde en orden: una respuesta por página de extracción y después una por requisito que
  llega a la validación. Las llamadas de validación se cuentan por el `prompt_id` `validacion` de la petición.
- `contenedor.umbrales` es un modelo pydantic que se puede sustituir entre dos consultas (respuesta 8).
- A una empresa, `lectura_deficiente` le llega a `null` o `false`; el design no dice cuál de los dos.
"""

import importlib
from io import BytesIO
from typing import Any

import pytest

from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
MOTIVO_DEFICIENTE = "lectura_deficiente"
MOTIVO_SI = "SINT el fragmento contiene la exigencia con sus condiciones"
VALIDADO = "validado_automaticamente"
PENDIENTE = "pendiente_revision"
UMBRAL = 0.80
LINEA_LIMPIA = "SINT El proponente debe presentar la garantia de seriedad de la oferta."


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


@pytest.fixture
def contenedor(request: pytest.FixtureRequest) -> Any:
    """Contenedor en memoria; solo `lectura`, salvo que `request.param` pida otras etapas."""
    from tests.aceptacion.conftest import CLAVE_ADMIN, CLAVE_SINT_A, CLAVE_SINT_B, EMPRESA_SINT_A, EMPRESA_SINT_B

    modulo = _importar("secopilot.servicios.contenedor")
    instancia = modulo.Contenedor.en_memoria(etapas=getattr(request, "param", {"lectura"}))
    instancia.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    instancia.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    instancia.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)
    return instancia


CON_VALIDACION = pytest.mark.parametrize(
    "contenedor", [{"lectura", "extraccion", "validacion"}], ids=["con-validacion"], indirect=True
)


@pytest.fixture
def licitacion_id(cliente_admin: Any) -> str:
    consulta = cliente_admin.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente_admin.post(
        RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _pliego(paginas: int, texto: str | None = None, **opciones: Any) -> bytes:
    fabrica = _importar("tests.fabricas.pdf")
    try:
        contenido: bytes = fabrica.pliego_sint(paginas, texto, **opciones)
    except TypeError as error:
        pytest.fail(f"`pliego_sint` debe admitir {sorted(opciones)}: {error}")
    return contenido


def _pliego_degradado(texto: str | None = None) -> bytes:
    """Dos páginas, la segunda con glifos `(cid:N)` en la mayoría de sus palabras."""
    return _pliego(2, texto, paginas_degradadas=[2])


def _texto_calidad_media() -> str:
    fabrica = _importar("tests.fabricas.pdf")
    assert hasattr(fabrica, "TEXTO_CALIDAD_MEDIA"), "`tests.fabricas.pdf` debe definir `TEXTO_CALIDAD_MEDIA`"
    texto: str = fabrica.TEXTO_CALIDAD_MEDIA
    return texto


def _linea_legible(pdf: bytes, pagina: int) -> str:
    """La línea legible más larga de la página degradada, leída del propio PDF sintético."""
    import pdfplumber

    with pdfplumber.open(BytesIO(pdf)) as documento:
        lineas = (documento.pages[pagina - 1].extract_text() or "").splitlines()
    legibles = [linea.strip() for linea in lineas if "(cid:" not in linea and not linea.startswith("Pagina ")]
    assert legibles, "la página degradada debe conservar una línea legible además de los `(cid:N)`"
    return max(legibles, key=len)


def _subir(cliente: Any, ruta: str, pdf: bytes) -> dict[str, Any]:
    partes = [("archivos", ("SINT-pliego.pdf", pdf, "application/octet-stream"))]
    subida = cliente.post(ruta, files=partes)
    assert subida.status_code == 201, f"la subida devolvió {subida.status_code}"
    cuerpo = subida.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    documento: dict[str, Any] = guardado
    return documento


def _drenar(contenedor: Any) -> None:
    _importar("secopilot.trabajos.worker").drenar(contenedor)


def _documento(cliente: Any, ruta: str, documento_id: str) -> dict[str, Any]:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200, f"el listado devolvió {respuesta.status_code}"
    for elemento in respuesta.json()["elementos"]:
        if str(elemento["id"]) == documento_id:
            documento: dict[str, Any] = elemento
            return documento
    pytest.fail(f"el listado no incluye el documento {documento_id}")


def _leer(cliente: Any, contenedor: Any, ruta: str, pdf: bytes) -> dict[str, Any]:
    """Sube el PDF, drena la cola y devuelve el `Documento` del listado, ya con los tres campos de calidad."""
    documento_id = str(_subir(cliente, ruta, pdf)["id"])
    _drenar(contenedor)
    documento = _documento(cliente, ruta, documento_id)
    assert documento["paginas"] is not None, f"la lectura no terminó: el documento quedó {documento['estado']}"
    for campo in ("calidad", "calidades", "paginas_lectura_deficiente"):
        assert campo in documento, f"`Documento` debe traer `{campo}`"
    return documento


def _ruta_docs(licitacion_id: str) -> str:
    return f"{RUTA_LICITACIONES}/{licitacion_id}/documentos"


def _por_pagina(documento: dict[str, Any], paginas: int) -> list[float | None]:
    """Las calidades en orden, comprobando que hay una entrada `{pagina, calidad}` por página."""
    calidades = documento["calidades"]
    assert calidades is not None, "un documento leído trae `calidades`"
    assert [set(c) for c in calidades] == [{"pagina", "calidad"}] * paginas, f"calidades: {calidades}"
    assert [c["pagina"] for c in calidades] == list(range(1, paginas + 1))
    return [c["calidad"] for c in calidades]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("calidad-lectura:pagina-nativa-limpia")
def test_pagina_nativa_limpia(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    ruta = _ruta_docs(licitacion_id)
    subido = _subir(cliente_admin, ruta, _pliego(2))
    for campo in ("calidad", "calidades", "paginas_lectura_deficiente"):
        assert campo in subido, f"`Documento` debe traer `{campo}`"
        assert subido[campo] is None, f"sin leer, `{campo}` es null"

    _drenar(contenedor)
    documento = _documento(cliente_admin, ruta, str(subido["id"]))

    calidades = _por_pagina(documento, 2)
    assert all(c is not None and 0.95 <= c <= 1.0 for c in calidades), f"calidades: {calidades}"
    assert documento["calidad"] == min(c for c in calidades if c is not None)
    assert documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("calidad-lectura:pagina-degradada")
def test_pagina_degradada(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    documento = _leer(cliente_admin, contenedor, _ruta_docs(licitacion_id), _pliego_degradado())

    limpia, degradada = _por_pagina(documento, 2)
    assert limpia is not None
    assert limpia >= 0.95
    assert degradada is not None
    assert 0.0 <= degradada < UMBRAL, f"calidad de la página degradada: {degradada}"
    assert documento["paginas_lectura_deficiente"] == [2]
    assert documento["calidad"] == degradada


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("calidad-lectura:pagina-que-requiere-ocr")
def test_pagina_que_requiere_ocr(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    ruta = _ruta_docs(licitacion_id)

    documento = _leer(cliente_admin, contenedor, ruta, _pliego(3, paginas_sin_texto=[2]))

    assert documento["paginas_requieren_ocr"] == [2]
    primera, sin_texto, tercera = _por_pagina(documento, 3)
    assert sin_texto is None, "una página que espera el OCR no tiene calidad"
    assert primera is not None
    assert tercera is not None
    assert documento["calidad"] == min(primera, tercera)
    assert documento["calidad"] >= 0.95
    assert documento["paginas_lectura_deficiente"] == []

    solo_imagen = _leer(cliente_admin, contenedor, ruta, _pliego(1, paginas_sin_texto=[1]))

    assert _por_pagina(solo_imagen, 1) == [None]
    assert solo_imagen["calidad"] is None, "sin ninguna página con calidad, el documento no la tiene"
    assert solo_imagen["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("calidad-lectura:mismo-resultado-en-el-repositorio-de-la-empresa")
def test_mismo_resultado_en_el_repositorio_de_la_empresa(
    cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, licitacion_id: str
) -> None:
    pdf = _pliego_degradado()

    en_licitacion = _leer(cliente_admin, contenedor, _ruta_docs(licitacion_id), pdf)
    en_repositorio = _leer(cliente_sint_a, contenedor, RUTA_REPOSITORIO, pdf)

    assert en_repositorio["paginas_lectura_deficiente"] == [2]
    _, degradada = _por_pagina(en_repositorio, 2)
    assert degradada is not None
    assert degradada < UMBRAL
    for campo in ("calidad", "calidades", "paginas_lectura_deficiente"):
        assert en_repositorio[campo] == en_licitacion[campo], f"`{campo}` difiere entre los dos orígenes"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("calidad-lectura:cambiar-el-umbral")
def test_cambiar_el_umbral(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    ruta = _ruta_docs(licitacion_id)
    con_080 = _leer(cliente_admin, contenedor, ruta, _pliego(1, _texto_calidad_media()))

    (media,) = _por_pagina(con_080, 1)
    assert media is not None
    assert 0.80 <= media < 0.90, f"`TEXTO_CALIDAD_MEDIA` da {media}, fuera de [0,80; 0,90)"
    assert getattr(contenedor.umbrales, "calidad_lectura_umbral", None) == UMBRAL, "umbral de `umbrales.yaml`"
    assert con_080["paginas_lectura_deficiente"] == []
    assert con_080["calidad"] == media

    contenedor.umbrales = contenedor.umbrales.model_copy(update={"calidad_lectura_umbral": 0.90})
    con_090 = _documento(cliente_admin, ruta, str(con_080["id"]))

    assert con_090["paginas_lectura_deficiente"] == [1]
    assert con_090["calidades"] == con_080["calidades"]
    assert con_090["calidad"] == media


def _propuesta(texto: str, pagina: int) -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": pagina, "tipo": "habilitante", "categoria": "documental"}


def _extraer_y_validar(cliente: Any, contenedor: Any, licitacion_id: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Un requisito en la página limpia (1) y otro en la degradada (2); el validador respaldaría los dos.

    Devuelve los dos requisitos por página y los `prompt_id` de todas las peticiones al modelo.
    """
    modelo = _importar("secopilot.ia.modelo")
    pdf = _pliego_degradado(LINEA_LIMPIA)
    linea_degradada = _linea_legible(pdf, 2)
    pedidos: list[str] = []

    class SimuladoEspia(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
        def completar(self, peticion: Any, intento: int = 0) -> Any:
            pedidos.append(peticion.prompt_id)
            return super().completar(peticion, intento)

    veredicto = {"respalda": True, "motivo": MOTIVO_SI}
    respuestas: list[str | dict[str, Any]] = [
        {"requisitos": [_propuesta(LINEA_LIMPIA, 1)]},
        {"requisitos": [_propuesta(linea_degradada, 2)]},
        veredicto,
        veredicto,
    ]
    contenedor.cliente_modelo = modelo.ClienteValidado(
        SimuladoEspia(respuestas), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml"
    )
    _subir(cliente, _ruta_docs(licitacion_id), pdf)
    _drenar(contenedor)
    requisitos = sorted(_requisitos(cliente, licitacion_id), key=lambda r: r["pagina"])
    assert [r["pagina"] for r in requisitos] == [1, 2], f"debe haber un requisito por página: {requisitos}"
    return requisitos, pedidos


def _requisitos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


@CON_VALIDACION
@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-30")
@pytest.mark.scenario("calidad-lectura:propuesta-de-una-pagina-deficiente")
def test_propuesta_de_una_pagina_deficiente(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    (_, deficiente), pedidos = _extraer_y_validar(cliente_admin, contenedor, licitacion_id)

    assert deficiente.get("lectura_deficiente") is True, f"`lectura_deficiente`: {deficiente}"
    assert deficiente["estado_revision"] == PENDIENTE
    assert deficiente["motivo_revision"] == MOTIVO_DEFICIENTE
    assert pedidos.count("validacion") == 1, f"solo se valida el requisito de la página limpia: {pedidos}"
    detalle = cliente_admin.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos/{deficiente['id']}")
    assert detalle.status_code == 200, f"el detalle devolvió {detalle.status_code}"
    assert detalle.json()["lectura_deficiente"] is True
    assert detalle.json()["motivo_revision"] == MOTIVO_DEFICIENTE


@CON_VALIDACION
@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-30")
@pytest.mark.scenario("calidad-lectura:propuesta-de-una-pagina-deficiente")
def test_empresa_no_ve_la_marca_ni_el_motivo(
    cliente_admin: Any, cliente_sint_a: Any, contenedor: Any, licitacion_id: str
) -> None:
    (_, deficiente), _ = _extraer_y_validar(cliente_admin, contenedor, licitacion_id)
    assert deficiente.get("lectura_deficiente") is True, f"`lectura_deficiente`: {deficiente}"
    base = f"{RUTA_LICITACIONES}/{licitacion_id}"
    confirmada = cliente_admin.patch(f"{base}/requisitos/{deficiente['id']}", json={"accion": "confirmar"})
    assert confirmada.status_code == 200, f"la confirmación devolvió {confirmada.status_code}"
    publicada = cliente_admin.post(f"{base}/publicar")
    assert publicada.status_code == 200, f"la publicación devolvió {publicada.status_code}"

    vistos = _requisitos(cliente_sint_a, licitacion_id)

    assert str(deficiente["id"]) in [str(r["id"]) for r in vistos], "la empresa ve el requisito confirmado"
    for requisito in vistos:
        assert not requisito["lectura_deficiente"], "una empresa no debe recibir la marca"
        assert requisito["motivo_revision"] is None, "una empresa no debe recibir el motivo"
        assert MOTIVO_DEFICIENTE not in requisito.values()


@CON_VALIDACION
@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-30")
@pytest.mark.scenario("calidad-lectura:propuesta-de-una-pagina-limpia")
def test_propuesta_de_una_pagina_limpia(cliente_admin: Any, contenedor: Any, licitacion_id: str) -> None:
    (limpia, _), pedidos = _extraer_y_validar(cliente_admin, contenedor, licitacion_id)

    assert "lectura_deficiente" in limpia, "`Requisito` debe traer `lectura_deficiente`"
    assert limpia["lectura_deficiente"] is False
    assert limpia["estado_revision"] == VALIDADO
    assert limpia["motivo_revision"] == MOTIVO_SI
    assert "validacion" in pedidos, "la propuesta limpia pasa por la validación"
