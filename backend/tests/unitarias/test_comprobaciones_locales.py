"""`secopilot.harness.comprobaciones_locales`: filas, rutinas, informe y salida (change `adjuntar-pdf`).

Las pruebas usan `tmp_path` con un PDF `SINT-` y la API en memoria; nunca la carpeta del gold set.
"""

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from secopilot.api.app import crear_app
from secopilot.contrato.documentos import Bloque
from secopilot.dominio.bloques import TipoBloque
from secopilot.dominio.cuentas import OWNER_ADMINISTRACION
from secopilot.harness import comprobaciones_locales as modulo
from secopilot.harness.comprobaciones_locales import (
    ComprobacionFallida,
    Contexto,
    comprobar,
    ejecutar,
    informe,
    leer_filas,
    main,
)
from secopilot.ia.modelo import ClienteSimulado, ClienteValidado, FalloModelo, PeticionModelo, RespuestaModelo
from secopilot.lectores.ocr import MotorOcrDeterminista
from secopilot.servicios.contenedor import Contenedor
from secopilot.trabajos.worker import drenar
from tests.fabricas.docx import docx_sint
from tests.fabricas.html import pagina_proceso_sint
from tests.fabricas.pdf import pdf_ilegible, pliego_sint
from tests.fabricas.xlsx import xlsx_sint
from tests.fabricas.zip import zip_corrupto, zip_sint
from tests.rutas import RAIZ
from tests.unitarias.publicar import publicar_en_almacen

CODIGO = "CO1.NTC.10633812"
RELATIVO = f"{CODIGO}/1-Pliegos/SINT-pliego.pdf"
TABLA = f"""# Comprobaciones locales

Texto que no es una fila.

| Id | Issue | Perfil | Archivo (bajo `$SECOPILOT_GOLD_DIR`) | Orden | Valor esperado |
|---|---|---|---|---|---|
| S1-04-sha | S1-04 · EBI-44 | administración | `{RELATIVO}` | Crear, adjuntar y descargar | El SHA-256 es igual |
| S1-05-lectura | S1-05 · EBI-66 | administración | El mismo pliego de S1-04-sha | Esperar | 68 páginas |
"""
ENTORNO = {"SECOPILOT_CLAVE_ADMIN": "SINT-clave-admin"}


def _fabrica_cliente(contenedor: Contenedor) -> Any:
    app = crear_app(contenedor)
    return lambda: TestClient(app, headers=dict(modulo.CABECERA_CSRF))


@pytest.fixture
def contenedor() -> Contenedor:
    instancia = Contenedor.en_memoria()
    instancia.crear_cuenta("admin", "SINT-clave-admin", "administracion")
    return instancia


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    carpeta = tmp_path / "raiz"
    (carpeta / "CO1.NTC.10633812" / "1-Pliegos").mkdir(parents=True)
    (carpeta / RELATIVO).write_bytes(pliego_sint(paginas=2, texto="SINT comprobacion"))
    return carpeta


def test_lee_solo_las_filas_de_datos() -> None:
    filas = leer_filas(TABLA)

    assert [f.id for f in filas] == ["S1-04-sha", "S1-05-lectura"]
    assert filas[0].archivo == RELATIVO  # sin las comillas invertidas
    assert filas[0].issue == "S1-04 · EBI-44"


def test_la_tabla_real_del_repositorio_tiene_la_fila_de_s1_04() -> None:
    texto = (Path(__file__).resolve().parents[3] / "eval" / "comprobaciones-locales.md").read_text(encoding="utf-8")

    ids = [f.id for f in leer_filas(texto)]

    assert "S1-04-sha" in ids
    assert set(modulo.RUTINAS) <= set(ids)


def test_la_rutina_sha_compara_lo_descargado_con_el_archivo_y_salta_las_filas_sin_rutina(
    contenedor: Contenedor, raiz: Path
) -> None:
    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))

    resultados = comprobar(leer_filas(TABLA), contexto)
    contexto.cerrar()

    assert [(r.fila.id, r.estado) for r in resultados] == [("S1-04-sha", "ok"), ("S1-05-lectura", "sin rutina")]
    assert resultados[0].detalle.startswith("SHA-256 descargado igual al del archivo: sí")
    assert "adjuntado ahora" in resultados[0].detalle
    assert resultados[1].detalle == "sin rutina, se salta"


def test_repetir_la_comprobacion_reconoce_el_duplicado_y_sigue_pasando(contenedor: Contenedor, raiz: Path) -> None:
    fabrica = _fabrica_cliente(contenedor)
    for _ in range(2):
        contexto = Contexto(raiz, ENTORNO, fabrica)
        resultados = comprobar(leer_filas(TABLA)[:1], contexto)
        contexto.cerrar()

    assert resultados[0].estado == "ok"
    assert "ya estaba adjunto" in resultados[0].detalle


@pytest.mark.parametrize("relativo", ["../fuera.pdf", "CO1.NTC.10633812/no-existe.pdf"])
def test_un_archivo_fuera_de_la_carpeta_o_ausente_es_un_fallo(raiz: Path, relativo: str) -> None:
    (raiz.parent / "fuera.pdf").write_bytes(pliego_sint())
    contexto = Contexto(raiz, ENTORNO, lambda: httpx.Client())

    with pytest.raises(ComprobacionFallida):
        contexto.archivo(relativo)


def test_sin_la_clave_la_fila_falla_con_el_nombre_de_la_variable(contenedor: Contenedor, raiz: Path) -> None:
    contexto = Contexto(raiz, {}, _fabrica_cliente(contenedor))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert (resultado.estado, resultado.detalle) == ("falla", "falta la variable SECOPILOT_CLAVE_ADMIN")


def test_una_clave_incorrecta_falla_sin_decir_mas_que_el_codigo(contenedor: Contenedor, raiz: Path) -> None:
    contexto = Contexto(raiz, {"SECOPILOT_CLAVE_ADMIN": "otra"}, _fabrica_cliente(contenedor))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert resultado.estado == "falla"
    assert "401" in resultado.detalle


