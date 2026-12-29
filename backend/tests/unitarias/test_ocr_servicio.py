"""La fase de OCR de la etapa `lectura` (EBI-48): semáforo, caché, avance, calidad, orden y latido."""

import hashlib
import io
import threading
import time
from typing import Any, ClassVar
from uuid import UUID, uuid4

import httpx
import pypdfium2  # type: ignore[import-untyped]  # no publica tipos
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from secopilot.config import Config
from secopilot.dominio.bloques import TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION, OwnerId
from secopilot.dominio.trabajos import Ambito, EstadoTrabajo, Etapa, TipoPropietario
from secopilot.ia.umbrales import cargar_umbrales
from secopilot.lectores import comun, ocr
from secopilot.lectores.comun import Caja
from secopilot.servicios import ocr as servicio
from secopilot.servicios.contenedor import Contenedor, crear_motor_ocr
from secopilot.servicios.documentos import ArchivoSubido, adjuntar, listar_documentos
from secopilot.servicios.repositorio import cargar
from secopilot.trabajos import worker
from tests.fabricas.ocr import ocr_respuesta_sint
from tests.fabricas.pdf import pliego_sint
from tests.unitarias.test_lectura_servicio import _licitacion

ESCANEADO = pliego_sint(2, paginas_sin_texto=(1, 2), texto_ocr={1: "SINT una pagina", 2: "SINT otra pagina"})


class _Motor:
    """Un motor de prueba: `respuesta` para todas las páginas y el recuento de llamadas."""

    def __init__(self, respuesta: ocr.PaginaOcr | None = None, version: str = "sint-1") -> None:
        self.version = version
        self.llamadas = 0
        self.respuesta = respuesta if respuesta is not None else ocr.PaginaOcr([], [])

    def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
        self.llamadas += 1
        return self.respuesta


def _pagina(*textos: str) -> ocr.PaginaOcr:
    return ocr.PaginaOcr(
        [ocr.BloqueOcr(t, Caja(72, 100 + 20 * i, 300, 110 + 20 * i)) for i, t in enumerate(textos)], []
    )


def _contenedor(motor: ocr.MotorOcr | None, **opciones: Any) -> Contenedor:
    return Contenedor.en_memoria(etapas={"lectura"}, motor_ocr=motor, **opciones)


def _cargar(contenedor: Contenedor, contenido: bytes, empresa: OwnerId) -> UUID:
    resultado = cargar(contenedor, [ArchivoSubido("SINT-a.pdf", io.BytesIO(contenido))], owner_id=empresa)
    return resultado.guardados[0].documento.id


def _bloques(contenedor: Contenedor, documento_id: UUID, empresa: OwnerId) -> list[Any]:
    return contenedor.bloques.listar(documento_id, ambito_id=empresa, owner_id=empresa, limite=1000)[0]


def _leer(motor: ocr.MotorOcr | None, contenido: bytes) -> tuple[Contenedor, OwnerId, UUID]:
    contenedor, empresa = _contenedor(motor), OwnerId(uuid4())
    documento_id = _cargar(contenedor, contenido, empresa)
    worker.drenar(contenedor)
    return contenedor, empresa, documento_id


def _causa(contenedor: Contenedor, empresa: OwnerId) -> str | None:
    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, empresa, tipo_propietario=TipoPropietario.empresa, owner_id=empresa
    )
    return trabajo.causa_fallo


def test_la_configuracion_elige_el_motor() -> None:
    assert crear_motor_ocr(Config(_env_file=None)) is None
    assert isinstance(crear_motor_ocr(Config(_env_file=None, motor_ocr="determinista")), ocr.MotorOcrDeterminista)
    http = crear_motor_ocr(Config(_env_file=None, motor_ocr="http"))
    assert isinstance(http, ocr.MotorOcrHttp)
    assert Config(_env_file=None).ocr_url == "http://127.0.0.1:8765"
    assert Contenedor.en_memoria().motor_ocr is None


