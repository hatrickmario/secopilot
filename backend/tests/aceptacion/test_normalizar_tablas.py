"""Aceptación de la normalización de tablas (EBI-135, change `normalizar-tablas`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta el PDF por la
API, se corre la cola con un `Contenedor.en_memoria(...)` y se consultan los documentos, los bloques, los requisitos y
las peticiones que recibe un `ClienteSimulado`. No usa grabaciones.

Las fábricas nuevas de `tests.fabricas.pdf` las escribe el dev y se importan dentro de las pruebas. `tabla_sint` recibe el
nombre de la variante (texto o miembro de `VarianteTabla`). Las tablas van con bordes, cada celda en una sola línea que
cabe en su celda, y cada PDF tiene una sola tabla (`fila 1` y `tabla 1`). Fuera de la tabla puede haber texto, sin las
palabras de las celdas. Los encabezados pueden ir en negrita salvo donde se diga; los datos, nunca. Contenido de cada
variante, fila a fila (`|` separa columnas, `""` es una celda vacía):

- `encabezado_arriba` (1 página):
  SINT Indicador | SINT Formula | SINT Minimo
  SINT liquidez | SINT activo sobre pasivo | 1,50
  SINT endeudamiento | SINT pasivo sobre activo | 0,70
  SINT cobertura | SINT utilidad sobre intereses | 2,00
- `columnas_vacias` (la columna 2 está vacía en todas las filas; el encabezado va en Helvetica-Bold y no hay números,
  así que solo la negrita lo distingue):
  SINT Documento | "" | SINT Responsable
  SINT acta | "" | SINT gerente
  SINT poliza | "" | SINT contador
- `encabezado_partido` (dos filas de encabezado):
  SINT Nombre | SINT Valor | SINT Puntaje
  SINT del indicador | SINT minimo | SINT maximo
  SINT liquidez | 1,50 | 10
  SINT endeudamiento | 0,70 | 20
- `encabezado_abajo`:
  SINT liquidez | 1,50
  SINT endeudamiento | 0,70
  SINT Indicador | SINT Minimo
- `encabezado_izquierda` (la primera y la última fila llevan números, para que no parezcan encabezado):
  SINT Minimo | 1,50 | 0,70
  SINT Indicador | SINT liquidez | SINT endeudamiento
  SINT Puntaje | 10 | 20
- `encabezado_derecha`: la anterior con la columna de encabezados al final:
  1,50 | 0,70 | SINT Minimo
  SINT liquidez | SINT endeudamiento | SINT Indicador
  10 | 20 | SINT Puntaje
- `continuacion` (2 páginas, una tabla en cada una; la de la página 2 no tiene encabezado y, con números en la primera
  y la última columna, no se puede tomar una columna por encabezado):
  página 1: SINT Item | SINT Indicador | SINT Minimo
            1 | SINT liquidez | 1,50
            2 | SINT endeudamiento | 0,70
  página 2: 3 | SINT cobertura | 2,00
            4 | SINT capital | 3,00
- `numero_de_fila` (columnas: número, requisito y soporte; la línea vertical entre el número y el requisito solo se
  dibuja en la fila de encabezado, no en las filas de datos; la columna del número mide 50 pt o más):
  SINT N | SINT Requisito | SINT Soporte
  1 | SINT garantia de seriedad | SINT poliza
  2 | SINT registro mercantil | SINT certificado
- `girada_sin_rotate` (1 página sin `/Rotate`; la tabla de `encabezado_arriba` y todo el texto de fuera, al menos una
  línea, girados 90 grados).
- `celdas_verticales` (tabla derecha con al menos una línea derecha fuera; el texto de cada celda, girado 90 grados;
  sin negrita, sin números):
  SINT riesgo | SINT causa | SINT efecto
  SINT demora | SINT lluvia | SINT sobrecosto
  SINT paro | SINT huelga | SINT retraso

`TABLA_INDICADORES_HTML`: un `<tr>` de 8 `<th>` y 3 `<tr>` de 8 `<td>` (`ENCABEZADO_OCR` y `FILAS_OCR`).
`TABLA_SIN_ESTRUCTURA_HTML`: cuatro `<tr>` de `<td>`, sin `colspan` ni `rowspan`, con 4, 4, 1 y 7 celdas
(`FILAS_SIN_ESTRUCTURA`).

La fila de encabezado es un bloque `encabezado`; como el design no fija el separador de su texto, solo se exige que
contenga cada encabezado.
"""