def test_un_error_de_red_es_un_fallo_de_la_fila_y_no_detiene_las_demas(raiz: Path) -> None:
    def sin_servidor(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin API")

    def cliente() -> httpx.Client:
        return httpx.Client(base_url="http://127.0.0.1:1", transport=httpx.MockTransport(sin_servidor))

    contexto = Contexto(raiz, ENTORNO, cliente)

    resultados = comprobar(leer_filas(TABLA), contexto)

    assert [(r.fila.id, r.estado) for r in resultados] == [("S1-04-sha", "falla"), ("S1-05-lectura", "sin rutina")]
    assert resultados[0].detalle == "error de red: ConnectError"


def _api(manejador: Any) -> Any:
    return lambda: httpx.Client(base_url="http://api", transport=httpx.MockTransport(manejador))


def _respuestas(descarga: bytes, rechazo: str | None = None) -> Callable[[httpx.Request], httpx.Response]:
    def manejador(peticion: httpx.Request) -> httpx.Response:
        ruta = peticion.url.path
        if ruta.endswith("/sesion"):
            return httpx.Response(200, json={"usuario": "admin", "perfil": "administracion", "empresa_id": None})
        if ruta.endswith("/secop/procesos"):
            ficha = dict.fromkeys(("nombre", "descripcion", "referencia", "entidad", "fase"))
            ficha |= {"codigo": CODIGO, "fecha_cierre": None, "presupuesto_oficial": None, "url": "https://x"}
            return httpx.Response(200, json={"fichas": [ficha]})
        if ruta.endswith("/licitaciones"):
            ficha = dict.fromkeys(("nombre", "descripcion", "referencia", "entidad", "fase", "fecha_cierre"))
            ficha |= {"codigo": CODIGO, "presupuesto_oficial": None, "url": "https://x"}
            cuerpo: dict[str, Any] = {
                "id": "11111111-1111-4111-8111-111111111111",
                "codigo": CODIGO,
                "estado": "borrador",
            }
            sin_valor = dict.fromkeys(("sistema", "usuario", "efectivo"))
            cuerpo |= {"fecha_cierre": sin_valor, "presupuesto_oficial": sin_valor}
            cuerpo |= {"ficha": ficha, "creada_en": "2026-12-15T10:00:00Z", "publicada_en": None}
            return httpx.Response(201, json=cuerpo)
        if ruta.endswith("/contenido"):
            return httpx.Response(200, content=descarga)
        causa = rechazo or "firma_no_coincide"
        return httpx.Response(
            201, json={"guardados": [], "rechazados": [{"nombre": "SINT-pliego.pdf", "causa": causa}]}
        )

    return manejador


def test_un_rechazo_de_la_subida_es_un_fallo_con_su_causa(raiz: Path) -> None:
    contexto = Contexto(raiz, ENTORNO, _api(_respuestas(b"")))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert (resultado.estado, resultado.detalle) == ("falla", "el archivo se rechazó: firma_no_coincide")


def test_un_duplicado_que_el_listado_no_tiene_es_un_fallo(raiz: Path) -> None:
    duplicado = _respuestas(b"", "duplicado")

    def manejador(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.endswith("/documentos") and peticion.method == "GET":
            return httpx.Response(200, json={"elementos": [], "total": 0})
        return duplicado(peticion)

    contexto = Contexto(raiz, ENTORNO, _api(manejador))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert resultado.estado == "falla"
    assert "no tiene esa huella" in resultado.detalle


def test_una_descarga_distinta_es_un_fallo(raiz: Path) -> None:
    base = _respuestas(b"otro contenido")

    def manejador(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.endswith("/documentos") and peticion.method == "POST":
            doc: dict[str, Any] = {
                "id": "22222222-2222-4222-8222-222222222222",
                "nombre": "SINT-pliego.pdf",
                "huella_sha256": "a" * 64,
            }
            doc |= {"tamano_bytes": 1, "estado": "en_cola", "formato": "pdf"}
            return httpx.Response(201, json={"guardados": [doc], "rechazados": []})
        return base(peticion)

    contexto = Contexto(raiz, ENTORNO, _api(manejador))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert (resultado.estado, resultado.detalle.split(";")[0]) == (
        "falla",
        "SHA-256 descargado igual al del archivo: no",
    )


def test_la_fila_sin_fichas_falla(raiz: Path) -> None:
    base = _respuestas(b"")

    def manejador(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.endswith("/secop/procesos"):
            return httpx.Response(200, json={"fichas": []})
        return base(peticion)

    contexto = Contexto(raiz, ENTORNO, _api(manejador))

    (resultado,) = comprobar(leer_filas(TABLA)[:1], contexto)

    assert resultado.detalle == "SECOP II no devolvió fichas del proceso"


def test_el_informe_no_lleva_huellas_ni_texto(contenedor: Contenedor, raiz: Path, tmp_path: Path) -> None:
    tabla = tmp_path / "tabla.md"
    tabla.write_text(TABLA, encoding="utf-8")

    destino, resultados = ejecutar(
        tabla,
        raiz,
        tmp_path / "corridas",
        entorno=ENTORNO,
        hoy=date(2026, 12, 20),
        crear_cliente=_fabrica_cliente(contenedor),
    )

    assert destino == tmp_path / "corridas" / "comprobaciones-2026-12-20.md"
    texto = destino.read_text(encoding="utf-8")
    assert texto == informe(resultados, date(2026, 12, 20))
    assert "| S1-04-sha | S1-04 · EBI-44 | ok | SHA-256 descargado igual al del archivo: sí" in texto
    assert "| S1-05-lectura | S1-05 · EBI-66 | sin rutina | sin rutina, se salta |" in texto
    assert "sint comprobacion" not in texto.lower()
    assert "a" * 64 not in texto


def test_main_devuelve_1_si_una_fila_falla_y_0_si_no(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tabla = tmp_path / "tabla.md"
    tabla.write_text(TABLA, encoding="utf-8")
    monkeypatch.delenv("SECOPILOT_CLAVE_ADMIN", raising=False)
    argumentos = ["--raiz", str(raiz), "--tabla", str(tabla), "--salida", str(tmp_path / "salida")]

    assert main(argumentos) == 1
    salida = capsys.readouterr().out
    assert "S1-04-sha: falla" in salida
    assert "S1-05-lectura: sin rutina" in salida

    tabla.write_text(TABLA.split("| S1-04-sha")[0] + "| S1-05-lectura | S1 | a | b | c | d |\n", encoding="utf-8")
    assert main(argumentos) == 0


FILA_EXTRACCION = (
    "| S1-06-extraccion | S1-06 · EBI-69 | administración | El mismo pliego de S1-04-sha | Esperar | - |\n"
)


def _propuesta(texto: str, tipo: str = "habilitante") -> dict[str, Any]:
    return {"texto_literal": texto, "pagina": 1, "tipo": tipo, "categoria": "juridica"}


def _con_modelo(
    respuestas: list[str | dict[str, Any]], etapas: frozenset[str] = frozenset({"lectura", "extraccion"})
) -> Contenedor:
    modelo = ClienteValidado(ClienteSimulado(respuestas), concurrencia_max=1, precios=RAIZ / "prompts" / "precios.yaml")
    contenedor = Contenedor.en_memoria(etapas=set(etapas), cliente_modelo=modelo)
    contenedor.crear_cuenta("admin", "SINT-clave-admin", "administracion")
    return contenedor


def _comprobar_extraccion(contenedor: Contenedor, raiz: Path, contexto: Contexto | None = None) -> modulo.Resultado:
    contexto = contexto or Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))
    return comprobar(leer_filas(TABLA + FILA_EXTRACCION), contexto)[-1]


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> Callable[[Contenedor], None]:
    """Cada espera de la rutina vacía la cola, como haría el worker mientras tanto."""

    def conectar(contenedor: Contenedor) -> None:
        monkeypatch.setattr(time, "sleep", lambda _: drenar(contenedor))

    return conectar


def test_la_rutina_de_extraccion_informa_de_los_recuentos_sin_texto(
    raiz: Path, worker: Callable[[Contenedor], None]
) -> None:
    buena, inventada = _propuesta("SINT comprobacion"), _propuesta("SINT texto que no está")
    contenedor = _con_modelo([{"requisitos": [buena, inventada]}, {"requisitos": []}])
    worker(contenedor)

    resultado = _comprobar_extraccion(contenedor, raiz)

    assert resultado.estado == "ok", resultado.detalle
    assert "2 páginas; 2 propuestas (1.00 por página); 1 con cita verificada (50.0 %); 1 descartadas" in (
        resultado.detalle
    )
    assert "s por página" in resultado.detalle
    assert resultado.detalle.endswith("Verificadas por página: p. 1: 1")
    assert "; páginas sin extraer: ninguna; " in resultado.detalle
    assert "comprobacion" not in resultado.detalle
    repetida = _comprobar_extraccion(contenedor, raiz)  # ya extraído: no vuelve a llamar al modelo
    assert (repetida.estado, "ya estaba adjunto" in repetida.detalle) == ("ok", True)


CON_VALIDACION = frozenset({"lectura", "extraccion", "validacion"})


def test_la_rutina_de_extraccion_espera_a_la_validacion_e_informa_de_sus_estados(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tres = [_propuesta(x) for x in ("SINT comprobacion", "SINT", "comprobacion")]
    contenedor = _con_modelo(
        [
            {"requisitos": tres},
            {"requisitos": []},
            {"respalda": True, "motivo": "SINT motivo"},
            {"respalda": False, "motivo": "SINT motivo"},
            "no es JSON",
            "no es JSON",
        ],
        CON_VALIDACION,
    )
    # La primera espera deja el documento `procesado` con las validaciones en cola; la segunda las termina.
    esperas = iter([{"lectura", "extraccion"}, CON_VALIDACION])
    monkeypatch.setattr(time, "sleep", lambda _: drenar(contenedor, etapas=set(next(esperas))))

    resultado = _comprobar_extraccion(contenedor, raiz)

    assert resultado.estado == "ok", resultado.detalle
    assert "validación: 1 validados automáticamente y 2 pendientes de revisión (1 por fallo)" in resultado.detalle
    assert "motivo" not in resultado.detalle


def test_si_la_validacion_no_termina_la_espera_se_agota(raiz: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _con_modelo([{"requisitos": [_propuesta("SINT comprobacion")]}, {"requisitos": []}], CON_VALIDACION)

    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))

    def solo_extrae(_: float) -> None:
        drenar(contenedor, etapas={"lectura", "extraccion"})
        contexto.espera_s = 0.0

    monkeypatch.setattr(time, "sleep", solo_extrae)

    resultado = _comprobar_extraccion(contenedor, raiz, contexto)

    assert (resultado.estado, resultado.detalle) == ("falla", "la ejecución no terminó al agotarse la espera")


def test_sin_propuestas_la_rutina_de_extraccion_lo_dice(raiz: Path, worker: Callable[[Contenedor], None]) -> None:
    contenedor = _con_modelo([{"requisitos": []}, {"requisitos": []}])
    worker(contenedor)

    resultado = _comprobar_extraccion(contenedor, raiz)

    assert resultado.estado == "ok"
    assert "0 propuestas" in resultado.detalle
    assert resultado.detalle.endswith("Verificadas por página: ninguno")


def test_la_rutina_de_extraccion_nombra_las_paginas_rechazadas(
    raiz: Path, worker: Callable[[Contenedor], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor = _con_modelo([{"requisitos": [_propuesta("SINT comprobacion")]}])
    completar = contenedor.cliente_modelo.completar_json

    def rechaza_la_segunda(peticion: PeticionModelo) -> RespuestaModelo:
        try:
            return completar(peticion)
        except FalloModelo as fallo:  # el simulado solo tiene una respuesta
            raise FalloModelo("rechazo", prompt_id=fallo.prompt_id, huella=fallo.huella) from fallo

    monkeypatch.setattr(contenedor.cliente_modelo, "completar_json", rechaza_la_segunda)
    worker(contenedor)

    resultado = _comprobar_extraccion(contenedor, raiz)

    assert resultado.estado == "ok", resultado.detalle
    assert "1 páginas sin extraer (rechazadas por el modelo): 2" in resultado.detalle


def test_una_extraccion_fallida_es_un_fallo_con_su_causa(raiz: Path, worker: Callable[[Contenedor], None]) -> None:
    contenedor = _con_modelo(["no es JSON"] * 8)
    worker(contenedor)

    resultado = _comprobar_extraccion(contenedor, raiz)

    assert resultado.estado == "falla"
    assert resultado.detalle.startswith("el documento quedó extraccion_fallida: modelo:")


def test_si_el_worker_no_corre_la_espera_se_agota(raiz: Path) -> None:
    contenedor = _con_modelo([])
    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor), espera_s=0.0)

    resultado = _comprobar_extraccion(contenedor, raiz, contexto)

    assert (resultado.estado, resultado.detalle) == ("falla", "el documento sigue en_cola al agotarse la espera")


def test_una_fila_que_cita_otra_inexistente_es_un_fallo(contenedor: Contenedor, raiz: Path) -> None:
    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))
    tabla = "| S1-06-extraccion | S1-06 | administración | El mismo pliego de S9-99 | a | b |\n"

    (resultado,) = comprobar(leer_filas(tabla), contexto)

    assert (resultado.estado, resultado.detalle) == ("falla", "la tabla no tiene la fila S9-99")


# --- S1-09a y S1-11b (change `valorar-requisitos`, evaluación local del PR #76) -------------------------------------

EMPRESA = "SINT-empresa"
ENTORNO_EMPRESA = ENTORNO | {"SECOPILOT_CLAVE_SINT_A": "SINT-clave-a"}
FILA_REPOSITORIO = (
    f"| S1-09a-repositorio | S1-09a | empresa | {EMPRESA} | Cargar | 5 páginas leídas, 1 marcadas «requiere OCR» |\n"
)
FILA_VALORACION = "| S1-11b-valoracion | S1-11b | empresa | Los documentos de S1-09a-repositorio | Postular | - |\n"
TEXTO_PLIEGO = "SINT certificado de existencia y representación legal. SINT experiencia en contratos de software"
EXISTENCIA = {
    "texto_literal": "SINT certificado de existencia y representación legal",
    "pagina": 1,
    "tipo": "habilitante",
    "categoria": "documental",
}
EXPERIENCIA = {
    "texto_literal": "SINT experiencia en contratos de software",
    "pagina": 1,
    "tipo": "habilitante",
    "categoria": "experiencia",
}


@pytest.fixture
def raiz_empresa(raiz: Path) -> Path:
    carpeta = raiz / EMPRESA
    carpeta.mkdir()
    (carpeta / "SINT-b-experiencia.pdf").write_bytes(pliego_sint(paginas=3, texto="SINT B", paginas_sin_texto=[2]))
    (carpeta / "SINT-a-existencia.pdf").write_bytes(pliego_sint(paginas=2, texto="SINT A"))
    (carpeta / "notas.txt").write_text("no es un PDF", encoding="utf-8")
    (raiz / RELATIVO).write_bytes(pliego_sint(texto=TEXTO_PLIEGO))
    return raiz


def _con_empresa(contenedor: Contenedor) -> Contenedor:
    contenedor.crear_cuenta("SINT-A", "SINT-clave-a", "empresa", empresa_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    return contenedor


def _comprobar_filas(
    contenedor: Contenedor, raiz: Path, filas: str, contexto: Contexto | None = None
) -> list[modulo.Resultado]:
    contexto = contexto or Contexto(raiz, ENTORNO_EMPRESA, _fabrica_cliente(contenedor))
    resultados = comprobar(leer_filas(TABLA + FILA_EXTRACCION + filas), contexto)
    contexto.cerrar()
    return resultados


def test_los_documentos_de_otra_fila_son_su_archivo_aunque_esta_cite_a_una_tercera() -> None:
    filas = leer_filas(
        "| A | a | p | `carpeta/SINT` | o | e |\n"
        "| B | b | p | El mismo pliego de A | o | e |\n"
        "| C | c | p | Los documentos de B, con el embebedor real | o | e |\n"
    )

    assert modulo._con_archivo(filas[2], filas).archivo == "carpeta/SINT"


def test_una_carpeta_da_sus_pdf_por_orden_de_nombre(raiz_empresa: Path) -> None:
    contexto = Contexto(raiz_empresa, ENTORNO, lambda: httpx.Client())

    assert [p.name for p in contexto.archivos(EMPRESA)] == ["SINT-a-existencia.pdf", "SINT-b-experiencia.pdf"]
    assert [p.name for p in contexto.archivos(RELATIVO)] == ["SINT-pliego.pdf"]


@pytest.mark.parametrize(
    ("relativo", "mensaje"),
    [
        ("CO1.RPL.4734927/<por completar>", "la columna «Archivo» de la fila está por completar"),
        ("vacia", "la carpeta de la fila no tiene ningún PDF"),
        ("no-existe", "el archivo de la fila no existe bajo la carpeta indicada"),
        ("..", "el archivo de la fila sale de la carpeta indicada"),
    ],
)
def test_una_carpeta_por_completar_vacia_ausente_o_fuera_es_un_fallo(raiz: Path, relativo: str, mensaje: str) -> None:
    (raiz / "vacia").mkdir()
    contexto = Contexto(raiz, ENTORNO, lambda: httpx.Client())

    with pytest.raises(ComprobacionFallida, match=mensaje):
        contexto.archivos(relativo)


def test_la_rutina_del_repositorio_cuenta_paginas_y_ocr_y_reconoce_lo_ya_cargado(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _con_empresa(_con_modelo([], frozenset({"lectura", "indexacion"})))
    worker(contenedor)

    primera = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO)[-1]
    segunda = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO)[-1]

    assert primera.estado == "ok", primera.detalle
    assert primera.detalle.startswith("2 documentos; 5 páginas leídas, 1 marcadas «requiere OCR»; ")
    assert primera.detalle.endswith("; 0 ya estaban en el repositorio")
    assert (segunda.estado, segunda.detalle.endswith("2 ya estaban en el repositorio")) == ("ok", True)


def test_la_rutina_del_repositorio_falla_si_las_paginas_no_son_las_esperadas(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _con_empresa(_con_modelo([], frozenset({"lectura", "indexacion"})))
    worker(contenedor)
    fila = FILA_REPOSITORIO.replace("5 páginas", "23 páginas").replace("1 marcadas", "2 marcadas")

    resultado = _comprobar_filas(contenedor, raiz_empresa, fila)[-1]

    assert resultado.estado == "falla"
    assert resultado.detalle.startswith("se esperaban 23 páginas leídas, 2 marcadas: 2 documentos; 5 páginas leídas")


def test_sin_indexacion_la_espera_del_repositorio_se_agota(raiz_empresa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    contenedor = _con_empresa(_con_modelo([], frozenset({"lectura"})))

    contexto = Contexto(raiz_empresa, ENTORNO_EMPRESA, _fabrica_cliente(contenedor))

    def solo_lee(_: float) -> None:
        drenar(contenedor, etapas={"lectura"})
        contexto.espera_s = 0.0

    monkeypatch.setattr(time, "sleep", solo_lee)

    resultado = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO, contexto)[-1]

    assert (resultado.estado, resultado.detalle) == (
        "falla",
        "los documentos no quedaron indexados al agotarse la espera",
    )


TODAS = frozenset({"lectura", "extraccion", "validacion", "indexacion", "valoracion"})


def _con_pliego_valorable(extra: list[dict[str, Any]] | None = None) -> Contenedor:
    respalda = {"respalda": True, "motivo": "SINT motivo"}
    return _con_empresa(
        _con_modelo([{"requisitos": [EXISTENCIA, EXPERIENCIA, *(extra or [])]}, respalda, respalda], TODAS)
    )


def test_la_rutina_de_valoracion_publica_postula_y_resume_los_dos_requisitos_sin_texto(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _con_pliego_valorable()
    worker(contenedor)

    resultado = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)[-1]

    assert resultado.estado == "ok", resultado.detalle
    assert resultado.detalle.startswith("existencia (documental, p. 1): ")
    assert "; experiencia (experiencia, p. 1): " in resultado.detalle
    assert "cita de la evidencia verificada: no" in resultado.detalle
    assert resultado.detalle.endswith(
        "2 documentos vinculados; licitación publicada ahora; postulación confirmada ahora"
    )
    assert "SINT" not in resultado.detalle


def test_repetir_la_valoracion_no_vuelve_a_publicar_ni_a_confirmar(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _con_pliego_valorable()
    worker(contenedor)
    _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)

    resultados = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)

    assert {r.fila.id: r.estado for r in resultados} == {
        "S1-04-sha": "ok",
        "S1-05-lectura": "sin rutina",
        "S1-06-extraccion": "ok",
        "S1-09a-repositorio": "ok",
        "S1-11b-valoracion": "ok",
    }
    assert "ya estaba adjunto (licitación publicada)" in resultados[0].detalle
    assert resultados[-1].detalle.endswith("licitación ya estaba publicada; la postulación ya estaba enviada")


def test_sin_requisito_de_existencia_la_valoracion_lo_dice(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    sin_existencia = {**EXISTENCIA, "texto_literal": "SINT certificado de existencia"}
    respalda = {"respalda": True, "motivo": "SINT motivo"}
    contenedor = _con_empresa(_con_modelo([{"requisitos": [sin_existencia, EXPERIENCIA]}, respalda, respalda], TODAS))
    worker(contenedor)

    resultado = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)[-1]

    assert (resultado.estado, resultado.detalle) == (
        "falla",
        "la licitación no tiene un requisito de existencia y representación legal",
    )


def test_sin_requisito_de_experiencia_la_valoracion_lo_dice(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    sin_experiencia = {**EXPERIENCIA, "categoria": "tecnica"}
    respalda = {"respalda": True, "motivo": "SINT motivo"}
    contenedor = _con_empresa(_con_modelo([{"requisitos": [EXISTENCIA, sin_experiencia]}, respalda, respalda], TODAS))
    worker(contenedor)

    resultado = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)[-1]

    assert (resultado.estado, resultado.detalle) == (
        "falla",
        "la licitación no tiene un requisito de la categoría experiencia",
    )


def test_la_valoracion_sin_la_fila_del_pliego_es_un_fallo(contenedor: Contenedor, raiz_empresa: Path) -> None:
    contexto = Contexto(raiz_empresa, ENTORNO_EMPRESA, _fabrica_cliente(contenedor))

    resultados = comprobar(leer_filas(FILA_REPOSITORIO + FILA_VALORACION), contexto)

    assert (resultados[-1].estado, resultados[-1].detalle) == ("falla", "la tabla no tiene la fila S1-06-extraccion")


def test_si_el_analisis_no_termina_la_espera_de_resultados_se_agota(
    raiz_empresa: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor = _con_pliego_valorable()
    sin_valorar = set(TODAS - {"valoracion"})

    def sin_valoracion(_: float) -> None:
        drenar(contenedor, etapas=sin_valorar)

    monkeypatch.setattr(time, "sleep", sin_valoracion)
    monkeypatch.setattr(modulo, "_esperar_resultados", _sin_espera(modulo._esperar_resultados))

    resultado = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION)[-1]

    assert (resultado.estado, resultado.detalle) == ("falla", "el análisis no terminó al agotarse la espera")


def _sin_espera(original: Callable[..., Any]) -> Callable[..., Any]:
    """La espera de resultados con el límite ya agotado; las esperas anteriores conservan el suyo."""

    def envuelta(contexto: Contexto, *argumentos: Any) -> Any:
        contexto.espera_s = 0.0
        return original(contexto, *argumentos)

    return envuelta


@pytest.mark.scenario("pruebas-pendientes-s1:espera-agotada-en-segundos")
def test_una_ejecucion_que_no_termina_falla_al_agotarse_la_espera_fijada(raiz: Path) -> None:
    contenedor = _con_modelo([{"requisitos": [_propuesta("SINT comprobacion")]}, {"requisitos": []}], CON_VALIDACION)
    sin_worker = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor), espera_s=0.0)
    _comprobar_extraccion(contenedor, raiz, sin_worker)  # adjunta el pliego
    drenar(contenedor, etapas={"lectura", "extraccion"})  # la validación se queda en cola: la ejecución no termina
    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor), espera_s=0.2, intervalo_s=0.01)

    inicio = time.monotonic()
    resultado = _comprobar_extraccion(contenedor, raiz, contexto)
    duracion = time.monotonic() - inicio

    assert (resultado.estado, resultado.detalle) == ("falla", "la ejecución no terminó al agotarse la espera")
    assert 0.2 <= duracion < 2


