"""Aceptación de los fondos invisibles y el texto superpuesto (EBI-159, change `fondos-y-texto-superpuesto`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta el PDF por la
API, se corre la cola y se consultan los bloques y los requisitos. El modelo es un `ClienteSimulado`; no hay grabaciones.

La fábrica `tests.fabricas.pdf.texto_con_fondo_sint(variante)` la escribe el dev. Cada PDF tiene una página carta, texto
a 10 pt (encabezados de tabla en Helvetica-Bold, el resto en Helvetica) y esto, medido en puntos desde abajo a la
izquierda. «Relleno» es un rectángulo con relleno y sin trazo; «bordes finos», una rejilla de rellenos negros de 0,5 pt.
Las tablas empiezan en x = 72 e y = 700, salvo donde se diga; en las de bordes finos el renglón `k` de una celda tiene su
línea de base 15 + 14k puntos bajo el borde superior de la fila, y su relleno, si lleva, mide 14 pt y empieza 4 pt bajo
la línea de base.

- `parrafo`: los renglones de `PARRAFO`, en x = 72 y líneas de base 700 - 14i. Detrás de cada renglón, dos rellenos
  blancos contiguos de 234 x 14 (desde x = 72 y x = 306), que cortan el texto de los renglones largos.
- `celda_de_varios_renglones`: bordes finos, columnas 60, 300 y 108, filas 24, 52 y 24. La celda central de la segunda
  fila tiene los tres renglones de `RENGLONES`, con un relleno blanco cada uno desde 0,5 pt dentro de la celda (299 pt).
- `fondo_gris_por_renglon`: bordes finos, columnas 150, 168 y 150, filas 24, 38 y 38 (`FILAS_GRISES`, una tupla por
  renglón). En las filas de datos, un relleno por renglón en la primera columna (gris 0.85) y en la última (gris 0.75),
  5,5 pt dentro de la celda por cada lado (139 pt).
- `celdas_de_color`: sin líneas, celdas contiguas de 150 x 24, cada una un relleno de su tamaño: el encabezado en RGB
  (0.6, 0.75, 0.9) y los datos en gris 0.85. Filas `CARGOS`; texto a 6 pt del borde izquierdo y 8 del inferior.
- `lineas_de_relleno`: bordes finos, tres columnas de 150, filas de 24 (`EQUIPOS`).
- `filas_alternas`: sin líneas, celdas contiguas de 200 x 24, filas `ALTERNAS`: gris 0.75 el encabezado y, debajo,
  blanco, gris 0.85 y blanco. Texto como en `celdas_de_color`.
- `recuadro`: arriba, tres filas de 24 desde y = 700, cada una con dos rectángulos con trazo (negro, 1 pt, sin relleno):
  uno vacío de 20 de ancho (desde x = 72) y otro de 448 (desde x = 92) con un renglón de `AVISO` en x = 98. Debajo, desde
  y = 560, una tabla de bordes finos, dos columnas de 234, filas de 24 (`DOCUMENTOS`). Nada más en la página.
- `numero_encima`: `CARTA` en x = 72, y = 730, y encima, dibujado después y en la misma línea de base, «14» en
  Helvetica-Bold que empieza donde la «i» de «firmar». Tabla de bordes finos, columnas 318 y 150, filas de 24
  (`REQUISITOS`); en la primera fila de datos, después de la celda, «27» en Helvetica-Bold en la línea de base de su
  texto, que empieza donde la primera «e» de «seriedad».
"""

import importlib
from enum import Enum
from typing import Any

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"