import importlib
from enum import Enum
from io import BytesIO
from typing import Any

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"
VACIA: dict[str, Any] = {"requisitos": []}

ENCABEZADOS = ["SINT Indicador", "SINT Formula", "SINT Minimo"]
INDICADORES = [
    ["SINT liquidez", "SINT activo sobre pasivo", "1,50"],
    ["SINT endeudamiento", "SINT pasivo sobre activo", "0,70"],
    ["SINT cobertura", "SINT utilidad sobre intereses", "2,00"],
]
VERTICALES = [
    ["SINT riesgo", "SINT causa", "SINT efecto"],
    ["SINT demora", "SINT lluvia", "SINT sobrecosto"],
    ["SINT paro", "SINT huelga", "SINT retraso"],
]
ENCABEZADO_OCR = [
    "SINT Proceso",
    "SINT Indicador",
    "SINT Formula",
    "SINT Minimo",
    "SINT Maximo",
    "SINT Unidad",
    "SINT Puntaje",
    "SINT Observacion",
]
FILAS_OCR = [
    ["SINT-MC-032", "SINT liquidez", "SINT activo sobre pasivo", "1,50", "3,00", "SINT veces", "10", "SINT cumple"],
    ["SINT-MC-033", "SINT endeudamiento", "SINT pasivo sobre activo", "0,10", "0,70", "SINT pct", "20", "SINT revisar"],
    ["SINT-MC-034", "SINT cobertura", "SINT utilidad neta", "2,00", "5,00", "SINT veces", "30", "SINT pendiente"],
]
FILAS_SIN_ESTRUCTURA = [
    ["SINT-a1", "SINT-a2", "SINT-a3", "SINT-a4"],
    ["SINT-b1", "SINT-b2", "SINT-b3", "SINT-b4"],
    ["SINT-c1"],
    ["SINT-d1", "SINT-d2", "SINT-d3", "SINT-d4", "SINT-d5", "SINT-d6", "SINT-d7"],
]
ENCABEZADOS_CONTINUACION = ["SINT Item", "SINT Indicador", "SINT Minimo"]
TEXTO_ESCANEADO = "SINT pagina escaneada con los indicadores"


def _unidas(celdas: list[str]) -> str:
    return " | ".join(celdas)


def _pares(encabezados: list[str], celdas: list[str]) -> str:
    return " | ".join(f"{e}: {c}" for e, c in zip(encabezados, celdas, strict=True))


# --- Fábricas -----------------------------------------------------------------------------------------------------


def _fabrica() -> Any:
    return importlib.import_module("tests.fabricas.pdf")


def _tabla(variante: str) -> bytes:
    fabrica = _fabrica()
    assert hasattr(fabrica, "tabla_sint"), "`tests.fabricas.pdf` debe tener `tabla_sint` (normalizar-tablas)"
    tipo = getattr(fabrica, "VarianteTabla", None)
    valor = tipo[variante] if isinstance(tipo, type) and issubclass(tipo, Enum) else variante
    contenido: bytes = fabrica.tabla_sint(valor)
    return contenido


def _html(nombre: str) -> str:
    fabrica = _fabrica()
    assert hasattr(fabrica, nombre), f"`tests.fabricas.pdf` debe tener `{nombre}` (normalizar-tablas)"
    return str(getattr(fabrica, nombre))