def test_sin_fijarlas_la_espera_y_el_intervalo_son_los_del_pliego_largo(raiz: Path) -> None:
    contexto = Contexto(raiz, ENTORNO, lambda: httpx.Client())

    assert (contexto.espera_s, contexto.intervalo_s) == (3600.0, 5.0)


@pytest.mark.parametrize(
    ("paginas", "texto"),
    [
        (None, "páginas sin extraer: sin dato"),
        ([], "páginas sin extraer: ninguna"),
        ([2, 5], "2 páginas sin extraer (rechazadas por el modelo): 2, 5"),
    ],
)
def test_las_paginas_sin_extraer_se_informan_siempre(paginas: list[int] | None, texto: str) -> None:
    assert modulo._paginas_sin_extraer(paginas) == texto


def test_la_rutina_de_zip_informa_de_cada_zip_en_los_dos_origenes_sin_nombres_internos(
    contenedor: Contenedor, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor.crear_cuenta("SINT-A", "SINT-clave-a", "empresa", empresa_id=uuid4())
    carpeta = tmp_path / CODIGO / "1-Pliegos"
    carpeta.mkdir(parents=True)
    interno = zip_sint({"SINT-secreto.pdf": pliego_sint(1, "SINT anidado")})
    (carpeta / "SINT-a.zip").write_bytes(zip_sint({"SINT-n.zip": interno, "SINT-x.rar": b"SINT", "desktop.ini": b"x"}))
    (carpeta / "SINT-b.zip").write_bytes(zip_sint({"SINT-y.xls": b"SINT"}))
    celda = f"{CODIGO}/1-Pliegos/SINT-a.zip` y `{CODIGO}/1-Pliegos/SINT-b.zip"
    fila = modulo.Fila("S2-02-zip", "S2-02", "administración", celda, "-", "-")
    monkeypatch.setattr(time, "sleep", lambda _: drenar(contenedor))
    contexto = Contexto(tmp_path, ENTORNO_EMPRESA, _fabrica_cliente(contenedor))

    (resultado,) = comprobar([fila], contexto)

    assert resultado.estado == "ok", resultado.detalle
    for origen in ("licitación", "repositorio"):
        assert (
            f"SINT-a.zip ({origen}): 1 documentos (1 de ZIP anidados); rechazados: 1 formato_no_admitido; "
            "todos con su ruta interna: sí"
        ) in resultado.detalle
        assert f"SINT-b.zip ({origen}): 0 documentos (0 de ZIP anidados)" in resultado.detalle
    assert "secreto" not in resultado.detalle
    repetida = comprobar([fila], contexto)[0]
    assert repetida.detalle == resultado.detalle, "repetirla reconoce los ZIP que ya estaban"


def test_un_zip_ilegible_es_un_fallo_de_la_fila(
    contenedor: Contenedor, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / CODIGO).mkdir()
    (tmp_path / CODIGO / "SINT-roto.zip").write_bytes(zip_corrupto())
    fila = modulo.Fila("S2-02-zip", "S2-02", "administración", f"{CODIGO}/SINT-roto.zip", "-", "-")
    monkeypatch.setattr(time, "sleep", lambda _: drenar(contenedor))

    (resultado,) = comprobar([fila], Contexto(tmp_path, ENTORNO, _fabrica_cliente(contenedor)))

    assert (resultado.estado, resultado.detalle) == ("falla", "el ZIP quedó error_lectura: lectura:zip_ilegible")


ESCANEADO = f"{CODIGO}/1-Pliegos/SINT-escaneado.pdf"
FILA_CALIDAD = (
    f"| S2-04c-calidad | S2-04c | administración | El pliego de S1-04-sha y, desde S2-04, `{ESCANEADO}` "
    "| Esperar la lectura | - |\n"
)


def _comprobar_calidad(contenedor: Contenedor, raiz: Path, contexto: Contexto | None = None) -> modulo.Resultado:
    contexto = contexto or Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))
    return comprobar(leer_filas(TABLA + FILA_CALIDAD), contexto)[-1]