PARRAFO = [
    "SINT Condiciones generales del proceso",
    "SINT El proponente debe presentar la oferta completa y firmada por su representante",
    "SINT legal dentro del plazo previsto en el cronograma del proceso, junto con todos",
    "SINT los anexos que la entidad publica para este proceso de seleccion abreviada.",
]
RENGLONES = [
    "SINT El proponente debe constituir la garantia",
    "SINT de seriedad de la oferta por el diez",
    "SINT por ciento del presupuesto oficial.",
]
ENCABEZADO_RENGLONES = ["SINT Item", "SINT Requisito", "SINT Soporte"]
FILAS_RENGLONES = [
    ["1", " ".join(RENGLONES), "SINT poliza"],
    ["2", "SINT registro mercantil", "SINT certificado"],
]
ENCABEZADO_GRIS = ["SINT Rotulo", "SINT Exigencia", "SINT Soporte"]
FILAS_GRISES = [
    [("SINT capacidad", "SINT financiera"), ("SINT liquidez de 1,50",), ("SINT balance", "SINT auditado")],
    [("SINT capacidad", "SINT juridica"), ("SINT vigencia de 2 anios",), ("SINT certificado", "SINT vigente")],
]
CARGOS = [["SINT Cargo", "SINT Cantidad", "SINT Anios"], ["SINT director", "1", "5"], ["SINT analista", "2", "3"]]
EQUIPOS = [["SINT Equipo", "SINT Cantidad", "SINT Meses"], ["SINT servidor", "2", "12"], ["SINT portatil", "4", "6"]]
ALTERNAS = [
    ["SINT Indicador", "SINT Minimo"],
    ["SINT liquidez", "1,50"],
    ["SINT endeudamiento", "0,70"],
    ["SINT cobertura", "2,00"],
]
AVISO = [
    "SINT Aviso importante para los interesados",
    "SINT las ofertas se reciben solo por la plataforma",
    "SINT no se admiten propuestas entregadas en papel",
]
DOCUMENTOS = [["SINT Documento", "SINT Folios"], ["SINT acta", "3"], ["SINT poliza", "8"]]
CARTA = "SINT El proponente debe firmar la carta de presentacion"
REQUISITO = "SINT garantia de seriedad de la oferta"
REQUISITOS = [
    ["SINT Requisito", "SINT Soporte"],
    [REQUISITO, "SINT poliza"],
    ["SINT registro mercantil vigente", "SINT certificado"],
]


# --- Montaje ------------------------------------------------------------------------------------------------------


def _pdf(variante: str) -> bytes:
    fabrica = importlib.import_module("tests.fabricas.pdf")
    assert hasattr(fabrica, "texto_con_fondo_sint"), (
        "`tests.fabricas.pdf` debe tener `texto_con_fondo_sint` (fondos-y-texto-superpuesto)"
    )
    tipo = getattr(fabrica, "VarianteFondo", None)
    valor = tipo[variante] if isinstance(tipo, type) and issubclass(tipo, Enum) else variante
    contenido: bytes = fabrica.texto_con_fondo_sint(valor)
    return contenido


class _Lectura:
    """Un documento ya procesado: sus bloques en orden de lectura y los requisitos extraídos."""

    def __init__(self, variante: str, respuestas: list[dict[str, Any]] | None = None) -> None:
        """Adjunta el PDF y corre la cola. Con `respuestas`, también la extracción con un `ClienteSimulado`."""
        from fastapi.testclient import TestClient

        pdf = _pdf(variante)
        modelo = importlib.import_module("secopilot.ia.modelo")
        cliente_modelo = modelo.ClienteValidado(
            modelo.ClienteSimulado(list(respuestas or [])),
            concurrencia_max=1,
            precios=RAIZ / "prompts" / "precios.yaml",
        )
        etapas = {"lectura"} if respuestas is None else {"lectura", "extraccion"}
        contenedor = importlib.import_module("secopilot.servicios.contenedor").Contenedor.en_memoria(
            etapas=etapas,
            cliente_modelo=cliente_modelo,
            motor_ocr=importlib.import_module("secopilot.lectores.ocr").MotorOcrDeterminista(),
        )
        contenedor.crear_cuenta("admin", CLAVE_ADMIN, "administracion")
        app = importlib.import_module("secopilot.api.app").crear_app(contenedor)
        cliente = TestClient(app, headers=dict(CABECERA_CSRF))
        assert cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": CLAVE_ADMIN}).status_code == 200
        consulta = cliente.get("/api/v1/secop/procesos", params={"codigo": CODIGO_DEMO})
        assert consulta.status_code == 200
        creada = cliente.post(
            RUTA_LICITACIONES, json={"codigo": CODIGO_DEMO, "url_proceso": consulta.json()["fichas"][0]["url"]}
        )
        assert creada.status_code == 201
        licitacion_id = str(creada.json()["id"])
        ruta = f"{RUTA_LICITACIONES}/{licitacion_id}/documentos"
        subida = cliente.post(ruta, files=[("archivos", ("SINT-fondos.pdf", pdf, "application/octet-stream"))])
        assert subida.status_code == 201
        (guardado,) = subida.json()["guardados"]
        importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
        listado = cliente.get(ruta)
        assert listado.status_code == 200
        (self.documento,) = listado.json()["elementos"]
        assert self.documento["estado"] == "procesado", f"quedó {self.documento['estado']}"
        respuesta = cliente.get(f"{ruta}/{guardado['id']}/bloques", params={"limite": 200})
        assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
        self.bloques: list[dict[str, Any]] = sorted(respuesta.json()["elementos"], key=lambda b: b["orden"])
        requisitos = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
        assert requisitos.status_code == 200
        self.requisitos: list[dict[str, Any]] = requisitos.json()["elementos"]