def _escaneado(*tablas: str) -> bytes:
    """Un PDF de páginas imagen: cada una con `TEXTO_ESCANEADO` y su tabla en HTML."""
    paginas = range(1, len(tablas) + 1)
    contenido: bytes = _fabrica().pliego_sint(
        len(tablas),
        paginas_sin_texto=list(paginas),
        texto_ocr=dict.fromkeys(paginas, TEXTO_ESCANEADO),
        tablas_ocr=dict(zip(paginas, tablas, strict=True)),
    )
    return contenido


def _rejilla(lienzo: Any, arriba: float, filas: int, columnas: int, ancho: float, alto: float) -> None:
    for i in range(filas + 1):
        lienzo.line(72, arriba - alto * i, 72 + ancho * columnas, arriba - alto * i)
    for j in range(columnas + 1):
        lienzo.line(72 + ancho * j, arriba, 72 + ancho * j, arriba - alto * filas)


def _dos_tablas_en_una_pagina() -> bytes:
    """Dos tablas con encabezado y una fila, una bajo otra, con una línea de texto entre ellas."""
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    lienzo.setFont("Helvetica", 10)
    for arriba, filas in (
        (700.0, [["SINT Indicador", "SINT Minimo"], ["SINT liquidez", "1,50"]]),
        (560.0, [["SINT Cargo", "SINT Cantidad"], ["SINT director", "2"]]),
    ):
        _rejilla(lienzo, arriba, 2, 2, 150, 24)
        for i, fila in enumerate(filas):
            for j, texto in enumerate(fila):
                lienzo.drawString(78 + 150 * j, arriba - 24 * i - 16, texto)
    lienzo.drawString(72, 610, "SINT texto entre las dos tablas")
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


def _celdas_verticales_sin_texto_fuera() -> bytes:
    """La tabla de `VERTICALES` con el texto de las celdas a 90 grados y nada más en la página."""
    salida = BytesIO()
    lienzo = Canvas(salida, pagesize=LETTER, invariant=1, pageCompression=0)
    _rejilla(lienzo, 680, 3, 3, 60, 130)
    for i, fila in enumerate(VERTICALES):
        for j, texto in enumerate(fila):
            lienzo.saveState()
            lienzo.translate(72 + 60 * j + 34, 680 - 130 * (i + 1) + 10)
            lienzo.rotate(90)
            lienzo.setFont("Helvetica", 10)
            lienzo.drawString(0, 0, texto)
            lienzo.restoreState()
    lienzo.showPage()
    lienzo.save()
    return salida.getvalue()


# --- Montaje ------------------------------------------------------------------------------------------------------


class _Lectura:
    """Un documento ya procesado, con lo que devuelve la API y lo que recibió el modelo."""

    def __init__(self, cliente: Any, licitacion_id: str, documento_id: str, enviados: list[str]) -> None:
        ruta = f"{RUTA_LICITACIONES}/{licitacion_id}/documentos"
        listado = cliente.get(ruta)
        assert listado.status_code == 200
        (self.documento,) = [d for d in listado.json()["elementos"] if str(d["id"]) == documento_id]
        estado = self.documento["estado"]
        assert estado == "procesado", f"quedó {estado} ({self.documento.get('causa_fallo')})"
        respuesta = cliente.get(f"{ruta}/{documento_id}/bloques", params={"limite": 200})
        assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
        self.bloques: list[dict[str, Any]] = sorted(
            respuesta.json()["elementos"], key=lambda b: (b["pagina"], b["orden"])
        )
        requisitos = cliente.get(f"{RUTA_LICITACIONES}/{licitacion_id}/requisitos", params={"limite": 100})
        assert requisitos.status_code == 200
        self.requisitos: list[dict[str, Any]] = requisitos.json()["elementos"]
        self.enviados = enviados

    def filas(self, pagina: int | None = None) -> list[dict[str, Any]]:
        return [b for b in self.bloques if b["tipo"] == "fila_tabla" and pagina in (None, b["pagina"])]

    def encabezados(self) -> list[dict[str, Any]]:
        return [b for b in self.bloques if b["tipo"] == "encabezado"]