@pytest.fixture
def raiz_calidad(raiz: Path) -> Path:
    (raiz / RELATIVO).write_bytes(pliego_sint(3, "SINT comprobacion", paginas_degradadas=[2]))
    (raiz / ESCANEADO).write_bytes(pliego_sint(1, paginas_sin_texto=[1]))
    return raiz


def test_la_rutina_de_calidad_informa_por_documento_sin_esperar_la_extraccion(
    raiz_calidad: Path, worker: Callable[[Contenedor], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor = _con_modelo([])  # sin respuestas: la rutina no necesita la extracción
    monkeypatch.setattr(time, "sleep", lambda _: drenar(contenedor, etapas={"lectura"}))

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "ok", resultado.detalle
    assert resultado.detalle == (
        "SINT-pliego.pdf: 3 páginas; calidad mínima 0.304, mediana 1.000; bajo el umbral: p. 2. "
        "SINT-escaneado.pdf: 1 páginas; sin calidad en ninguna página"
    )
    assert "comprobacion" not in resultado.detalle


def test_la_rutina_de_calidad_cuenta_las_paginas_sin_calidad_y_dice_si_ninguna_baja(
    raiz_calidad: Path, worker: Callable[[Contenedor], None]
) -> None:
    (raiz_calidad / RELATIVO).write_bytes(pliego_sint(2, "SINT comprobacion", paginas_sin_texto=[2]))
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "ok", resultado.detalle
    assert "calidad mínima 1.000, mediana 1.000; bajo el umbral: ninguna; sin calidad: 1" in resultado.detalle


def test_un_archivo_que_falla_no_quita_los_datos_del_otro(
    raiz_calidad: Path, worker: Callable[[Contenedor], None]
) -> None:
    (raiz_calidad / ESCANEADO).unlink()
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "falla"
    assert "bajo el umbral: p. 2" in resultado.detalle
    assert "SINT-escaneado.pdf: el archivo de la fila no existe" in resultado.detalle


def test_en_una_pasada_completa_el_archivo_que_ya_no_se_puede_adjuntar_no_hace_fallar_la_fila(
    raiz_empresa: Path, worker: Callable[[Contenedor], None]
) -> None:
    (raiz_empresa / ESCANEADO).write_bytes(pliego_sint(1, paginas_sin_texto=[1]))
    contenedor = _con_pliego_valorable()
    worker(contenedor)

    resultados = _comprobar_filas(contenedor, raiz_empresa, FILA_REPOSITORIO + FILA_VALORACION + FILA_CALIDAD)

    valoracion, calidad = resultados[-2:]
    assert valoracion.estado == "ok", valoracion.detalle
    assert calidad.estado == "ok", calidad.detalle
    assert calidad.detalle.startswith("SINT-pliego.pdf: ")
    assert "calidad mínima" in calidad.detalle
    assert calidad.detalle.endswith("SINT-escaneado.pdf: la licitación está publicada y no tiene el archivo")


def test_una_licitacion_publicada_sin_el_pliego_si_es_un_fallo(
    raiz_calidad: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)
    _comprobar_calidad(contenedor, raiz_calidad)
    (licitacion,) = contenedor.licitaciones.listar(owner_id=OWNER_ADMINISTRACION)
    assert publicar_en_almacen(contenedor, licitacion.id, datetime(2026, 12, 23, tzinfo=UTC))
    (raiz_calidad / RELATIVO).write_bytes(pliego_sint(1, "SINT otro pliego"))

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "falla"
    assert "SINT-pliego.pdf: la licitación está publicada y no tiene el archivo" in resultado.detalle


def test_un_documento_que_no_se_puede_leer_es_un_fallo_con_su_causa(
    raiz_calidad: Path, worker: Callable[[Contenedor], None]
) -> None:
    (raiz_calidad / ESCANEADO).write_bytes(pdf_ilegible())
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "falla"
    assert "lectura:pdf_ilegible" in resultado.detalle


def test_si_la_lectura_no_termina_la_rutina_de_calidad_agota_la_espera(raiz_calidad: Path) -> None:
    contenedor = _con_modelo([])
    contexto = Contexto(raiz_calidad, ENTORNO, _fabrica_cliente(contenedor), espera_s=0)

    resultado = _comprobar_calidad(contenedor, raiz_calidad, contexto)

    assert resultado.estado == "falla"
    assert "al agotarse la espera" in resultado.detalle


def test_una_lectura_anterior_a_la_calidad_se_dice(
    raiz_calidad: Path, worker: Callable[[Contenedor], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)
    resumenes = contenedor.bloques.resumenes
    monkeypatch.setattr(
        contenedor.bloques,
        "resumenes",
        lambda *a, **k: {i: replace(r, calidades=None) for i, r in resumenes(*a, **k).items()},
    )

    resultado = _comprobar_calidad(contenedor, raiz_calidad)

    assert resultado.estado == "falla"
    assert "anterior a la calidad" in resultado.detalle


def test_una_fila_de_calidad_sin_la_referencia_al_pliego_es_un_fallo(contenedor: Contenedor, raiz: Path) -> None:
    fila = modulo.Fila("S2-04c-calidad", "S2-04c", "administración", RELATIVO, "-", "-")

    (resultado,) = comprobar([fila], Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor)))

    assert (resultado.estado, resultado.detalle) == (
        "falla",
        "la columna «Archivo» de la fila no tiene la forma esperada",
    )


def test_la_fila_de_calidad_de_la_tabla_real_tiene_la_forma_que_lee_la_rutina() -> None:
    texto = (Path(__file__).resolve().parents[3] / "eval" / "comprobaciones-locales.md").read_text(encoding="utf-8")

    (fila,) = [f for f in leer_filas(texto) if f.id == "S2-04c-calidad"]

    assert modulo.PLIEGO_Y_OTRO.fullmatch(fila.archivo) is not None


def _fila_formatos(raiz: Path) -> str:
    carpeta = Path(RELATIVO).parts[0]
    archivos = {"SINT-a.docx": docx_sint(), "SINT-b.xlsx": xlsx_sint(), "Index.html": pagina_proceso_sint()}
    for nombre, contenido in archivos.items():
        (raiz / carpeta / nombre).write_bytes(contenido)
    a, b, c = (f"{carpeta}/{nombre}" for nombre in archivos)
    return f"| S2-03-formatos | S2-03 | administración | `{a}`, `{b}` y `{c}` | Adjuntar y pedir los bloques | - |\n"


def test_la_rutina_de_formatos_cuenta_los_bloques_por_tipo_y_los_sin_localizador(
    raiz: Path, worker: Callable[[Contenedor], None]
) -> None:
    fila = _fila_formatos(raiz)
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = comprobar(leer_filas(TABLA + fila), Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor)))[-1]

    assert resultado.estado == "ok", resultado.detalle
    assert resultado.detalle.startswith("SINT-a.docx: bloques: 1 encabezado, 4 fila_tabla, 3 nota, 4 texto; ")
    assert resultado.detalle.count("sin localizador: 0") == 3
    assert "4 pregunta" in resultado.detalle
    assert "computador" not in resultado.detalle


