"""G3 «documentos» (EBI-101, change `detalle-licitacion`; FR-02, FR-05, FR-06, FR-28 y FR-30).

Sobre un borrador sembrado, la API entrega cada dato que muestra el detalle, las correcciones persisten como valor del
usuario y retirar deja el documento `retirado`. Agregar, reemplazar y reextraer solo comprueban la respuesta, con el
documento en proceso o procesado, y reintentar, que ya no está en lectura fallida: no hay grabaciones para lo que pida
después el worker. En una
licitación publicada, cada operación responde 409.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import create_engine, text

from secopilot.config import Config
from tests.e2e.conftest import Aplicacion
from tests.e2e.sembrado import BorradorSembrado, sembrar_borrador_documentos
from tests.fabricas.pdf import pliego_sint

CSRF = {"X-Requested-With": "secopilot-web"}
EN_MARCHA = {"en_cola", "en_procesamiento", "procesado"}
ESPERA_WORKER_S = 30
# En el orden de las claves foráneas: borrar los documentos arrastra bloques, lecturas, extracciones y rechazos.
LIMPIEZA = (
    "DELETE FROM trabajos WHERE ambito_id = :licitacion",
    "DELETE FROM documentos WHERE licitacion_id = :licitacion",
    "DELETE FROM licitaciones WHERE id = :licitacion",
)


@contextmanager
def _sesion(aplicacion: Aplicacion) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=aplicacion.url, headers=CSRF, timeout=30) as cliente:
        sesion = cliente.post("/api/v1/sesion", json={"usuario": "admin", "clave": aplicacion.claves["admin"]})
        assert sesion.status_code == 200, sesion.text
        yield cliente


def _borrar(config: Config, sembrada: BorradorSembrado) -> None:
    """La base es de toda la sesión de G3 y otras pruebas listan todas las licitaciones."""
    motor = create_engine(config.base_datos_url)
    with motor.begin() as conexion:
        for orden in LIMPIEZA:
            conexion.execute(text(orden), {"licitacion": str(sembrada.licitacion_id)})
    motor.dispose()


def _esperar_al_worker(cliente: httpx.Client, ruta: str) -> None:
    """Deja que el worker suelte los trabajos antes de borrar; si no termina, se borra igual."""
    limite = time.monotonic() + ESPERA_WORKER_S
    while time.monotonic() < limite:
        respuesta = cliente.get(f"{ruta}/avance")
        if respuesta.status_code != 200:
            return
        if not any(e["pendiente"] + e["en_curso"] for e in respuesta.json()["etapas"]):
            return
        time.sleep(1)


def _documentos(cliente: httpx.Client, ruta: str) -> dict[str, dict[str, Any]]:
    respuesta = cliente.get(f"{ruta}/documentos")
    assert respuesta.status_code == 200, respuesta.text
    return {d["id"]: d for d in respuesta.json()["elementos"]}


def _pdf(nombre: str, sembrada: BorradorSembrado) -> tuple[str, bytes, str]:
    return (nombre, pliego_sint(1, f"SINT {sembrada.codigo} {nombre}"), "application/pdf")


def _efectivos(documento: dict[str, Any]) -> tuple[Any, ...]:
    return tuple((documento[c] or {}).get("efectivo") for c in ("rol", "version", "vigencia"))


def test_documentos_datos_y_operaciones(aplicacion: Aplicacion) -> None:
    sembrada = sembrar_borrador_documentos(aplicacion.config)
    ids = {papel: str(documento_id) for papel, documento_id in sembrada.documentos.items()}
    ruta = f"/api/v1/licitaciones/{sembrada.licitacion_id}"
    try:
        with _sesion(aplicacion) as cliente:
            try:
                _comprobar_datos(cliente, ruta, ids)
                _comprobar_correcciones(cliente, ruta, ids)
                _comprobar_operaciones(cliente, ruta, ids, sembrada)
            finally:
                _esperar_al_worker(cliente, ruta)
    finally:
        _borrar(aplicacion.config, sembrada)


def _comprobar_datos(cliente: httpx.Client, ruta: str, ids: dict[str, str]) -> None:
    documentos = _documentos(cliente, ruta)
    assert set(documentos) == set(ids.values())
    por_papel = {papel: documentos[documento_id] for papel, documento_id in ids.items()}
    assert {papel: _efectivos(d) for papel, d in por_papel.items()} == {
        "definitivo": ("pliego", "definitivo", "vigente"),
        "proyecto": ("pliego", "proyecto", "sustituido"),
        "zip": (None, None, None),
        "desde_zip": ("anexo_tecnico", "proyecto", "vigente"),
        "deficiente": ("anexo_tecnico", "proyecto", "vigente"),
        "fallido": (None, None, None),
        "adenda": ("adenda", "unica", "vigente"),
        "sin_clasificar": (None, None, None),
    }
    assert por_papel["definitivo"]["categorias"]["efectivo"] == ["juridica", "financiera", "experiencia"]
    assert por_papel["definitivo"]["calidad"] == 0.98
    assert por_papel["desde_zip"]["nombre"] == "SINT-anexos.zip/SINT-anexo-tecnico-1.pdf"
    assert por_papel["desde_zip"]["origen_zip_id"] == ids["zip"]
    assert por_papel["desde_zip"]["ruta_interna"] == "SINT-anexo-tecnico-1.pdf"
    assert por_papel["zip"]["tipo_contenido"] == "zip"
    assert [(r["ruta_interna"], r["causa"]) for r in por_papel["zip"]["rechazados"]] == [
        ("SINT-formato.doc", "formato_no_admitido")
    ]
    assert por_papel["deficiente"]["calidad"] == 0.356
    assert por_papel["deficiente"]["paginas_lectura_deficiente"] == [2]
    assert (por_papel["fallido"]["estado"], por_papel["fallido"]["causa_fallo"]) == (
        "error_lectura",
        "lectura:pdf_ilegible",
    )
    assert por_papel["fallido"]["trabajo_fallido_id"]
    assert por_papel["sin_clasificar"]["estado"] == "sin_clasificar"
    assert por_papel["sin_clasificar"]["trabajo_fallido_id"]

    licitacion = cliente.get(ruta).json()
    ficha = licitacion["ficha"]
    for dato in ("nombre", "descripcion", "referencia", "entidad", "fase"):
        assert ficha[dato], dato
    assert datetime.fromisoformat(licitacion["fecha_cierre"]["efectivo"]) == datetime.fromisoformat(
        "2027-01-27T17:00:00-05:00"
    )
    assert Decimal(licitacion["presupuesto_oficial"]["efectivo"]) == Decimal("160000000")
    avisos = licitacion["avisos"]
    assert [(a["codigo"], a["detalle"]) for a in avisos] == [
        ("fuente_faltante_cuestionario", None),
        ("proponentes_plurales", None),
        ("versiones_ambiguas", {"rol": "anexo_tecnico"}),
    ]
    assert all(a["texto"] for a in avisos)


def _comprobar_correcciones(cliente: httpx.Client, ruta: str, ids: dict[str, str]) -> None:
    cierre = "2027-02-03T17:00:00-05:00"
    ficha = cliente.patch(ruta, json={"fecha_cierre": cierre, "presupuesto_oficial": "200000000"})
    assert ficha.status_code == 200, ficha.text
    licitacion = cliente.get(ruta).json()
    assert datetime.fromisoformat(licitacion["fecha_cierre"]["usuario"]) == datetime.fromisoformat(cierre)
    assert Decimal(licitacion["presupuesto_oficial"]["usuario"]) == Decimal("200000000")
    assert Decimal(licitacion["presupuesto_oficial"]["sistema"]) == Decimal("160000000")

    corregido = cliente.patch(f"{ruta}/documentos/{ids['proyecto']}", json={"version": "unica"})
    assert corregido.status_code == 200, corregido.text
    version = _documentos(cliente, ruta)[ids["proyecto"]]["version"]
    assert (version["sistema"], version["usuario"], version["efectivo"]) == ("proyecto", "unica", "unica")

    retirado = cliente.delete(f"{ruta}/documentos/{ids['deficiente']}")
    assert retirado.status_code == 200, retirado.text
    assert _documentos(cliente, ruta)[ids["deficiente"]]["vigencia"]["efectivo"] == "retirado"


def _comprobar_operaciones(cliente: httpx.Client, ruta: str, ids: dict[str, str], sembrada: BorradorSembrado) -> None:
    agregado = cliente.post(f"{ruta}/documentos", files=[("archivos", _pdf("SINT-nuevo.pdf", sembrada))])
    assert agregado.status_code == 201, agregado.text
    (nuevo,) = agregado.json()["guardados"]
    assert nuevo["estado"] in EN_MARCHA

    reemplazo = cliente.put(
        f"{ruta}/documentos/{ids['adenda']}", files=[("archivo", _pdf("SINT-adenda-2.pdf", sembrada))]
    )
    assert reemplazo.status_code == 201, reemplazo.text
    assert reemplazo.json()["estado"] in EN_MARCHA
    assert reemplazo.json()["reemplaza_a"] == ids["adenda"]
    anterior = _documentos(cliente, ruta)[ids["adenda"]]
    assert anterior["vigencia"]["efectivo"] == "retirado"
    assert anterior["reemplazado_por"] == reemplazo.json()["id"]

    trabajo_id = _documentos(cliente, ruta)[ids["fallido"]]["trabajo_fallido_id"]
    reintento = cliente.post(f"{ruta}/trabajos/{trabajo_id}/reintentar")
    assert reintento.status_code == 202, reintento.text
    # El worker puede haber avanzado ya: solo es seguro que dejó de estar en lectura fallida (el PDF se lee).
    assert _documentos(cliente, ruta)[ids["fallido"]]["estado"] != "error_lectura"

    reextraido = cliente.post(f"{ruta}/documentos/{ids['definitivo']}/reextraer")
    assert reextraido.status_code == 202, reextraido.text
    assert reextraido.json()["estado"] in EN_MARCHA
    assert reextraido.json()["revision"] == 2


def test_documentos_de_una_publicada_no_se_operan(aplicacion: Aplicacion) -> None:
    sembrada = sembrar_borrador_documentos(aplicacion.config, publicada=True)
    ids = {papel: str(documento_id) for papel, documento_id in sembrada.documentos.items()}
    ruta = f"/api/v1/licitaciones/{sembrada.licitacion_id}"
    try:
        with _sesion(aplicacion) as cliente:
            definitivo = f"{ruta}/documentos/{ids['definitivo']}"
            trabajo_id = _documentos(cliente, ruta)[ids["fallido"]]["trabajo_fallido_id"]
            archivo = _pdf("SINT-tarde.pdf", sembrada)
            respuestas = {
                "corregir ficha": cliente.patch(ruta, json={"presupuesto_oficial": "1"}),
                "corregir documento": cliente.patch(definitivo, json={"version": "unica"}),
                "agregar": cliente.post(f"{ruta}/documentos", files=[("archivos", archivo)]),
                "reemplazar": cliente.put(definitivo, files=[("archivo", archivo)]),
                "retirar": cliente.delete(definitivo),
                "reintentar": cliente.post(f"{ruta}/trabajos/{trabajo_id}/reintentar"),
                "reextraer": cliente.post(f"{definitivo}/reextraer"),
            }
            for operacion, respuesta in respuestas.items():
                assert respuesta.status_code == 409, (operacion, respuesta.text)
                assert respuesta.json()["type"].endswith("licitacion-publicada"), (operacion, respuesta.text)
    finally:
        _borrar(aplicacion.config, sembrada)
