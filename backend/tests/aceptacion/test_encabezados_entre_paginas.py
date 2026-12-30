"""Aceptación de los encabezados de tabla entre páginas (EBI-160, change `encabezados-entre-paginas`).

Caja negra sobre `## Public interface` de `design.md` y sus «Respuestas de la lectura en frío»: se adjunta el PDF por la
API, se corre la cola y se consultan los bloques.

La fábrica `tests.fabricas.pdf.tabla_entre_paginas_sint(variante)` la escribe el dev. Páginas carta, texto a 10 pt,
tablas con líneas negras de 1 pt entre x = 72 y x = 522, filas de 24 pt salvo donde se diga, texto de cada celda a 6 pt
de su borde izquierdo y con la línea de base 16 pt bajo el borde superior de la fila (los renglones siguientes, 14 pt más
abajo). Una vertical solo atraviesa las filas que la llevan. Salvo que se diga, las columnas van en x = 72, 222, 372 y
522. Las `y` se miden en puntos desde abajo. Los datos nunca van en negrita.

- `encabezado_al_final`. P. 1: `INTRO_EQUIPO` en y = 720 y, con el borde superior en y = 130, una tabla de una sola
  fila, `ENCABEZADO_EQUIPO`, sin negrita. P. 2: tabla desde y = 720 con las tres filas de `EQUIPO` y `CIERRE_EQUIPO` en
  y = 610. Nada más.
- `tabla_independiente` (4 páginas). P. 1: tabla desde y = 700 con `ENCABEZADO_INDICADOR` (negrita) y `LIQUIDEZ`.
  P. 2: `INTRO_DOCUMENTOS` en y = 680 y la tabla `DOCUMENTOS` (dos filas, sin encabezado) desde y = 650. P. 3:
  `INTRO_CRONOGRAMA` en y = 680 y, desde y = 650, `ENCABEZADO_CRONOGRAMA` (negrita) y `CIERRE`. P. 4: solo la tabla
  `ANEXOS` (dos filas, sin encabezado) desde y = 720, con las columnas en x = 72, 172, 422 y 522.
- `fila_cortada` (2 páginas). Columnas en x = 72, 142, 402 y 522. En las dos páginas, `CABECERA` en y = 690 y `PIE` con
  el número de página en y = 100 (los dos fuera del 10 % de arriba y de abajo). P. 1: tabla desde y = 230 con
  `ENCABEZADO_REQUISITOS` (negrita), `REGISTRO` y, en una fila de 52 pt, la primera parte de la fila cortada: «2», los
  dos renglones de `GARANTIA_1` y «SINT poliza». P. 2: tabla desde y = 660 con, en una fila de 38 pt, la segunda parte
  (celda del número vacía, los dos renglones de `GARANTIA_2` y «SINT original») y, debajo, `CARTA`.
- `titulo_combinado` (2 páginas). En las dos: una fila con una sola celda de x = 72 a 522 con `TITULO` (negrita), la fila
  `ENCABEZADO_INDICADOR` (negrita) y dos filas de datos. P. 1: desde y = 700, `LIQUIDEZ` y `ENDEUDAMIENTO`. P. 2: desde
  y = 720, `COBERTURA` y `CAPITAL`. Nada más.
- `fila_total` (1 página, desde y = 700): una celda de x = 72 a 522 con `TITULO_PRESUPUESTO` (negrita),
  `ENCABEZADO_PRESUPUESTO` (negrita), las filas `RUBROS` y una fila sin la vertical x = 222: `TOTAL` de x = 72 a 372 y
  `IMPORTE_TOTAL` de x = 372 a 522. Nada más.
- `columnas_desplazadas` (1 página, desde y = 700): `ENCABEZADO_EQUIPOS` (negrita) con las columnas en x = 72, 222, 372 y
  522, y las tres filas `EQUIPOS` con las columnas en x = 72, 227, 366 y 522. Nada más.
"""

import importlib
from enum import Enum

import pytest

from tests.aceptacion.conftest import CABECERA_CSRF, CLAVE_ADMIN
from tests.rutas import RAIZ

CODIGO_DEMO = "CO1.NTC.10633812"
RUTA_LICITACIONES = "/api/v1/licitaciones"