def test_un_archivo_de_formatos_que_falta_hace_fallar_la_fila_sin_quitar_los_demas(
    raiz: Path, worker: Callable[[Contenedor], None]
) -> None:
    fila = _fila_formatos(raiz)
    (raiz / Path(RELATIVO).parts[0] / "SINT-b.xlsx").unlink()
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = comprobar(leer_filas(TABLA + fila), Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor)))[-1]

    assert resultado.estado == "falla"
    assert "SINT-b.xlsx: el archivo de la fila no existe" in resultado.detalle
    assert "4 pregunta" in resultado.detalle


def test_la_fila_de_formatos_de_la_tabla_real_tiene_la_forma_que_lee_la_rutina() -> None:
    texto = (RAIZ / "eval" / "comprobaciones-locales.md").read_text(encoding="utf-8")
    (fila,) = [f for f in leer_filas(texto) if f.id == "S2-03-formatos"]

    assert [Path(r).suffix for r in modulo._rutas_de_la_celda(fila.archivo)] == [".docx", ".xlsx", ".html"]


COMPROBACIONES_SINT = """| # | Archivo | Página | Tipo | Debe aparecer | Junto a |
|---|---|---|---|---|---|
| 1 | SINT-pliego.pdf | 1 | norma | `SINT Ley 80` | — |
| 2 | SINT-pliego.pdf | 2 | asociación en tabla | `1,74` | `SINT-MC-032` |
| 3 | SINT-pliego.pdf | 2 | umbral | `SINT 43 %` | — |
| 4 | SINT-otro.pdf | 1 | umbral | `SINT ajeno` | — |
"""
FILA_OCR = f"| S2-04-ocr | S2-04 | administración | `{RELATIVO}` | Adjuntar y esperar | - |\n"