def _leer(pdf: bytes, respuestas: list[dict[str, Any]] | None = None) -> _Lectura:
    """Adjunta el PDF y corre la cola. Con `respuestas`, también la extracción con un `ClienteSimulado`."""
    from fastapi.testclient import TestClient

    modelo = importlib.import_module("secopilot.ia.modelo")
    enviados: list[str] = []

    class Espia(modelo.ClienteSimulado):  # type: ignore[misc, name-defined]
        def completar(self, peticion: Any, intento: int = 0) -> Any:
            enviados.append("\n".join(m.contenido for m in peticion.mensajes))
            return super().completar(peticion, intento)

    cliente_modelo = modelo.ClienteValidado(
        Espia(list(respuestas or [])), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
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
    subida = cliente.post(
        f"{RUTA_LICITACIONES}/{licitacion_id}/documentos",
        files=[("archivos", ("SINT-tablas.pdf", pdf, "application/octet-stream"))],
    )
    assert subida.status_code == 201
    (guardado,) = subida.json()["guardados"]
    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
    return _Lectura(cliente, licitacion_id, str(guardado["id"]), enviados)


def _comprobar_filas(
    filas: list[dict[str, Any]], encabezados: list[str] | None, esperadas: list[list[str]], pagina: int = 1
) -> None:
    """Literal, pares (`None` sin encabezado) y localizador de las filas de la tabla 1 de la página."""
    assert [b["texto"] for b in filas] == [_unidas(f) for f in esperadas]
    for fila, bloque in zip(esperadas, filas, strict=True):
        assert "texto_extraccion" in bloque, "`Bloque` debe traer `texto_extraccion`"
        assert bloque["texto_extraccion"] == (None if encabezados is None else _pares(encabezados, fila))
    assert [b["localizador"] for b in filas] == [
        f"p. {pagina}, tabla 1, fila {n}" for n in range(1, len(esperadas) + 1)
    ]
    assert {b["pagina"] for b in filas} == {pagina}


def _comprobar_encabezado(lectura: _Lectura, encabezados: list[str], pagina: int = 1) -> None:
    (bloque,) = [b for b in lectura.encabezados() if b["pagina"] == pagina]
    assert bloque["localizador"] == f"p. {pagina}, tabla 1, encabezado"
    for encabezado in encabezados:
        assert encabezado in bloque["texto"]
    assert bloque["texto_extraccion"] is None


# --- Estructura de la tabla ---------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:pares-encabezado-y-valor")
def test_pares_encabezado_y_valor() -> None:
    lectura = _leer(_tabla("encabezado_arriba"))

    _comprobar_filas(lectura.filas(), ENCABEZADOS, INDICADORES)
    _comprobar_encabezado(lectura, ENCABEZADOS)
    assert all(b["texto_extraccion"] is None for b in lectura.bloques if b["tipo"] != "fila_tabla")
    assert lectura.documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:pares-encabezado-y-valor")
def test_el_localizador_cuenta_las_tablas_de_la_pagina() -> None:
    lectura = _leer(_dos_tablas_en_una_pagina())

    assert [(b["localizador"], b.get("texto_extraccion")) for b in lectura.filas()] == [
        ("p. 1, tabla 1, fila 1", "SINT Indicador: SINT liquidez | SINT Minimo: 1,50"),
        ("p. 1, tabla 2, fila 1", "SINT Cargo: SINT director | SINT Cantidad: 2"),
    ]
    assert [b["localizador"] for b in lectura.encabezados()] == [
        "p. 1, tabla 1, encabezado",
        "p. 1, tabla 2, encabezado",
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-leida-por-ocr")
def test_tabla_leida_por_ocr() -> None:
    lectura = _leer(_escaneado(_html("TABLA_INDICADORES_HTML")))

    _comprobar_filas(lectura.filas(), ENCABEZADO_OCR, FILAS_OCR)
    _comprobar_encabezado(lectura, ENCABEZADO_OCR)
    assert [b["texto"] for b in lectura.bloques if b["tipo"] == "texto"] == [TEXTO_ESCANEADO]
    assert lectura.documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:columnas-vacias")
def test_columnas_vacias() -> None:
    lectura = _leer(_tabla("columnas_vacias"))

    encabezados = ["SINT Documento", "SINT Responsable"]
    _comprobar_filas(lectura.filas(), encabezados, [["SINT acta", "SINT gerente"], ["SINT poliza", "SINT contador"]])
    _comprobar_encabezado(lectura, encabezados)
    for bloque in lectura.bloques:
        assert "|  |" not in bloque["texto"], f"queda una columna vacía en «{bloque['texto']}»"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:encabezado-partido")
def test_encabezado_partido() -> None:
    lectura = _leer(_tabla("encabezado_partido"))

    encabezados = ["SINT Nombre SINT del indicador", "SINT Valor SINT minimo", "SINT Puntaje SINT maximo"]
    _comprobar_filas(
        lectura.filas(), encabezados, [["SINT liquidez", "1,50", "10"], ["SINT endeudamiento", "0,70", "20"]]
    )
    _comprobar_encabezado(lectura, encabezados)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:encabezado-en-otra-posicion")
@pytest.mark.parametrize(
    ("variante", "encabezados", "esperadas"),
    [
        (
            "encabezado_abajo",
            ["SINT Indicador", "SINT Minimo"],
            [["SINT liquidez", "1,50"], ["SINT endeudamiento", "0,70"]],
        ),
        *[
            (
                variante,
                ["SINT Minimo", "SINT Indicador", "SINT Puntaje"],
                [["1,50", "SINT liquidez", "10"], ["0,70", "SINT endeudamiento", "20"]],
            )
            for variante in ("encabezado_izquierda", "encabezado_derecha")
        ],
    ],
)
def test_encabezado_en_otra_posicion(variante: str, encabezados: list[str], esperadas: list[list[str]]) -> None:
    lectura = _leer(_tabla(variante))

    _comprobar_filas(lectura.filas(), encabezados, esperadas)
    _comprobar_encabezado(lectura, encabezados)
    assert lectura.documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-que-continua-en-la-pagina-siguiente")
def test_tabla_que_continua_en_la_pagina_siguiente() -> None:
    lectura = _leer(_tabla("continuacion"))

    encabezados = ENCABEZADOS_CONTINUACION
    primera = [["1", "SINT liquidez", "1,50"], ["2", "SINT endeudamiento", "0,70"]]
    segunda = [["3", "SINT cobertura", "2,00"], ["4", "SINT capital", "3,00"]]
    _comprobar_filas(lectura.filas(1), encabezados, primera)
    _comprobar_filas(lectura.filas(2), encabezados, segunda, pagina=2)
    assert [b["pagina"] for b in lectura.encabezados()] == [1], "la página 2 no tiene fila de encabezado"


def _html_de(filas: list[list[str]], encabezados: list[str] | None = None) -> str:
    cabeza = "" if encabezados is None else "<tr>" + "".join(f"<th>{e}</th>" for e in encabezados) + "</tr>"
    cuerpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in fila) + "</tr>" for fila in filas)
    return f"<table>{cabeza}{cuerpo}</table>"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-que-continua-en-la-pagina-siguiente")