def test_el_motor_del_contenedor_llama_a_ocr_url_con_una_espera_amplia(monkeypatch: pytest.MonkeyPatch) -> None:
    peticiones: list[tuple[str, dict[str, float]]] = []

    def manejar(_: httpx.HTTPTransport, peticion: httpx.Request) -> httpx.Response:
        peticiones.append((str(peticion.url), peticion.extensions["timeout"]))
        return httpx.Response(200, json=ocr_respuesta_sint())

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", manejar)
    motor = crear_motor_ocr(Config(_env_file=None, motor_ocr="http", ocr_url="http://sint-otro.invalid:9999"))
    assert motor is not None

    motor.reconocer(ocr.EntradaOcr(b"SINT", 1, b""))

    ((url, tiempos),) = peticiones
    assert url == "http://sint-otro.invalid:9999/ocr"
    assert (tiempos["read"], tiempos["connect"]) == (600, 5)


@pytest.mark.parametrize("maximo", [1, 2])
def test_el_semaforo_no_deja_pasar_mas_que_el_maximo(maximo: int) -> None:
    control = servicio.ControlOcr(maximo)
    dentro, vistos, cerrojo, soltar = [0], [], threading.Lock(), threading.Event()

    def ocupar() -> None:
        with control.turno() as en_paralelo:
            with cerrojo:
                dentro[0] += 1
                vistos.append((dentro[0], en_paralelo))
            soltar.wait(5)
            with cerrojo:
                dentro[0] -= 1

    hilos = [threading.Thread(target=ocupar) for _ in range(4)]
    for hilo in hilos:
        hilo.start()
    hasta = time.monotonic() + 5
    while len(vistos) < maximo and time.monotonic() < hasta:
        time.sleep(0.01)
    time.sleep(0.05)
    assert len(vistos) == maximo
    soltar.set()
    for hilo in hilos:
        hilo.join(5)
    assert max(n for n, _ in vistos) == maximo
    assert max(n for _, n in vistos) == maximo


def test_los_bloques_de_ocr_van_tras_las_marcas_de_agua_y_de_arriba_abajo() -> None:
    respuesta = ocr.PaginaOcr(
        [ocr.BloqueOcr("SINT  abajo\n del todo", Caja(72, 500, 300, 520)), ocr.BloqueOcr(" ", Caja(0, 0, 1, 1))],
        [ocr.TablaOcr("<table><tr><td>SINT celda</td></tr></table>", Caja(72, 100, 300, 200))],
    )
    pdf = pliego_sint(1, marca_agua="SINT-BORRADOR")
    contenedor, empresa, documento_id = _leer(_Motor(respuesta), pdf)
    nativos = _bloques(contenedor, documento_id, empresa)
    assert all(b.texto != "SINT celda" for b in nativos), "una página con texto no pasa por OCR"

    # La marca de agua sobre una página imagen: se parte de la lectura y se le quita el texto.
    lectura = comun.Lectura(
        [comun.Unidad(1, True, [comun.BloqueLeido("SINT marca", TipoBloque.marca_agua, "p. 1", Caja(0, 0, 1, 1))])]
    )
    documento = contenedor.documentos_empresa.obtener(documento_id, owner_id=empresa)
    assert documento is not None
    contenedor.motor_ocr = _Motor(respuesta, version="sint-2")
    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, empresa, tipo_propietario=TipoPropietario.empresa, owner_id=empresa
    )
    leida, _ = servicio.leer_paginas_sin_texto(contenedor, trabajo, documento.huella_sha256, pdf, lectura)

    (unidad,) = leida.unidades
    assert [(b.orden, b.tipo, b.texto) for b in unidad.bloques] == [
        (0, TipoBloque.marca_agua, "SINT marca"),
        (1, TipoBloque.fila_tabla, "SINT celda"),
        (2, TipoBloque.texto, "SINT abajo del todo"),
    ]
    assert unidad.requiere_ocr


def test_una_pagina_sin_palabras_tras_el_ocr_vale_cero_y_queda_marcada() -> None:
    contenedor, empresa, documento_id = _leer(_Motor(), pliego_sint(2, paginas_sin_texto=(2,)))

    lectura = contenedor.bloques.resumen(documento_id, ambito_id=empresa, owner_id=empresa)
    assert lectura is not None
    assert lectura.calidades is not None
    assert lectura.calidades[1] == 0.0
    assert contenedor.ocr.progresos([documento_id], owner_id=empresa)[documento_id].hechas == 1