def _escaneado_sint(raiz: Path) -> None:
    pdf = pliego_sint(
        2,
        paginas_sin_texto=(1, 2),
        texto_ocr={1: "SINT  ley 80 de la contratacion"},
        tablas_ocr={2: "<table><tr><td>SINT-MC-032</td><td>1,74</td></tr></table>"},
    )
    (raiz / RELATIVO).write_bytes(pdf)


def _comprobar_ocr(raiz: Path, contenedor: Contenedor) -> modulo.Resultado:
    return comprobar(leer_filas(TABLA + FILA_OCR), Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor)))[-1]


def test_la_rutina_de_ocr_informa_de_tiempos_calidad_y_aciertos_sin_texto(
    raiz: Path, worker: Callable[[Contenedor], None], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "comprobaciones.md").write_text(COMPROBACIONES_SINT, encoding="utf-8")
    monkeypatch.setattr(modulo, "COMPROBACIONES_OCR", tmp_path / "comprobaciones.md")
    _escaneado_sint(raiz)
    contenedor = Contenedor.en_memoria(etapas={"lectura"}, motor_ocr=MotorOcrDeterminista())
    contenedor.crear_cuenta("admin", "SINT-clave-admin", "administracion")
    worker(contenedor)

    resultado = _comprobar_ocr(raiz, contenedor)

    assert resultado.estado == "ok", resultado.detalle
    assert "2 páginas; OCR en 2 de 2; " in resultado.detalle
    assert "calidad por página: p. 1: 1.000, p. 2: " in resultado.detalle
    assert " s por página de OCR; 1 en paralelo; " in resultado.detalle
    assert "comprobaciones de S0-05: 2 de 3; fallan: 3; " in resultado.detalle
    assert "contratacion" not in resultado.detalle