INTRO_EQUIPO = "SINT Equipo de trabajo minimo del proceso"
CIERRE_EQUIPO = "SINT Fin del equipo de trabajo"
ENCABEZADO_EQUIPO = ["SINT Cargo", "SINT Perfil", "SINT Cantidad"]
EQUIPO = [
    ["SINT director", "SINT ingeniero", "SINT uno"],
    ["SINT analista", "SINT tecnologo", "2"],
    ["SINT gestor", "SINT administrador", "3"],
]
ENCABEZADO_INDICADOR = ["SINT Indicador", "SINT Formula", "SINT Minimo"]
LIQUIDEZ = ["SINT liquidez", "SINT activo sobre pasivo", "1,50"]
ENDEUDAMIENTO = ["SINT endeudamiento", "SINT pasivo sobre activo", "0,70"]
COBERTURA = ["SINT cobertura", "SINT utilidad sobre gasto", "2,00"]
CAPITAL = ["SINT capital", "SINT activo menos pasivo", "3,00"]
INTRO_DOCUMENTOS = "SINT Documentos que acompanan la oferta"
DOCUMENTOS = [["SINT acta", "SINT gerente", "SINT original"], ["SINT poliza", "SINT contador", "SINT copia"]]
INTRO_CRONOGRAMA = "SINT Cronograma de la seleccion"
ENCABEZADO_CRONOGRAMA = ["SINT Etapa", "SINT Lugar", "SINT Dias"]
CIERRE = ["SINT cierre", "SINT plataforma", "5"]
ANEXOS = [
    ["SINT anexo", "SINT carta de compromiso", "SINT firmado"],
    ["SINT formato", "SINT declaracion juramentada", "SINT escaneado"],
]
CABECERA = "SINT Entidad Alfa - pliego de condiciones"
PIE = "SINT pagina {} de 9"
ENCABEZADO_REQUISITOS = ["SINT Item", "SINT Requisito", "SINT Soporte"]
REGISTRO = ["1", "SINT registro mercantil vigente", "SINT certificado"]
GARANTIA_1 = ["SINT El proponente debe constituir la garantia", "SINT de seriedad de la oferta por el diez"]
GARANTIA_2 = ["SINT por ciento del presupuesto oficial y por", "SINT todo el plazo del proceso."]
CARTA = ["3", "SINT carta de presentacion", "SINT formato"]
TITULO = "SINT Capacidad financiera del proponente"
TITULO_PRESUPUESTO = "SINT Presupuesto oficial del proceso"
ENCABEZADO_PRESUPUESTO = ["SINT Numero rubro", "SINT Nombre", "SINT Valor"]
RUBROS = [["SINT 2.1", "SINT licencias", "1.000.000"], ["SINT 2.2", "SINT soporte", "2.500.000"]]
TOTAL = "SINT TOTAL presupuesto oficial"
IMPORTE_TOTAL = "3.500.000"
ENCABEZADO_EQUIPOS = ["SINT Equipo", "SINT Cantidad", "SINT Meses"]
EQUIPOS = [["SINT servidor", "2", "12"], ["SINT portatil", "4", "6"], ["SINT impresora", "1", "3"]]

# (página, tipo, localizador, celdas del literal, pares)
Bloque = tuple[int, str, str, list[str], str | None]


# --- Montaje ------------------------------------------------------------------------------------------------------


def _pdf(variante: str) -> bytes:
    fabrica = importlib.import_module("tests.fabricas.pdf")
    assert hasattr(fabrica, "tabla_entre_paginas_sint"), (
        "`tests.fabricas.pdf` debe tener `tabla_entre_paginas_sint` (encabezados-entre-paginas)"
    )
    tipo = getattr(fabrica, "VarianteEntrePaginas", None)
    valor = tipo[variante] if isinstance(tipo, type) and issubclass(tipo, Enum) else variante
    contenido: bytes = fabrica.tabla_entre_paginas_sint(valor)
    return contenido