def test_sin_motor_la_pagina_sin_texto_sigue_sin_calidad() -> None:
    contenedor, empresa, documento_id = _leer(None, pliego_sint(2, paginas_sin_texto=(2,)))

    lectura = contenedor.bloques.resumen(documento_id, ambito_id=empresa, owner_id=empresa)
    assert lectura is not None
    assert lectura.calidades == (1.0, None)


def test_otra_version_del_motor_no_usa_la_cache() -> None:
    contenedor, empresa = _contenedor(None), OwnerId(uuid4())
    documento_id = _cargar(contenedor, ESCANEADO, empresa)
    documento = contenedor.documentos_empresa.obtener(documento_id, owner_id=empresa)
    assert documento is not None
    (trabajo,) = contenedor.trabajos.listar_ambito(
        Ambito.repositorio, empresa, tipo_propietario=TipoPropietario.empresa, owner_id=empresa
    )
    lectura = comun.Lectura([comun.Unidad(n, True, []) for n in (1, 2)])
    primero, segundo = _Motor(_pagina("SINT v1"), "sint-1"), _Motor(_pagina("SINT v2"), "sint-2")

    for motor in (primero, primero, segundo):
        contenedor.motor_ocr = motor
        leida, tiempos = servicio.leer_paginas_sin_texto(
            contenedor, trabajo, documento.huella_sha256, ESCANEADO, lectura
        )

    assert (primero.llamadas, segundo.llamadas) == (2, 2)
    assert leida.unidades[0].bloques[0].texto == "SINT v2"
    assert tiempos is not None
    assert tiempos.paginas == 2


def test_un_reintento_no_repite_las_paginas_hechas_y_reinicia_el_avance() -> None:
    class _FallaEnLaSegunda(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            super().reconocer(entrada)
            if self.llamadas == 2:
                raise RuntimeError("SINT caída")
            return _pagina("SINT texto")

    motor = _FallaEnLaSegunda()
    contenedor, empresa, documento_id = _leer(motor, ESCANEADO)

    assert motor.llamadas == 3  # la 1, la 2 que falla y, en el reintento, solo la 2
    avance = contenedor.ocr.progresos([documento_id], owner_id=empresa)[documento_id]
    assert (avance.hechas, avance.total) == (2, 2)


def test_una_pagina_demasiado_grande_queda_sin_leer_y_marcada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ocr, "PIXELES_MAX", 1000)
    motor = _Motor(_pagina("SINT"))
    contenedor, empresa, documento_id = _leer(motor, ESCANEADO)

    lectura = contenedor.bloques.resumen(documento_id, ambito_id=empresa, owner_id=empresa)
    assert lectura is not None
    assert lectura.calidades == (0.0, 0.0)
    assert motor.llamadas == 0


