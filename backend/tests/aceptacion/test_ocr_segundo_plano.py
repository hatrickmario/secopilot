"""Aceptación del OCR en segundo plano (EBI-48, change `ocr-segundo-plano`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta el PDF por la
API (licitación o repositorio de la empresa), se corre la cola con un `Contenedor.en_memoria(motor_ocr=…)` y se consultan
los documentos, los bloques, los requisitos y la ejecución. El repositorio de la empresa no tiene ruta de bloques: se
leen por `Contenedor.bloques`.

Lo que estas pruebas esperan, además de la interfaz escrita:
- `secopilot.lectores.ocr` define `MotorOcrDeterminista`, `MotorOcrHttp` y lo que ambos usan; `MotorOcrHttp` llama con
  `httpx` por su transporte HTTP normal (aquí se sustituye `httpx.HTTPTransport.handle_request`: G1 corre sin sockets).
- `Contenedor.en_memoria` usa el motor que recibe aunque sea un envoltorio propio de la prueba (`Protocol`), y le pide
  cada página con `reconocer(entrada)`.
- Con `pausa_tras=N`, cuando el motor se detiene las N páginas ya cuentan en `paginas_ocr.hechas`.
- Las páginas servidas desde la caché también cuentan como hechas en `paginas_ocr`.
- Las fábricas nuevas (`pliego_sint(texto_ocr=…, tablas_ocr=…)`) las escribe el dev; todo lo nuevo se importa dentro de
  las pruebas.
"""

import importlib
import inspect
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import httpx
import pytest

from tests.aceptacion.conftest import (
    CABECERA_CSRF,
    CLAVE_ADMIN,
    CLAVE_SINT_A,
    CLAVE_SINT_B,
    EMPRESA_SINT_A,
    EMPRESA_SINT_B,
)
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
CODIGO_OTRO = "SINT-HUMO-001"
RUTA_LICITACIONES = "/api/v1/licitaciones"
RUTA_REPOSITORIO = "/api/v1/repositorio/documentos"
UMBRAL = 0.80
LIMITE_S = 30.0

TEXTOS = {
    1: "SINT primera pagina escaneada con la garantia de seriedad",
    2: "SINT segunda pagina escaneada sobre el registro mercantil",
    3: "SINT tercera pagina escaneada con la capacidad financiera",
    4: "SINT cuarta pagina escaneada del director de proyecto",
}
OTROS_TEXTOS = {n: f"SINT otro documento escaneado, folio {n}" for n in (1, 2, 3, 4)}
TEXTO_ILEGIBLE = "SINT xzq kkrt zzt pfff brr qwrt mnx ptk grrr"
LINEA_NATIVA = "SINT El proponente debe presentar la garantia de seriedad de la oferta."
LINEA_ESCANEADA = "SINT El proponente debe aportar el registro mercantil vigente."
LINEA_INVENTADA = "SINT El proponente debe entregar una muestra fisica del producto."
TABLA_HTML = (
    "<table><tr><th>SINT concepto</th><th>SINT valor</th></tr>"
    "<tr><td>SINT patrimonio</td><td>SINT cien</td></tr>"
    "<tr><td>SINT liquidez</td><td>SINT dos</td></tr></table>"
)
FILAS = ["SINT concepto | SINT valor", "SINT patrimonio | SINT cien", "SINT liquidez | SINT dos"]
VACIA: dict[str, Any] = {"requisitos": []}


def _importar(nombre: str) -> Any:
    try:
        return importlib.import_module(nombre)
    except ImportError as error:
        pytest.fail(f"no se puede importar `{nombre}`: {error}")


def _ocr() -> Any:
    return _importar("secopilot.lectores.ocr")


def _determinista(**opciones: Any) -> Any:
    return _ocr().MotorOcrDeterminista(**opciones)


class _MotorContador:
    """Envuelve al determinista y anota qué páginas se le pidieron."""

    def __init__(self, segundos: float = 0.0) -> None:
        self._motor = _determinista()
        self._segundos = segundos
        self.version: str = self._motor.version
        self.paginas: list[int] = []

    def reconocer(self, entrada: Any) -> Any:
        assert entrada.imagen_png.startswith(b"\x89PNG"), "el motor recibe la página renderizada en PNG"
        self.paginas.append(entrada.numero_pagina)
        # Simula la duración del motor (no sincroniza nada): ocupa el hilo ese tiempo.
        hasta = time.perf_counter() + self._segundos
        while time.perf_counter() < hasta:
            pass
        return self._motor.reconocer(entrada)