def test_tabla_de_ocr_que_continua() -> None:
    encabezados = ENCABEZADOS_CONTINUACION
    primera = [["1", "SINT liquidez", "1,50"]]
    segunda = [["4", "SINT capital", "3,00"]]
    lectura = _leer(_escaneado(_html_de(primera, encabezados), _html_de(segunda)))

    _comprobar_filas(lectura.filas(2), encabezados, segunda, pagina=2)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-que-continua-en-la-pagina-siguiente")
def test_otro_numero_de_columnas_no_hereda_el_encabezado() -> None:
    """La tabla sin encabezado reconocible no es deficiente: sus filas van sin pares."""
    segunda = [["SINT acta", "SINT gerente"], ["SINT poliza", "SINT contador"]]
    lectura = _leer(_escaneado(_html_de(INDICADORES[:1], ENCABEZADOS), _html_de(segunda)))

    _comprobar_filas(lectura.filas(2), None, segunda, pagina=2)
    assert lectura.documento["paginas_lectura_deficiente"] == []


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:numero-de-fila-junto-a-una-celda")
def test_numero_de_fila_junto_a_una_celda() -> None:
    lectura = _leer(_tabla("numero_de_fila"))

    encabezados = ["SINT N", "SINT Requisito", "SINT Soporte"]
    _comprobar_filas(
        lectura.filas(),
        encabezados,
        [["1", "SINT garantia de seriedad", "SINT poliza"], ["2", "SINT registro mercantil", "SINT certificado"]],
    )
    _comprobar_encabezado(lectura, encabezados)