def test_la_rutina_de_ocr_falla_si_el_worker_no_tiene_motor(raiz: Path, worker: Callable[[Contenedor], None]) -> None:
    _escaneado_sint(raiz)
    contenedor = _con_modelo([], frozenset({"lectura"}))
    worker(contenedor)

    resultado = _comprobar_ocr(raiz, contenedor)

    assert resultado.estado == "falla"
    assert "motor de OCR" in resultado.detalle


def test_la_rutina_de_ocr_con_la_licitacion_ya_publicada_dice_que_no_se_pudo_medir(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def publicada(*_: object) -> None:
        raise modulo.ArchivoNoAdjuntable("la licitación está publicada y no tiene el archivo")

    monkeypatch.setattr(modulo, "_adjuntar", publicada)
    contenedor = _con_modelo([], frozenset({"lectura"}))

    resultado = _comprobar_ocr(raiz, contenedor)

    assert resultado.estado == "ok", resultado.detalle
    assert "no se pudo medir" in resultado.detalle
    assert "sola sobre una base de datos nueva" in resultado.detalle


def test_las_comprobaciones_de_ocr_del_repositorio_tienen_las_del_archivo_de_la_fila() -> None:
    texto = (RAIZ / "eval" / "comprobaciones-locales.md").read_text(encoding="utf-8")
    (fila,) = [f for f in leer_filas(texto) if f.id == "S2-04-ocr"]
    archivo = Path(modulo._ruta_de_ocr(fila.archivo))

    assert archivo.name == "FIJACION DE INDICADORES.pdf"
    # 9 del spike S0-05 y 17 de celda e identificador de EBI-135 (filas 16 a 32).
    assert len(modulo._comprobaciones_de(archivo.name)) == 26


def _comprobaciones_de_tabla(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *filas: str) -> None:
    tabla = "| # | Archivo | Página | Tipo | Debe aparecer | Junto a |\n|---|---|---|---|---|---|\n"
    (tmp_path / "comprobaciones.md").write_text(tabla + "\n".join(filas) + "\n", encoding="utf-8")
    monkeypatch.setattr(modulo, "COMPROBACIONES_OCR", tmp_path / "comprobaciones.md")


def _bloque_sint(texto: str, pares: str | None = None, pagina: int = 1) -> Bloque:
    return Bloque(
        id=uuid4(),
        documento_id=uuid4(),
        pagina=pagina,
        orden=0,
        tipo=TipoBloque.fila_tabla,
        texto=texto,
        caja=None,
        localizador=f"p. {pagina}",
        seccion=None,
        texto_extraccion=pares,
    )


def test_las_celdas_se_buscan_en_los_pares_de_su_fila(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _comprobaciones_de_tabla(
        tmp_path,
        monkeypatch,
        "| 1 | SINT-a.pdf | 1 | celda | `Liquidez: 1,7` | `SINT-MC-032` |",
        "| 2 | SINT-a.pdf | 1 | celda | `Liquidez: 1,7` | `SINT-MC-033` |",  # es de otra fila
        "| 3 | SINT-a.pdf | 1 | celda | `Deuda: 4` | `SINT-MC-032` |",  # «40» no es «4»
    )
    bloques = [
        _bloque_sint("SINT-MC-032 | 1,7 | 40", "Proceso: SINT-MC-032 | Liquidez: 1,7 | Deuda: 40"),
        _bloque_sint("SINT-MC-033 | 2", "Proceso: SINT-MC-033 | Liquidez: 2"),
    ]

    resumen = modulo._resumen_aciertos("SINT-a.pdf", bloques)

    assert "de celda: 1 de 3; fallan: 2, 3" in resumen


def test_un_identificador_va_en_el_mismo_bloque_que_su_nombre(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _comprobaciones_de_tabla(
        tmp_path,
        monkeypatch,
        "| 1 | SINT-a.pdf | 1 | identificador | `900.1` | `SINT NIT` |",
        "| 2 | SINT-a.pdf | 1 | identificador | `900.2` | `SINT NIT` |",
        "| 3 | SINT-a.pdf | 1 | identificador | `900.2` | — |",  # como la n.º 14 de S0-05
    )
    bloques = [_bloque_sint("SINT NIT 900.1"), _bloque_sint("SINT otro 900.2")]

    resumen = modulo._resumen_aciertos("SINT-a.pdf", bloques)

    assert "comprobaciones de S0-05: 1 de 1; fallan: ninguna" in resumen
    assert "de identificador: 1 de 2; fallan: 2" in resumen


def test_las_tildes_no_hacen_fallar_y_se_cuentan_aparte(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _comprobaciones_de_tabla(
        tmp_path,
        monkeypatch,
        "| 1 | SINT-a.pdf | 1 | norma | `SINT articulo` | — |",
        "| 2 | SINT-a.pdf | 1 | celda | `Mínimo: 1` | `SINT fila` |",
        "| 3 | SINT-a.pdf | 1 | norma | `SINT año` | — |",  # la eñe no es una tilde
    )
    bloques = [_bloque_sint("SINT artículo"), _bloque_sint("SINT fila | 1", "Minimo: 1"), _bloque_sint("SINT ano")]

    resumen = modulo._resumen_aciertos("SINT-a.pdf", bloques)

    assert "comprobaciones de S0-05: 1 de 2; fallan: 3" in resumen
    assert "de celda: 1 de 1; fallan: ninguna" in resumen
    assert "solo sin tildes: 1, 2" in resumen


CARPETA_SINT = f"{CODIGO}/1-Pliegos"
FILA_CLASIFICACION = (
    f"| S2-05-clasificacion | S2-05 | administración | Los 2 archivos de `{CARPETA_SINT}/` (1 PDF e `Index.html`) "
    "| Adjuntar y esperar | `SINT-pliego.pdf`: pliego, definitivo; `Index.html`: cuestionario. Se informa el resto |\n"
)


def _por_nombre(respuestas: dict[str, dict[str, Any] | str]) -> Contenedor:
    """Un contenedor que clasifica cada archivo según su nombre y nada más."""

    class PorNombre(ClienteSimulado):
        def completar(self, peticion: PeticionModelo, intento: int = 0) -> Any:
            (nombre,) = [n for n in respuestas if f"\n{n}\n" in peticion.mensajes[0].contenido]
            return ClienteSimulado([respuestas[nombre]]).completar(peticion, intento)

    contenedor = Contenedor.en_memoria(etapas={"lectura", "clasificacion"})
    contenedor.cliente_modelo = ClienteValidado(
        PorNombre([]), concurrencia_max=1, precios=RAIZ / "prompts/precios.yaml"
    )
    contenedor.crear_cuenta("admin", "SINT-clave-admin", "administracion")
    return contenedor


def _rol(rol: str | None, version: str | None = "unica") -> dict[str, Any]:
    return {"rol": rol, "version": version, "categorias": [], "motivo": "SINT"}


def _comprobar_clasificacion(raiz: Path, contenedor: Contenedor) -> modulo.Resultado:
    contexto = Contexto(raiz, ENTORNO, _fabrica_cliente(contenedor))
    return comprobar(leer_filas(TABLA + FILA_CLASIFICACION), contexto)[-1]


@pytest.fixture
def raiz_clasificacion(raiz: Path) -> Path:
    (raiz / CARPETA_SINT / "Index.html").write_bytes(pagina_proceso_sint())
    return raiz


def test_la_rutina_de_clasificacion_informa_del_rol_y_la_version_de_cada_archivo(
    raiz_clasificacion: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _por_nombre({"SINT-pliego.pdf": _rol("pliego", "definitivo"), "Index.html": _rol("cuestionario")})
    worker(contenedor)

    resultado = _comprobar_clasificacion(raiz_clasificacion, contenedor)

    assert resultado.estado == "ok", resultado.detalle
    assert resultado.detalle == (
        "2 archivos; Index.html: cuestionario, unica; SINT-pliego.pdf: pliego, definitivo; como se esperaba: 2 de 2"
    )


def test_la_rutina_de_clasificacion_falla_si_un_archivo_esperado_no_coincide(
    raiz_clasificacion: Path, worker: Callable[[Contenedor], None]
) -> None:
    contenedor = _por_nombre({"SINT-pliego.pdf": _rol("pliego", "proyecto"), "Index.html": _rol(None, None)})
    worker(contenedor)

    resultado = _comprobar_clasificacion(raiz_clasificacion, contenedor)

    assert resultado.estado == "falla"
    assert "Index.html: sin rol (sin_clasificar: clasificacion:informacion_insuficiente)" in resultado.detalle
    assert resultado.detalle.endswith("como se esperaba: 0 de 2; no coinciden: SINT-pliego.pdf, Index.html")


def test_la_rutina_de_clasificacion_falla_con_un_archivo_sin_rol_que_la_fila_no_nombra(
    raiz_clasificacion: Path, worker: Callable[[Contenedor], None]
) -> None:
    (raiz_clasificacion / CARPETA_SINT / "SINT-otro.pdf").write_bytes(pliego_sint(1, "SINT otro archivo"))
    contenedor = _por_nombre(
        {
            "SINT-pliego.pdf": _rol("pliego", "definitivo"),
            "Index.html": _rol("cuestionario"),
            "SINT-otro.pdf": _rol(None, None),
        }
    )
    worker(contenedor)

    resultado = _comprobar_clasificacion(raiz_clasificacion, contenedor)

    assert resultado.estado == "falla"
    assert "SINT-otro.pdf: sin rol (sin_clasificar" in resultado.detalle
    assert resultado.detalle.endswith("como se esperaba: 2 de 2")


def test_la_rutina_de_clasificacion_agota_la_espera(raiz_clasificacion: Path) -> None:
    contenedor = _por_nombre({})
    contexto = Contexto(raiz_clasificacion, ENTORNO, _fabrica_cliente(contenedor), espera_s=0)

    resultado = comprobar(leer_filas(TABLA + FILA_CLASIFICACION), contexto)[-1]

    assert resultado.estado == "falla"
    assert "al agotarse la espera" in resultado.detalle


def test_la_fila_de_clasificacion_de_la_tabla_real_tiene_la_forma_que_lee_la_rutina() -> None:
    texto = (RAIZ / "eval" / "comprobaciones-locales.md").read_text(encoding="utf-8")
    (fila,) = [f for f in leer_filas(texto) if f.id == "S2-05-clasificacion"]

    carpeta = modulo.CARPETA_DE_LA_CELDA.search(fila.archivo)
    assert carpeta is not None
    assert carpeta[1] == "CO1.NTC.10633812/1-Pliegos"
    esperados = modulo.CLASIFICACION_DE_LA_CELDA.findall(fila.esperado)
    assert [(rol, version) for _, rol, version in esperados] == [
        ("pliego", "proyecto"),
        ("pliego", "definitivo"),
        ("cuestionario", ""),
    ]