# --- Montaje ------------------------------------------------------------------------------------------------------


def _montar(
    motor: Callable[[], Any], etapas: tuple[str, ...] = ("lectura",), respuestas: list[dict[str, Any]] | None = None
) -> tuple[Any, list[str]]:
    """Contenedor en memoria con ese motor; devuelve también los mensajes que recibió el modelo simulado.

    `motor` es una función para que el import del módulo nuevo ocurra después de comprobar la interfaz.
    """
    modulo = _importar("secopilot.servicios.contenedor")
    parametros = inspect.signature(modulo.Contenedor.en_memoria).parameters
    assert "motor_ocr" in parametros, "`Contenedor.en_memoria` debe admitir `motor_ocr` (ocr-segundo-plano)"
    modelo = _importar("secopilot.ia.modelo")
    enviados: list[str] = []

    class SimuladoEspia(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
        def completar(self, peticion: Any, intento: int = 0) -> Any:
            enviados.append("\n".join(m.contenido for m in peticion.mensajes))
            return super().completar(peticion, intento)

    cliente = modelo.ClienteValidado(
        SimuladoEspia(list(respuestas or [])), concurrencia_max=4, precios=RAIZ / "prompts" / "precios.yaml"
    )
    contenedor = modulo.Contenedor.en_memoria(etapas=set(etapas), cliente_modelo=cliente, motor_ocr=motor())
    _crear_cuentas(contenedor)
    return contenedor, enviados


def _crear_cuentas(contenedor: Any) -> None:
    contenedor.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
    contenedor.crear_cuenta("SINT-A", CLAVE_SINT_A, "empresa", empresa_id=EMPRESA_SINT_A)
    contenedor.crear_cuenta("SINT-B", CLAVE_SINT_B, "empresa", empresa_id=EMPRESA_SINT_B)


def _cliente(contenedor: Any, usuario: str = "admin", clave: str = CLAVE_ADMIN) -> Any:
    from fastapi.testclient import TestClient

    app = _importar("secopilot.api.app").crear_app(contenedor)
    cliente = TestClient(app, headers=dict(CABECERA_CSRF))
    respuesta = cliente.post("/api/v1/sesion", json={"usuario": usuario, "clave": clave})
    assert respuesta.status_code == 200, f"el inicio de sesión de {usuario} devolvió {respuesta.status_code}"
    return cliente


def _borrador(cliente: Any, codigo: str = CODIGO_DEMO) -> str:
    consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": codigo})
    assert consulta.status_code == 200, f"la consulta del proceso devolvió {consulta.status_code}"
    creada = cliente.post(
        RUTA_LICITACIONES, json={"codigo": codigo, "url_proceso": consulta.json()["fichas"][0]["url"]}
    )
    assert creada.status_code == 201, f"la creación del borrador devolvió {creada.status_code}"
    return str(creada.json()["id"])


def _ruta(licitacion_id: str) -> str:
    return f"{RUTA_LICITACIONES}/{licitacion_id}/documentos"


def _pliego(
    paginas: int,
    texto: str | None = None,
    *,
    sin_texto: tuple[int, ...] = (),
    texto_ocr: dict[int, str] | None = None,
    tablas_ocr: dict[int, str] | None = None,
) -> bytes:
    fabrica = _importar("tests.fabricas.pdf")
    nuevos = {n: v for n, v in (("texto_ocr", texto_ocr), ("tablas_ocr", tablas_ocr)) if v is not None}
    parametros = inspect.signature(fabrica.pliego_sint).parameters
    for nombre in nuevos:
        assert nombre in parametros, f"`pliego_sint` debe admitir `{nombre}` (ocr-segundo-plano)"
    contenido: bytes = fabrica.pliego_sint(paginas, texto, paginas_sin_texto=sin_texto, **nuevos)
    return contenido


def _escaneado(textos: dict[int, str] | None = None) -> bytes:
    """Un PDF de cuatro páginas imagen."""
    return _pliego(4, sin_texto=(1, 2, 3, 4), texto_ocr=textos or TEXTOS)


def _adjuntar(cliente: Any, ruta: str, nombre: str, contenido: bytes) -> str:
    respuesta = cliente.post(ruta, files=[("archivos", (nombre, contenido, "application/octet-stream"))])
    assert respuesta.status_code == 201, f"la subida a {ruta} devolvió {respuesta.status_code}"
    cuerpo = respuesta.json()
    assert cuerpo["rechazados"] == [], f"rechazados: {cuerpo['rechazados']}"
    (guardado,) = cuerpo["guardados"]
    return str(guardado["id"])


def _drenar(contenedor: Any) -> None:
    _importar("secopilot.trabajos.worker").drenar(contenedor)


def _documento(cliente: Any, ruta: str, documento_id: str) -> dict[str, Any]:
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200, f"el listado de {ruta} devolvió {respuesta.status_code}"
    (documento,) = [d for d in respuesta.json()["elementos"] if str(d["id"]) == documento_id]
    elemento: dict[str, Any] = documento
    return elemento


def _procesado(cliente: Any, ruta: str, documento_id: str) -> dict[str, Any]:
    documento = _documento(cliente, ruta, documento_id)
    assert documento["estado"] == "procesado", f"quedó {documento['estado']} ({documento.get('causa_fallo')})"
    return documento


def _bloques(cliente: Any, ruta: str, documento_id: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(f"{ruta}/{documento_id}/bloques", params={"limite": 200})
    assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return sorted(elementos, key=lambda b: (b["pagina"], b["orden"]))


def _comparables(bloques: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    """Lo que dos lecturas del mismo archivo deben tener igual (sin identificadores)."""
    return [
        (b["pagina"], b["orden"], b["tipo"], b["texto"], tuple(b["caja"]), b["localizador"], b["seccion"])
        for b in bloques
    ]


def _bloques_de_empresa(contenedor: Any, documento_id: str, empresa_id: str) -> list[tuple[Any, ...]]:
    bloques, total = contenedor.bloques.listar(
        UUID(documento_id), ambito_id=UUID(empresa_id), owner_id=UUID(empresa_id), limite=200
    )
    assert total == len(bloques)
    return [
        (b.pagina, b.orden, str(b.tipo), b.texto, tuple(b.caja or ()), b.localizador, b.seccion)
        for b in sorted(bloques, key=lambda b: (b.pagina, b.orden))
    ]


def _plano(texto: str) -> str:
    return " ".join(texto.split())


def _texto_de_pagina(bloques: list[dict[str, Any]], pagina: int) -> str:
    return _plano(" ".join(b["texto"] for b in bloques if b["pagina"] == pagina))


def _requisitos(cliente: Any, licitacion_id: str) -> list[dict[str, Any]]:
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
    assert respuesta.status_code == 200, f"la ruta de requisitos devolvió {respuesta.status_code}"
    elementos: list[dict[str, Any]] = respuesta.json()["elementos"]
    return elementos


def _ejecucion(cliente: Any, licitacion_id: str) -> dict[str, Any]:
    detalle = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}")
    assert detalle.status_code == 200
    ejecucion_id = detalle.json().get("ultima_ejecucion_id")
    assert ejecucion_id, "la licitación debe traer `ultima_ejecucion_id`"
    respuesta = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/ejecuciones/{ejecucion_id}")
    assert respuesta.status_code == 200, f"la ejecución devolvió {respuesta.status_code}"
    cuerpo: dict[str, Any] = respuesta.json()
    for campo in ("ocr_segundos_por_pagina", "ocr_paginas_en_paralelo"):
        assert campo in cuerpo, f"`Ejecucion` debe traer `{campo}`"
    return cuerpo


@contextmanager
def _en_segundo_plano(funcion: Callable[[], Any], continuar: threading.Event) -> Iterator[threading.Thread]:
    """Corre `funcion` en un hilo. Al salir libera al motor, une el hilo y exige que no haya lanzado nada."""
    errores: list[BaseException] = []

    def correr() -> None:
        try:
            funcion()
        except BaseException as error:
            errores.append(error)

    hilo = threading.Thread(target=correr, daemon=True)
    hilo.start()
    try:
        yield hilo
    finally:
        continuar.set()
        hilo.join(LIMITE_S)
    assert not hilo.is_alive(), "el hilo del worker no terminó"
    assert errores == [], f"el hilo del worker terminó con excepción: {errores!r}"


def _esperar_avance(cliente: Any, ruta: str, documento_id: str, hechas: int, hilo: threading.Thread) -> dict[str, Any]:
    """Sondea el listado hasta que el avance llegue a `hechas` páginas; con límite."""
    fin = time.monotonic() + LIMITE_S
    while True:
        vivo = hilo.is_alive()
        documento = _documento(cliente, ruta, documento_id)
        avance = documento.get("paginas_ocr")
        if avance is not None and avance["hechas"] >= hechas:
            return documento
        assert vivo, f"el worker terminó sin llegar a {hechas} páginas de OCR: {avance}"
        assert time.monotonic() < fin, f"el avance no llegó a {hechas} páginas: {avance}"
        threading.Event().wait(0.01)


# --- Páginas escaneadas -------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:pdf-con-cuatro-paginas-imagen")
def test_pdf_con_cuatro_paginas_imagen() -> None:
    contenedor, _ = _montar(_determinista)
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    documento_id = _adjuntar(cliente, ruta, "SINT-escaneado.pdf", _escaneado())
    _drenar(contenedor)

    documento = _procesado(cliente, ruta, documento_id)
    bloques = _bloques(cliente, ruta, documento_id)
    assert documento["paginas"] == 4
    assert documento["paginas_requieren_ocr"] == [1, 2, 3, 4]
    assert documento["paginas_ocr"] == {"hechas": 4, "total": 4}
    assert {b["pagina"] for b in bloques} == {1, 2, 3, 4}
    for pagina, texto in TEXTOS.items():
        assert _texto_de_pagina(bloques, pagina) == texto
    for bloque in bloques:
        assert bloque["tipo"] == "texto"
        assert bloque["localizador"] == f"p. {bloque['pagina']}"
        assert bloque["seccion"] is None
        x0, top, x1, bottom = bloque["caja"]
        assert 0 <= x0 < x1 <= 612, f"la caja va en puntos PDF de una página carta: {bloque['caja']}"
        assert 0 <= top < bottom <= 792, f"la caja va en puntos PDF de una página carta: {bloque['caja']}"
    assert [c["pagina"] for c in documento["calidades"]] == [1, 2, 3, 4]
    calidades = [c["calidad"] for c in documento["calidades"]]
    assert all(c is not None and 0.95 <= c <= 1 for c in calidades), f"texto legible: {calidades}"
    assert documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:pdf-con-cuatro-paginas-imagen")
def test_cada_fila_de_una_tabla_escaneada_es_un_bloque() -> None:
    contenedor, _ = _montar(_determinista)
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    pdf = _pliego(2, sin_texto=(1, 2), texto_ocr={1: TEXTOS[1], 2: TEXTOS[2]}, tablas_ocr={2: TABLA_HTML})
    documento_id = _adjuntar(cliente, ruta, "SINT-tabla.pdf", pdf)
    _drenar(contenedor)

    _procesado(cliente, ruta, documento_id)
    bloques = _bloques(cliente, ruta, documento_id)
    # Desde `normalizar-tablas` la fila de encabezado es un bloque `encabezado` y no una `fila_tabla`.
    (encabezado,) = [b for b in bloques if b["tipo"] == "encabezado"]
    assert (encabezado["pagina"], encabezado["localizador"]) == (2, "p. 2, tabla 1, encabezado")
    assert all(celda in encabezado["texto"] for celda in FILAS[0].split(" | "))
    assert len(encabezado["caja"]) == 4
    filas = [b for b in bloques if b["tipo"] == "fila_tabla"]
    assert [(b["pagina"], b["texto"]) for b in filas] == [(2, fila) for fila in FILAS[1:]]
    assert [b["localizador"] for b in filas] == ["p. 2, tabla 1, fila 1", "p. 2, tabla 1, fila 2"]
    assert all(len(b["caja"]) == 4 for b in filas)
    assert [b["texto"] for b in bloques if b["tipo"] == "texto"] == [TEXTOS[1], TEXTOS[2]]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:pagina-escaneada-degradada")
def test_pagina_escaneada_degradada() -> None:
    contenedor, _ = _montar(_determinista)
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    pdf = _pliego(2, sin_texto=(1, 2), texto_ocr={1: TEXTOS[1], 2: TEXTO_ILEGIBLE})
    documento_id = _adjuntar(cliente, ruta, "SINT-degradado.pdf", pdf)
    _drenar(contenedor)

    documento = _procesado(cliente, ruta, documento_id)
    assert _texto_de_pagina(_bloques(cliente, ruta, documento_id), 2) == TEXTO_ILEGIBLE
    assert [c["pagina"] for c in documento["calidades"]] == [1, 2]
    limpia, degradada = (c["calidad"] for c in documento["calidades"])
    assert limpia is not None
    assert limpia >= 0.95
    assert degradada is not None
    assert 0 < degradada < UMBRAL, f"calidad de la página degradada: {degradada}"
    assert documento["paginas_lectura_deficiente"] == [2]
    assert documento["calidad"] == degradada


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:requisitos-de-una-pagina-escaneada")
def test_requisitos_de_una_pagina_escaneada() -> None:
    propuesta = {"tipo": "habilitante", "categoria": "documental"}
    respuestas = [
        {"requisitos": [{"texto_literal": LINEA_NATIVA, "pagina": 1, **propuesta}]},
        {
            "requisitos": [
                {"texto_literal": LINEA_ESCANEADA, "pagina": 2, **propuesta},
                {"texto_literal": LINEA_INVENTADA, "pagina": 2, **propuesta},
            ]
        },
    ]
    contenedor, enviados = _montar(_determinista, ("lectura", "extraccion"), respuestas)
    cliente = _cliente(contenedor)
    licitacion_id = _borrador(cliente)
    pdf = _pliego(2, LINEA_NATIVA, sin_texto=(2,), texto_ocr={2: LINEA_ESCANEADA})
    documento_id = _adjuntar(cliente, _ruta(licitacion_id), "SINT-mixto.pdf", pdf)
    _drenar(contenedor)

    documento = _procesado(cliente, _ruta(licitacion_id), documento_id)
    assert len(enviados) == 2, "una petición de extracción por página, también la escaneada"
    assert LINEA_ESCANEADA in enviados[1], "el modelo recibe el texto del OCR"
    requisitos = sorted(_requisitos(cliente, licitacion_id), key=lambda r: r["pagina"])
    assert [(r["pagina"], r["texto_literal"], r["localizador"]) for r in requisitos] == [
        (1, LINEA_NATIVA, "p. 1"),
        (2, LINEA_ESCANEADA, "p. 2"),
    ]
    assert requisitos[1]["lectura_deficiente"] is False
    assert documento["requisitos_descartados"] == 1, "la cita que no está en el texto del OCR se descarta"
    # La página con texto no se lee por OCR.
    assert documento["paginas_ocr"] == {"hechas": 1, "total": 1}
    assert documento["paginas_requieren_ocr"] == [2]


# --- En segundo plano ---------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:otros-documentos-sin-esperar")
def test_otros_documentos_sin_esperar() -> None:
    continuar = threading.Event()
    propuesta = {"texto_literal": LINEA_NATIVA, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}
    contenedor, _ = _montar(
        lambda: _determinista(pausa_tras=1, continuar=continuar),
        ("lectura", "extraccion"),
        [{"requisitos": [propuesta]}, VACIA, VACIA, VACIA, VACIA],
    )
    cliente = _cliente(contenedor)
    licitacion_id = _borrador(cliente)
    ruta = _ruta(licitacion_id)
    escaneado = _adjuntar(cliente, ruta, "SINT-escaneado.pdf", _escaneado())
    worker = _importar("secopilot.trabajos.worker")

    with _en_segundo_plano(lambda: worker.procesar_siguiente(contenedor), continuar) as hilo:
        _esperar_avance(cliente, ruta, escaneado, 1, hilo)
        con_texto = _adjuntar(cliente, ruta, "SINT-texto.pdf", _pliego(1, LINEA_NATIVA))
        # En otro hilo solo para que un bloqueo no deje colgada la prueba.
        # Con su propio `Event`: salir de este bloque no puede liberar al motor del escaneado.
        with _en_segundo_plano(lambda: worker.drenar(contenedor), threading.Event()) as otro:
            otro.join(LIMITE_S / 2)
            assert not otro.is_alive(), "el documento con texto espera al OCR del escaneado"
        documento = _procesado(cliente, ruta, con_texto)
        assert documento["paginas_ocr"] is None, "sin páginas de OCR no hay avance"
        requisitos = _requisitos(cliente, licitacion_id)
        assert [(r["documento_id"], r["texto_literal"]) for r in requisitos] == [(con_texto, LINEA_NATIVA)]
        assert _documento(cliente, ruta, escaneado)["estado"] == "en_procesamiento"

    _drenar(contenedor)
    _procesado(cliente, ruta, escaneado)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:avance-del-ocr")
def test_avance_del_ocr() -> None:
    continuar = threading.Event()
    contenedor, _ = _montar(lambda: _determinista(pausa_tras=2, continuar=continuar))
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    documento_id = _adjuntar(cliente, ruta, "SINT-escaneado.pdf", _escaneado())
    assert _documento(cliente, ruta, documento_id)["paginas_ocr"] is None, "sin empezar a leer no hay avance"
    worker = _importar("secopilot.trabajos.worker")

    with _en_segundo_plano(lambda: worker.procesar_siguiente(contenedor), continuar) as hilo:
        documento = _esperar_avance(cliente, ruta, documento_id, 2, hilo)
        assert documento["paginas_ocr"] == {"hechas": 2, "total": 4}
        assert documento["estado"] == "en_procesamiento"

    documento = _procesado(cliente, ruta, documento_id)
    assert documento["paginas_ocr"] == {"hechas": 4, "total": 4}


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:avance-del-ocr")
def test_sin_motor_no_hay_avance_ni_bloques() -> None:
    modulo = _importar("secopilot.servicios.contenedor")
    contenedor = modulo.Contenedor.en_memoria(etapas={"lectura"})
    _crear_cuentas(contenedor)
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    documento_id = _adjuntar(cliente, ruta, "SINT-escaneado.pdf", _pliego(2, sin_texto=(1, 2)))
    _drenar(contenedor)

    documento = _procesado(cliente, ruta, documento_id)
    assert documento["paginas_requieren_ocr"] == [1, 2]
    assert _bloques(cliente, ruta, documento_id) == []
    assert "paginas_ocr" in documento, "`Documento` debe traer `paginas_ocr`"
    assert documento["paginas_ocr"] is None


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:fallo-del-motor-de-ocr")
@pytest.mark.parametrize("fallo", ["sin-respuesta", "error-503"])
def test_fallo_del_motor_de_ocr(fallo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    peticiones: list[tuple[str, str, bytes]] = []

    def motor_caido(_: Any, peticion: httpx.Request) -> httpx.Response:
        peticiones.append((peticion.method, peticion.url.path, peticion.read()))
        if fallo == "sin-respuesta":
            raise httpx.ConnectError("SINT sin respuesta", request=peticion)
        return httpx.Response(503, request=peticion)

    contenedor, _ = _montar(lambda: _ocr().MotorOcrHttp("http://sint-ocr.invalid:8765", intentos=3, espera_s=0))
    cliente = _cliente(contenedor)
    ruta = _ruta(_borrador(cliente))
    escaneado = _adjuntar(cliente, ruta, "SINT-escaneado.pdf", _escaneado())
    con_texto = _adjuntar(cliente, ruta, "SINT-texto.pdf", _pliego(1, LINEA_NATIVA))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", motor_caido)
    _drenar(contenedor)

    documento = _documento(cliente, ruta, escaneado)
    assert documento["estado"] == "error_lectura"
    assert documento["causa_fallo"] == "lectura:ocr_no_disponible"
    assert _bloques(cliente, ruta, escaneado) == []
    # Tres intentos de la primera página y nada más: ni otra página ni un reintento de la cola.
    assert len(peticiones) == 3, f"peticiones: {len(peticiones)}"
    metodo, camino, png = peticiones[0]
    assert (metodo, camino) == ("POST", "/ocr")
    assert png.startswith(b"\x89PNG")
    ancho, alto = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    # pypdfium2 redondea hacia arriba: el alto puede salir con un píxel de más.
    assert ancho in (2550, 2551), f"una página carta a 300 DPI: {ancho}x{alto}"
    assert alto in (3300, 3301), f"una página carta a 300 DPI: {ancho}x{alto}"
    _procesado(cliente, ruta, con_texto)
    assert _bloques(cliente, ruta, con_texto)


# --- Caché por huella y propietario -------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:mismo-documento-en-otra-licitacion")
def test_mismo_documento_en_otra_licitacion() -> None:
    motores: list[_MotorContador] = []

    def contador() -> _MotorContador:
        motores.append(_MotorContador())
        return motores[0]

    contenedor, _ = _montar(contador)
    (motor,) = motores
    cliente = _cliente(contenedor)
    primera, segunda = _borrador(cliente), _borrador(cliente, CODIGO_OTRO)
    assert primera != segunda
    pdf = _escaneado()
    uno = _adjuntar(cliente, _ruta(primera), "SINT-escaneado.pdf", pdf)
    _drenar(contenedor)
    _procesado(cliente, _ruta(primera), uno)
    assert sorted(motor.paginas) == [1, 2, 3, 4]

    dos = _adjuntar(cliente, _ruta(segunda), "SINT-escaneado.pdf", pdf)
    _drenar(contenedor)

    documento = _procesado(cliente, _ruta(segunda), dos)
    assert len(motor.paginas) == 4, "el OCR de un documento ya procesado no se repite"
    assert documento["paginas_ocr"] == {"hechas": 4, "total": 4}
    assert documento["calidades"] == _procesado(cliente, _ruta(primera), uno)["calidades"]
    originales = _comparables(_bloques(cliente, _ruta(primera), uno))
    assert originales
    assert _comparables(_bloques(cliente, _ruta(segunda), dos)) == originales
    registro = _ejecucion(cliente, segunda)
    assert registro["ocr_segundos_por_pagina"] is None, "una página de la caché no cuenta"
    assert registro["ocr_paginas_en_paralelo"] is None
    assert _ejecucion(cliente, primera)["ocr_segundos_por_pagina"] is not None

    # Otra huella no comparte la caché.
    tercero = _adjuntar(cliente, _ruta(segunda), "SINT-otro.pdf", _escaneado(OTROS_TEXTOS))
    _drenar(contenedor)
    _procesado(cliente, _ruta(segunda), tercero)
    assert len(motor.paginas) == 8
    assert _texto_de_pagina(_bloques(cliente, _ruta(segunda), tercero), 1) == OTROS_TEXTOS[1]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:mismo-documento-en-dos-empresas")
def test_mismo_documento_en_dos_empresas() -> None:
    motores: list[_MotorContador] = []

    def contador() -> _MotorContador:
        motores.append(_MotorContador())
        return motores[0]

    contenedor, _ = _montar(contador)
    (motor,) = motores
    sint_a = _cliente(contenedor, "SINT-A", CLAVE_SINT_A)
    sint_b = _cliente(contenedor, "SINT-B", CLAVE_SINT_B)
    pdf = _escaneado()
    de_a = _adjuntar(sint_a, RUTA_REPOSITORIO, "SINT-escaneado.pdf", pdf)
    _drenar(contenedor)
    _procesado(sint_a, RUTA_REPOSITORIO, de_a)
    assert len(motor.paginas) == 4

    de_b = _adjuntar(sint_b, RUTA_REPOSITORIO, "SINT-escaneado.pdf", pdf)
    _drenar(contenedor)

    _procesado(sint_b, RUTA_REPOSITORIO, de_b)
    assert sorted(motor.paginas) == [1, 1, 2, 2, 3, 3, 4, 4], "una vez por cada empresa"
    bloques_b = _bloques_de_empresa(contenedor, de_b, EMPRESA_SINT_B)
    assert bloques_b
    assert bloques_b == _bloques_de_empresa(contenedor, de_a, EMPRESA_SINT_A)


# --- Tiempos ------------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:tiempos-registrados")
def test_tiempos_registrados() -> None:
    contenedor, _ = _montar(_determinista)
    cliente = _cliente(contenedor)
    licitacion_id = _borrador(cliente)
    documento_id = _adjuntar(cliente, _ruta(licitacion_id), "SINT-escaneado.pdf", _escaneado())
    _drenar(contenedor)
    _procesado(cliente, _ruta(licitacion_id), documento_id)

    registro = _ejecucion(cliente, licitacion_id)
    segundos = registro["ocr_segundos_por_pagina"]
    assert segundos is not None
    assert segundos >= 0
    assert contenedor.umbrales.OCR_CONCURRENCIA_MAX == 1
    assert registro["ocr_paginas_en_paralelo"] == contenedor.umbrales.OCR_CONCURRENCIA_MAX


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:tiempos-registrados")
def test_los_segundos_son_la_media_por_pagina() -> None:
    duracion = 0.3
    contenedor, _ = _montar(lambda: _MotorContador(segundos=duracion))
    cliente = _cliente(contenedor)
    licitacion_id = _borrador(cliente)
    documento_id = _adjuntar(cliente, _ruta(licitacion_id), "SINT-escaneado.pdf", _escaneado())
    _drenar(contenedor)
    _procesado(cliente, _ruta(licitacion_id), documento_id)

    segundos = _ejecucion(cliente, licitacion_id)["ocr_segundos_por_pagina"]
    assert segundos is not None
    # La suma de las cuatro páginas sería 1,2 s o más.
    assert duracion <= segundos < 3 * duracion, f"media por página: {segundos}"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:tiempos-registrados")
def test_una_ejecucion_sin_ocr_no_tiene_tiempos() -> None:
    contenedor, _ = _montar(_determinista)
    cliente = _cliente(contenedor)
    licitacion_id = _borrador(cliente)
    documento_id = _adjuntar(cliente, _ruta(licitacion_id), "SINT-texto.pdf", _pliego(2, LINEA_NATIVA))
    _drenar(contenedor)
    assert _procesado(cliente, _ruta(licitacion_id), documento_id)["paginas_ocr"] is None

    registro = _ejecucion(cliente, licitacion_id)
    assert registro["ocr_segundos_por_pagina"] is None
    assert registro["ocr_paginas_en_paralelo"] is None


# --- Repositorio de la empresa ------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("ocr-segundo-plano:pdf-escaneado-de-la-empresa")
def test_pdf_escaneado_de_la_empresa() -> None:
    contenedor, _ = _montar(_determinista, ("lectura", "indexacion"))
    admin = _cliente(contenedor)
    sint_a = _cliente(contenedor, "SINT-A", CLAVE_SINT_A)
    licitacion_id = _borrador(admin)
    pdf = _escaneado()
    en_licitacion = _adjuntar(admin, _ruta(licitacion_id), "SINT-escaneado.pdf", pdf)
    en_repositorio = _adjuntar(sint_a, RUTA_REPOSITORIO, "SINT-escaneado.pdf", pdf)
    _drenar(contenedor)

    propio = _procesado(sint_a, RUTA_REPOSITORIO, en_repositorio)
    ajeno = _procesado(admin, _ruta(licitacion_id), en_licitacion)
    for campo in ("paginas", "paginas_requieren_ocr", "paginas_ocr", "calidad", "calidades"):
        assert propio[campo] == ajeno[campo], f"`{campo}` difiere entre los dos orígenes"
    assert propio["paginas_ocr"] == {"hechas": 4, "total": 4}
    de_licitacion = _comparables(_bloques(admin, _ruta(licitacion_id), en_licitacion))
    assert {b[0] for b in de_licitacion} == {1, 2, 3, 4}
    assert _bloques_de_empresa(contenedor, en_repositorio, EMPRESA_SINT_A) == de_licitacion
    assert propio["fragmentos"] >= 4
    for pagina, texto in TEXTOS.items():
        hallado = contenedor.indice.buscar(texto, owner_id=EMPRESA_SINT_A, doc_ids=[en_repositorio], limite=30)
        payloads = [dict(hit.payload) for hit in hallado.lexica + hallado.densa]
        assert payloads, "no hay fragmentos del documento en el índice"
        assert all(p["owner_id"] == EMPRESA_SINT_A for p in payloads)
        assert any(p["pagina"] == pagina and texto in _plano(p["texto"]) for p in payloads), f"falta la página {pagina}"
    de_b = contenedor.indice.buscar(TEXTOS[1], owner_id=EMPRESA_SINT_B, doc_ids=None, limite=30)
    assert de_b.lexica == []
    assert de_b.densa == []