def _texto(linea: str) -> tuple[str, str, str]:
    return ("texto", "p. 1", linea)


def _comprobar_texto(bloques: list[dict[str, Any]], lineas: list[str]) -> None:
    """Exactamente un bloque `texto` por línea, con el localizador de la página."""
    assert [(b["tipo"], b["localizador"], b["texto"]) for b in bloques] == [_texto(linea) for linea in lineas]
    assert [b["texto_extraccion"] for b in bloques] == [None] * len(lineas)


def _comprobar_tabla(bloques: list[dict[str, Any]], encabezados: list[str], filas: list[list[str]]) -> None:
    """Exactamente la tabla 1 de la página: su encabezado y un bloque por fila, sin columnas de más."""
    assert [(b["tipo"], b["localizador"]) for b in bloques] == [
        ("encabezado", "p. 1, tabla 1, encabezado"),
        *[("fila_tabla", f"p. 1, tabla 1, fila {n}") for n in range(1, len(filas) + 1)],
    ], [b["texto"] for b in bloques]
    encabezado, *resto = bloques
    assert [c.strip() for c in encabezado["texto"].split("|")] == encabezados
    assert [b["texto"] for b in resto] == [" | ".join(fila) for fila in filas]
    assert [b["texto_extraccion"] for b in resto] == [
        " | ".join(f"{e}: {c}" for e, c in zip(encabezados, fila, strict=True)) for fila in filas
    ]


# --- Escenarios ---------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:parrafo-con-fondo-invisible")
def test_parrafo_con_fondo_invisible() -> None:
    lectura = _Lectura("parrafo")

    _comprobar_texto(lectura.bloques, PARRAFO)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:celda-de-varios-renglones-con-fondo-invisible")
def test_celda_de_varios_renglones_con_fondo_invisible() -> None:
    lectura = _Lectura("celda_de_varios_renglones")

    _comprobar_tabla(lectura.bloques, ENCABEZADO_RENGLONES, FILAS_RENGLONES)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:tabla-con-bordes-y-fondos-de-color-por-renglon")
def test_tabla_con_bordes_y_fondos_de_color_por_renglon() -> None:
    lectura = _Lectura("fondo_gris_por_renglon")

    filas = [[" ".join(celda) for celda in fila] for fila in FILAS_GRISES]
    _comprobar_tabla(lectura.bloques, ENCABEZADO_GRIS, filas)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:tabla-dibujada-con-rellenos")
@pytest.mark.parametrize(("variante", "tabla"), [("celdas_de_color", CARGOS), ("lineas_de_relleno", EQUIPOS)])
def test_tabla_dibujada_con_rellenos(variante: str, tabla: list[list[str]]) -> None:
    lectura = _Lectura(variante)

    _comprobar_tabla(lectura.bloques, tabla[0], tabla[1:])


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:filas-alternas-sin-lineas")
def test_filas_alternas_sin_lineas() -> None:
    lectura = _Lectura("filas_alternas")

    _comprobar_tabla(lectura.bloques, ALTERNAS[0], ALTERNAS[1:])


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("fondos-y-texto-superpuesto:recuadro-de-texto")
def test_recuadro_de_texto() -> None:
    lectura = _Lectura("recuadro")

    _comprobar_texto(lectura.bloques[: len(AVISO)], AVISO)
    # La tabla de control va después del recuadro y es la tabla 1 de la página.
    _comprobar_tabla(lectura.bloques[len(AVISO) :], DOCUMENTOS[0], DOCUMENTOS[1:])


@pytest.mark.fr("FR-05")
@pytest.mark.fr("FR-07")
@pytest.mark.scenario("fondos-y-texto-superpuesto:numero-de-fila-encima-de-una-celda")
def test_numero_de_fila_encima_de_una_celda() -> None:
    propuesta = {"texto_literal": REQUISITO, "pagina": 1, "tipo": "habilitante", "categoria": "documental"}
    lectura = _Lectura("numero_encima", [{"requisitos": [propuesta]}])

    # Fuera de las tablas y dentro de una celda: el texto entero y, separado por un espacio, el número entero.
    _comprobar_texto(lectura.bloques[:1], [f"{CARTA} 14"])
    filas = [[f"{REQUISITO} 27", "SINT poliza"], REQUISITOS[2]]
    _comprobar_tabla(lectura.bloques[1:], REQUISITOS[0], filas)
    # Con los caracteres sin intercalar, la cita del requisito se verifica contra la fila.
    assert [(r["texto_literal"], r["localizador"]) for r in lectura.requisitos] == [
        (REQUISITO, "p. 1, tabla 1, fila 1")
    ]
    assert lectura.documento["requisitos_descartados"] == 0