@pytest.mark.parametrize("tope", ["BLOQUES_MAX", "TEXTO_TOTAL_MAX"])
def test_los_topes_del_documento_valen_tambien_para_el_ocr(tope: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Dos páginas de un bloque de 4 caracteres: 2 bloques y 8 caracteres.
    justo = 2 if tope == "BLOQUES_MAX" else 8
    motor = _Motor(_pagina("SINT"))
    monkeypatch.setattr(comun, tope, justo)
    contenedor, empresa, documento_id = _leer(motor, ESCANEADO)
    assert len(_bloques(contenedor, documento_id, empresa)) == 2

    monkeypatch.setattr(comun, tope, justo - 1)
    contenedor, empresa, documento_id = _leer(motor, ESCANEADO)
    assert _bloques(contenedor, documento_id, empresa) == []
    assert _causa(contenedor, empresa) == "lectura:pdf_ilegible"


@pytest.mark.parametrize(("paginas", "espera_s"), [(2, 0.8), (1, 1.6)], ids=["varias-paginas", "una-pagina-larga"])
def test_un_ocr_mas_largo_que_el_vencimiento_no_pierde_el_latido(paginas: int, espera_s: float) -> None:
    class _Lento(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            super().reconocer(entrada)
            time.sleep(espera_s)
            return _pagina("SINT texto")

    motor = _Lento()
    contenedor = _contenedor(motor)
    empresa = OwnerId(uuid4())
    _cargar(contenedor, pliego_sint(paginas, paginas_sin_texto=range(1, paginas + 1)), empresa)
    # Después de encolar: la ejecución ya guardó sus parámetros. El OCR dura más que el vencimiento (1 s).
    contenedor.umbrales = contenedor.umbrales.model_copy(
        update={"latido_intervalo_s": 0.05, "latido_vencimiento_s": 1, "TRABAJOS_CONCURRENTES": 2}
    )
    parar = threading.Event()
    hilo = threading.Thread(target=worker.ejecutar, args=(contenedor, parar))
    hilo.start()
    try:
        hasta = time.monotonic() + 15
        while time.monotonic() < hasta:
            (trabajo,) = contenedor.trabajos.listar_ambito(
                Ambito.repositorio, empresa, tipo_propietario=TipoPropietario.empresa, owner_id=empresa
            )
            if trabajo.estado is EstadoTrabajo.hecho:
                break
            time.sleep(0.05)
    finally:
        parar.set()
        hilo.join(10)

    assert trabajo.estado is EstadoTrabajo.hecho
    assert (trabajo.intentos, motor.llamadas) == (1, paginas)


def test_el_avance_de_una_licitacion_y_los_tiempos_de_la_lectura() -> None:
    contenedor = _contenedor(ocr.MotorOcrDeterminista())
    licitacion_id = _licitacion(contenedor)
    adjuntar(
        contenedor, licitacion_id, [ArchivoSubido("SINT-a.pdf", io.BytesIO(ESCANEADO))], owner_id=OWNER_ADMINISTRACION
    )
    worker.drenar(contenedor)

    (listado,) = listar_documentos(contenedor, licitacion_id, owner_id=OWNER_ADMINISTRACION)
    assert listado.paginas_ocr is not None
    assert (listado.paginas_ocr.hechas, listado.paginas_ocr.total) == (2, 2)
    (tiempos,) = contenedor.bloques.tiempos_ocr(
        [listado.documento.id], ambito_id=licitacion_id, owner_id=OWNER_ADMINISTRACION
    )
    assert (tiempos.paginas, tiempos.paralelo) == (2, 1)
    assert (
        contenedor.bloques.tiempos_ocr([listado.documento.id], ambito_id=licitacion_id, owner_id=OwnerId(uuid4())) == []
    )
    assert contenedor.ocr.progresos([listado.documento.id], owner_id=OwnerId(uuid4())) == {}
    assert (
        contenedor.trabajos.listar_ambito(
            Ambito.licitacion,
            licitacion_id,
            tipo_propietario=TipoPropietario.administracion,
            owner_id=OWNER_ADMINISTRACION,
        )[0].etapa
        is Etapa.lectura
    )


def test_el_motor_recibe_la_imagen_de_la_pagina_pedida() -> None:
    class _Anota(_Motor):
        vistas: ClassVar[list[tuple[int, tuple[int, int]]]] = []

        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            self.vistas.append((entrada.numero_pagina, Image.open(io.BytesIO(entrada.imagen_png)).size))
            return _pagina("SINT")

    salida = io.BytesIO()
    lienzo = Canvas(salida, invariant=1)
    for medidas in [(144, 288), (288, 72)]:
        lienzo.setPageSize(medidas)
        lienzo.showPage()
    lienzo.save()
    motor = _Anota()

    _leer(motor, salida.getvalue())

    assert motor.vistas == [(1, (600, 1200)), (2, (1200, 300))]


def test_una_tabla_sin_filas_conserva_su_texto() -> None:
    respuesta = ocr.PaginaOcr(
        [], [ocr.TablaOcr("| SINT a | SINT b |", Caja(72, 100, 300, 200)), ocr.TablaOcr("", Caja(0, 0, 1, 1))]
    )
    contenedor, empresa, documento_id = _leer(_Motor(respuesta), pliego_sint(1, paginas_sin_texto=(1,)))

    assert [(b.tipo, b.texto) for b in _bloques(contenedor, documento_id, empresa)] == [
        (TipoBloque.texto, "| SINT a | SINT b |")
    ]


@pytest.mark.parametrize("con_orden", [True, False])
def test_dos_columnas_conservan_el_orden_de_lectura_del_motor(con_orden: bool) -> None:
    def orden(n: int) -> int | None:
        return n if con_orden else None

    respuesta = ocr.PaginaOcr(
        [
            ocr.BloqueOcr("SINT izquierda arriba", Caja(72, 100, 290, 110), orden(0)),
            ocr.BloqueOcr("SINT izquierda abajo", Caja(72, 300, 290, 310), orden(1)),
            ocr.BloqueOcr("SINT derecha arriba", Caja(320, 100, 540, 110), orden(3)),
        ],
        [ocr.TablaOcr("<table><tr><td>SINT tabla</td></tr></table>", Caja(72, 400, 290, 500), orden(2))],
    )
    contenedor, empresa, documento_id = _leer(_Motor(respuesta), pliego_sint(1, paginas_sin_texto=(1,)))

    textos = [b.texto.removeprefix("SINT ") for b in _bloques(contenedor, documento_id, empresa)]
    if con_orden:
        assert textos == ["izquierda arriba", "izquierda abajo", "tabla", "derecha arriba"]
    else:
        assert textos == ["izquierda arriba", "derecha arriba", "izquierda abajo", "tabla"]


def test_una_pagina_que_pdfium_no_abre_no_deja_ilegible_el_documento(monkeypatch: pytest.MonkeyPatch) -> None:
    original = pypdfium2.PdfDocument.get_page

    def get_page(pdf: Any, indice: int) -> Any:
        if indice == 0:
            raise pypdfium2.PdfiumError("SINT")
        return original(pdf, indice)

    monkeypatch.setattr(pypdfium2.PdfDocument, "get_page", get_page)

    contenedor, empresa, documento_id = _leer(_Motor(_pagina("SINT")), ESCANEADO)

    lectura = contenedor.bloques.resumen(documento_id, ambito_id=empresa, owner_id=empresa)
    assert lectura is not None
    assert lectura.calidades == (0.0, 1.0)
    assert _causa(contenedor, empresa) is None


@pytest.mark.parametrize("maximo", [1, 2])
def test_dos_documentos_en_dos_hilos_respetan_el_semaforo_del_ocr(maximo: int) -> None:
    cerrojo = threading.Lock()
    juntos = threading.Barrier(maximo)
    dentro, vistos = [0], []

    class _Mide(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            with cerrojo:
                dentro[0] += 1
                vistos.append(dentro[0])
            juntos.wait(10)  # con máximo 2, los dos documentos tienen que coincidir dentro
            time.sleep(0.2)
            with cerrojo:
                dentro[0] -= 1
            return _pagina("SINT")

    umbrales = cargar_umbrales().model_copy(update={"OCR_CONCURRENCIA_MAX": maximo})
    contenedor = _contenedor(_Mide(), umbrales=umbrales)
    for n in (1, 2):
        pdf = pliego_sint(1, f"SINT {n}", paginas_sin_texto=(1,), texto_ocr={1: f"SINT {n}"})
        _cargar(contenedor, pdf, OwnerId(uuid4()))

    hilos = [threading.Thread(target=worker.procesar_siguiente, args=(contenedor,)) for _ in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(20)

    assert len(vistos) == 2
    assert max(vistos) == maximo


def _con_tablas(*htmls: str) -> ocr.PaginaOcr:
    return ocr.PaginaOcr([], [ocr.TablaOcr(h, Caja(72, 400 + 10 * i, 540, 600), i) for i, h in enumerate(htmls)])


TABLA_HTML = "<table><tr><th>Indicador</th><th>Minimo</th></tr><tr><td>liquidez</td><td>1,50</td></tr></table>"


def test_una_tabla_del_motor_sale_normalizada_con_sus_pares() -> None:
    contenedor, empresa, documento_id = _leer(_Motor(_con_tablas(TABLA_HTML)), pliego_sint(1, paginas_sin_texto=(1,)))

    bloques = _bloques(contenedor, documento_id, empresa)

    assert [(b.tipo, b.localizador, b.texto_extraccion) for b in bloques] == [
        ("encabezado", "p. 1, tabla 1, encabezado", None),
        ("fila_tabla", "p. 1, tabla 1, fila 1", "Indicador: liquidez | Minimo: 1,50"),
    ]


def test_una_pagina_en_cache_se_normaliza_al_volver_a_leerla() -> None:
    motor = _Motor(_con_tablas(TABLA_HTML))
    contenedor, empresa = _contenedor(motor), OwnerId(uuid4())
    contenido = pliego_sint(1, paginas_sin_texto=(1,))
    huella = hashlib.sha256(contenido).hexdigest()
    contenedor.ocr.guardar_cache(huella, motor.version, 1, ocr.pagina_a_json(motor.respuesta), owner_id=empresa)
    documento_id = _cargar(contenedor, contenido, empresa)
    worker.drenar(contenedor)

    bloques = _bloques(contenedor, documento_id, empresa)

    assert motor.llamadas == 0
    assert bloques[-1].texto_extraccion == "Indicador: liquidez | Minimo: 1,50"


def test_solo_la_primera_tabla_de_la_pagina_siguiente_hereda_el_encabezado() -> None:
    suelta = "<table><tr><td>{}</td><td>2,00</td></tr></table>"

    class _PorPagina(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            if entrada.numero_pagina == 1:
                return _con_tablas(TABLA_HTML)
            if entrada.numero_pagina == 2:
                return _con_tablas(suelta.format("cobertura"), suelta.format("capital"))
            return _con_tablas(suelta.format("deuda"))

    contenedor, empresa, documento_id = _leer(_PorPagina(), pliego_sint(3, paginas_sin_texto=(1, 2, 3)))

    filas = [b for b in _bloques(contenedor, documento_id, empresa) if b.tipo == TipoBloque.fila_tabla]

    assert [b.texto_extraccion for b in filas] == [
        "Indicador: liquidez | Minimo: 1,50",
        "Indicador: cobertura | Minimo: 2,00",
        None,
        None,  # la última tabla de la página 2 no tiene encabezado que pasar
    ]


def test_la_primera_tabla_por_ocr_hereda_el_encabezado_de_una_pagina_con_texto() -> None:
    motor = _Motor(_con_tablas("<table><tr><td>cobertura</td><td>2,00</td></tr></table>"))
    nativa = pliego_sint(2, tabla=[["Indicador", "Minimo"], ["liquidez", "1,50"]], paginas_sin_texto=(2,))
    contenedor, empresa, documento_id = _leer(motor, nativa)

    ultima = _bloques(contenedor, documento_id, empresa)[-1]

    assert (ultima.pagina, ultima.texto_extraccion) == (2, "Indicador: cobertura | Minimo: 2,00")


def test_una_tabla_sin_estructura_marca_la_calidad_de_la_pagina() -> None:
    html = "<table><tr><td>SINT</td><td>uno</td><td>dos</td><td>tres</td></tr><tr><td>SINT</td></tr></table>"
    contenedor, empresa, documento_id = _leer(_Motor(_con_tablas(html)), pliego_sint(1, paginas_sin_texto=(1,)))

    lectura = contenedor.bloques.resumen(documento_id, ambito_id=empresa, owner_id=empresa)

    assert lectura is not None
    assert lectura.calidades == (0.5,)
    assert [b.tipo for b in _bloques(contenedor, documento_id, empresa)] == [TipoBloque.texto, TipoBloque.texto]


SIN_ESTRUCTURA_HTML = "<table><tr><td>SINT</td><td>uno</td><td>dos</td><td>tres</td></tr><tr><td>SINT</td></tr></table>"


@pytest.mark.parametrize("primera", [TABLA_HTML, SIN_ESTRUCTURA_HTML], ids=["con-estructura", "sin-estructura"])
def test_la_segunda_tabla_se_localiza_como_tabla_2(primera: str) -> None:
    motor = _Motor(_con_tablas(primera, TABLA_HTML))
    contenedor, empresa, documento_id = _leer(motor, pliego_sint(1, paginas_sin_texto=(1,)))

    localizadores = [b.localizador for b in _bloques(contenedor, documento_id, empresa)]

    assert localizadores[-2:] == ["p. 1, tabla 2, encabezado", "p. 1, tabla 2, fila 1"]


def test_tras_una_tabla_sin_estructura_la_segunda_no_hereda_el_encabezado_anterior() -> None:
    suelta = "<table><tr><td>cobertura</td><td>2,00</td></tr></table>"

    class _PorPagina(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            return _con_tablas(TABLA_HTML) if entrada.numero_pagina == 1 else _con_tablas(SIN_ESTRUCTURA_HTML, suelta)

    contenedor, empresa, documento_id = _leer(_PorPagina(), pliego_sint(2, paginas_sin_texto=(1, 2)))

    ultima = _bloques(contenedor, documento_id, empresa)[-1]

    assert (ultima.localizador, ultima.texto_extraccion) == ("p. 2, tabla 2, fila 1", None)


@pytest.mark.parametrize("vacia", ["<table><tr><td></td><td></td></tr></table>"])
def test_un_recuadro_vacio_del_ocr_no_consume_el_encabezado_que_se_hereda(vacia: str) -> None:
    class _PorPagina(_Motor):
        def reconocer(self, entrada: ocr.EntradaOcr) -> ocr.PaginaOcr:
            if entrada.numero_pagina == 1:
                return _con_tablas(TABLA_HTML)
            return _con_tablas(vacia, "<table><tr><td>cobertura</td><td>2,00</td></tr></table>")

    contenedor, empresa, documento_id = _leer(_PorPagina(), pliego_sint(2, paginas_sin_texto=(1, 2)))

    ultima = _bloques(contenedor, documento_id, empresa)[-1]

    assert ultima.texto_extraccion == "Indicador: cobertura | Minimo: 2,00"


def test_una_tabla_con_otra_dentro_no_pierde_texto() -> None:
    html = "<table><tr><td>fuera<table><tr><td>dentro</td></tr></table></td><td>al lado</td></tr></table>"
    contenedor, empresa, documento_id = _leer(_Motor(_con_tablas(html)), pliego_sint(1, paginas_sin_texto=(1,)))

    (bloque,) = _bloques(contenedor, documento_id, empresa)

    assert (bloque.tipo, bloque.texto) == (TipoBloque.texto, "fuera dentro al lado")


@pytest.mark.parametrize("nativas", [False, True], ids=["pares-de-ocr", "pares-de-texto-nativo"])
def test_los_pares_cuentan_en_el_tope_de_texto(nativas: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    if nativas:
        motor = _Motor(_pagina("SINT"))
        contenido = pliego_sint(2, tabla=[["Indicador", "Minimo"], ["liquidez", "1,50"]], paginas_sin_texto=(2,))
    else:
        motor = _Motor(_con_tablas(TABLA_HTML))
        contenido = pliego_sint(1, paginas_sin_texto=(1,))
    contenedor, empresa, documento_id = _leer(motor, contenido)
    bloques = _bloques(contenedor, documento_id, empresa)
    justo = sum(len(b.texto) + len(b.texto_extraccion or "") for b in bloques)
    assert any(b.texto_extraccion for b in bloques)

    monkeypatch.setattr(comun, "TEXTO_TOTAL_MAX", justo)
    contenedor, empresa, documento_id = _leer(motor, contenido)
    assert len(_bloques(contenedor, documento_id, empresa)) == len(bloques)

    monkeypatch.setattr(comun, "TEXTO_TOTAL_MAX", justo - 1)
    contenedor, empresa, documento_id = _leer(motor, contenido)
    assert _causa(contenedor, empresa) == "lectura:pdf_ilegible"