# --- Tablas giradas -----------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-girada-sin-marca-de-giro")
def test_tabla_girada_sin_marca_de_giro() -> None:
    pdf = _tabla("girada_sin_rotate")
    assert b"/Rotate 90" not in pdf, "la variante no puede marcar el giro de la hoja"
    assert b"/Rotate 270" not in pdf, "la variante no puede marcar el giro de la hoja"
    lectura = _leer(pdf)

    _comprobar_filas(lectura.filas(), ENCABEZADOS, INDICADORES)
    _comprobar_encabezado(lectura, ENCABEZADOS)


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:celdas-en-vertical")
@pytest.mark.parametrize("caso", ["con-texto-derecho", "sin-texto-fuera"])
def test_celdas_en_vertical(caso: str) -> None:
    # Los literales son los que da el lector anterior a este cambio: las filas de la página tal como se ve.
    pdf = _tabla("celdas_verticales") if caso == "con-texto-derecho" else _celdas_verticales_sin_texto_fuera()
    lectura = _leer(pdf)

    _comprobar_filas(lectura.filas(), None, VERTICALES)
    assert lectura.encabezados() == []
    assert lectura.documento["paginas_lectura_deficiente"] == []


# --- Estructura no reconocida -------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-sin-estructura")
def test_tabla_sin_estructura() -> None:
    html = _html("TABLA_SIN_ESTRUCTURA_HTML")
    lectura = _leer(_escaneado(html))

    assert lectura.filas() == []
    assert lectura.encabezados() == []
    assert [(b["tipo"], b["texto"]) for b in lectura.bloques] == [
        ("texto", TEXTO_ESCANEADO),
        *[("texto", _unidas(fila)) for fila in FILAS_SIN_ESTRUCTURA],
    ]
    assert all(b["texto_extraccion"] is None for b in lectura.bloques)
    assert lectura.documento["paginas_lectura_deficiente"] == [1]
    assert lectura.documento["calidad"] == 0.5, "una tabla sin estructura deja la página en 0,5 como mucho"


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("normalizar-tablas:tabla-sin-estructura")
def test_html_sin_celdas() -> None:
    lectura = _leer(_escaneado("<table>SINT tabla que no se puede convertir en celdas</table>"))

    assert [(b["tipo"], b["texto"]) for b in lectura.bloques] == [
        ("texto", TEXTO_ESCANEADO),
        ("texto", "SINT tabla que no se puede convertir en celdas"),
    ]
    assert lectura.documento["paginas_lectura_deficiente"] == [1]


# --- La cita sigue siendo literal ---------------------------------------------------------------------------------