def _bloques(variante: str) -> list[Bloque]:
    """Adjunta el PDF, corre la cola de lectura y devuelve los bloques en orden."""
    from fastapi.testclient import TestClient

    pdf = _pdf(variante)
    modelo = importlib.import_module("secopilot.ia.modelo")
    contenedor = importlib.import_module("secopilot.servicios.contenedor").Contenedor.en_memoria(
        etapas={"lectura"},
        cliente_modelo=modelo.ClienteValidado(
            modelo.ClienteSimulado([]), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml"
        ),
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
    ruta = f"{RUTA_LICITACIONES}/{creada.json()['id']}/documentos"
    subida = cliente.post(ruta, files=[("archivos", ("SINT-entre-paginas.pdf", pdf, "application/octet-stream"))])
    assert subida.status_code == 201
    (guardado,) = subida.json()["guardados"]
    importlib.import_module("secopilot.trabajos.worker").drenar(contenedor)
    listado = cliente.get(ruta)
    assert listado.status_code == 200
    (documento,) = listado.json()["elementos"]
    assert documento["estado"] == "procesado", f"quedó {documento['estado']}"
    respuesta = cliente.get(f"{ruta}/{guardado['id']}/bloques", params={"limite": 200})
    assert respuesta.status_code == 200, f"la ruta de bloques devolvió {respuesta.status_code}"
    return [
        (
            b["pagina"],
            b["tipo"],
            b["localizador"],
            [c.strip() for c in b["texto"].split("|")],
            b["texto_extraccion"],
        )
        for b in sorted(respuesta.json()["elementos"], key=lambda b: (b["pagina"], b["orden"]))
    ]


def _texto(pagina: int, linea: str) -> Bloque:
    return (pagina, "texto", f"p. {pagina}", [linea], None)


def _titulo(pagina: int, titulo: str) -> Bloque:
    return (pagina, "encabezado", f"p. {pagina}, tabla 1, título", [titulo], None)


def _encabezado(pagina: int, rotulos: list[str]) -> Bloque:
    return (pagina, "encabezado", f"p. {pagina}, tabla 1, encabezado", rotulos, None)


def _filas(pagina: int, rotulos: list[str] | None, filas: list[list[str]]) -> list[Bloque]:
    """Las filas de la tabla 1 de la página; sin `rotulos`, filas sin pares. Una celda vacía no da par."""
    resultado: list[Bloque] = []
    for n, fila in enumerate(filas, start=1):
        pares = None
        if rotulos is not None:
            pares = " | ".join(f"{r}: {v}" for r, v in zip(rotulos, fila, strict=True) if v)
        resultado.append((pagina, "fila_tabla", f"p. {pagina}, tabla 1, fila {n}", fila, pares))
    return resultado


# --- Escenarios ---------------------------------------------------------------------------------------------------


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:encabezado-solo-al-final-de-la-pagina")
def test_encabezado_solo_al_final_de_la_pagina() -> None:
    assert _bloques("encabezado_al_final") == [
        _texto(1, INTRO_EQUIPO),
        _encabezado(1, ENCABEZADO_EQUIPO),
        *_filas(2, ENCABEZADO_EQUIPO, EQUIPO),
        _texto(2, CIERRE_EQUIPO),
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:tabla-independiente-en-la-pagina-siguiente")
def test_tabla_independiente_en_la_pagina_siguiente() -> None:
    """La p. 2 tiene un texto antes de su tabla; la p. 4, otras columnas entre los mismos bordes exteriores."""
    assert _bloques("tabla_independiente") == [
        _encabezado(1, ENCABEZADO_INDICADOR),
        *_filas(1, ENCABEZADO_INDICADOR, [["SINT liquidez", "SINT activo", "1,50"]]),
        _texto(2, INTRO_DOCUMENTOS),
        *_filas(2, None, DOCUMENTOS),
        _texto(3, INTRO_CRONOGRAMA),
        _encabezado(3, ENCABEZADO_CRONOGRAMA),
        *_filas(3, ENCABEZADO_CRONOGRAMA, [CIERRE]),
        *_filas(4, None, ANEXOS),
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:fila-cortada-por-el-salto-de-pagina")
def test_fila_cortada_por_el_salto_de_pagina() -> None:
    """Entre las dos partes solo hay el pie y la cabecera que se repiten (el pie, con otro número)."""
    primera_parte = ["2", " ".join(GARANTIA_1), "SINT poliza"]
    segunda_parte = ["", " ".join(GARANTIA_2), "SINT original"]

    assert _bloques("fila_cortada") == [
        _texto(1, CABECERA),
        _encabezado(1, ENCABEZADO_REQUISITOS),
        *_filas(1, ENCABEZADO_REQUISITOS, [REGISTRO, primera_parte]),
        _texto(1, PIE.format(1)),
        _texto(2, CABECERA),
        *_filas(2, ENCABEZADO_REQUISITOS, [segunda_parte, CARTA]),
        _texto(2, PIE.format(2)),
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:titulo-en-una-celda-combinada")
def test_titulo_en_una_celda_combinada() -> None:
    """La p. 2 repite el título y los rótulos: tampoco ahí quedan como datos ni entran en los pares."""
    assert _bloques("titulo_combinado") == [
        _titulo(1, TITULO),
        _encabezado(1, ENCABEZADO_INDICADOR),
        *_filas(1, ENCABEZADO_INDICADOR, [LIQUIDEZ, ENDEUDAMIENTO]),
        _titulo(2, TITULO),
        _encabezado(2, ENCABEZADO_INDICADOR),
        *_filas(2, ENCABEZADO_INDICADOR, [COBERTURA, CAPITAL]),
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:fila-de-total-con-celdas-combinadas")
def test_fila_de_total_con_celdas_combinadas() -> None:
    assert _bloques("fila_total") == [
        _titulo(1, TITULO_PRESUPUESTO),
        _encabezado(1, ENCABEZADO_PRESUPUESTO),
        *_filas(1, ENCABEZADO_PRESUPUESTO, [*RUBROS, [TOTAL, "", IMPORTE_TOTAL]]),
    ]


@pytest.mark.fr("FR-05")
@pytest.mark.scenario("encabezados-entre-paginas:lineas-verticales-que-no-coinciden")
def test_lineas_verticales_que_no_coinciden() -> None:
    """Las verticales de los datos distan 5 y 6 pt de las de los rótulos."""
    assert _bloques("columnas_desplazadas") == [
        _encabezado(1, ENCABEZADO_EQUIPOS),
        *_filas(1, ENCABEZADO_EQUIPOS, EQUIPOS),
    ]