def _propuesta(cita: str) -> dict[str, Any]:
    return {"texto_literal": cita, "pagina": 1, "tipo": "habilitante", "categoria": "financiera"}


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("normalizar-tablas:cita-de-una-fila-de-tabla")
def test_cita_de_una_fila_de_tabla() -> None:
    celda = "SINT activo sobre pasivo"
    fila = _unidas(INDICADORES[1])
    lectura = _leer(_tabla("encabezado_arriba"), [{"requisitos": [_propuesta(celda), _propuesta(fila)]}])

    (enviado,) = lectura.enviados
    lineas = enviado.split("\n")
    for celdas in INDICADORES:
        assert _pares(ENCABEZADOS, celdas) in lineas, "el modelo recibe los pares de cada fila"
        assert _unidas(celdas) not in lineas, "y no además el literal de la fila"
    assert sorted((r["texto_literal"], r["localizador"]) for r in lectura.requisitos) == sorted(
        [(celda, "p. 1, tabla 1, fila 1"), (fila, "p. 1, tabla 1, fila 2")]
    )
    assert lectura.documento["requisitos_descartados"] == 0


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("normalizar-tablas:cita-con-la-etiqueta-del-encabezado")
def test_cita_con_la_etiqueta_del_encabezado() -> None:
    """La cita copia pares completos de la petición: se guarda el literal de la fila entera."""
    un_par = _pares(ENCABEZADOS[1:2], INDICADORES[0][1:2])
    otro_par_de_la_misma_fila = _pares(ENCABEZADOS[2:], INDICADORES[0][2:])
    fila_entera = _pares(ENCABEZADOS, INDICADORES[1])
    dos_pares_seguidos = _pares(ENCABEZADOS[1:], INDICADORES[2][1:])
    citas = [un_par, otro_par_de_la_misma_fila, fila_entera, dos_pares_seguidos]
    lectura = _leer(_tabla("encabezado_arriba"), [{"requisitos": [_propuesta(c) for c in citas]}])

    (enviado,) = lectura.enviados
    for cita in citas:
        assert cita in enviado, "el modelo recibió los pares que luego copia"
    assert sorted((r["texto_literal"], r["localizador"]) for r in lectura.requisitos) == sorted(
        [
            (_unidas(INDICADORES[0]), "p. 1, tabla 1, fila 1"),
            (_unidas(INDICADORES[0]), "p. 1, tabla 1, fila 1"),
            (_unidas(INDICADORES[1]), "p. 1, tabla 1, fila 2"),
            (_unidas(INDICADORES[2]), "p. 1, tabla 1, fila 3"),
        ]
    )
    huellas_fila_1 = {r["huella"] for r in lectura.requisitos if r["localizador"] == "p. 1, tabla 1, fila 1"}
    assert len(huellas_fila_1) == 2, "dos pares distintos de una fila son dos requisitos"
    assert lectura.documento["requisitos_descartados"] == 0


@pytest.mark.fr("FR-07")
@pytest.mark.scenario("normalizar-tablas:cita-con-un-encabezado-que-no-es-el-de-la-celda")
def test_cita_con_un_encabezado_que_no_es_el_de_la_celda() -> None:
    de_otra_columna = _pares(ENCABEZADOS[2:], INDICADORES[0][1:2])
    alterado = _pares(["SINT Formulas"], INDICADORES[2][1:2])
    cortado = "SINT Minimo: 1,5"
    literal = INDICADORES[1][1]
    citas = [de_otra_columna, alterado, cortado, literal]
    lectura = _leer(_tabla("encabezado_arriba"), [{"requisitos": [_propuesta(c) for c in citas]}])

    (enviado,) = lectura.enviados
    assert de_otra_columna not in enviado, "ese par no estaba en la petición"
    assert alterado not in enviado, "ese par no estaba en la petición"
    assert f"{cortado}0" in enviado, "la cita corta el valor de un par que sí estaba"
    assert [r["texto_literal"] for r in lectura.requisitos] == [literal]
    assert lectura.documento["requisitos_descartados"] == 3
